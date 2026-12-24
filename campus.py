"""FindBack — one board per deployment, one private inbox per verified account."""

import base64, binascii, re, secrets, time
from collections import defaultdict, deque
from pathlib import Path
from datetime import datetime, timedelta, timezone, date
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.concurrency import run_in_threadpool
from vision import encode, similarity
import gemini as cloud

ROOT = Path(__file__).parent
import accounts
from storage import db, integrity

IST = timezone(timedelta(hours=5, minutes=30))
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
categories = [
    "Electronics",
    "Bags",
    "Bottles",
    "Wallets",
    "Keys",
    "Books",
    "Accessories",
    "Clothing",
    "Other",
]
places = [
    "Central Library",
    "Food Court",
    "Main Gate",
    "Admin Block",
    "Sports Ground",
    "CSE Block",
    "Bus Stop",
    "Mechanical Block",
    "Hostels",
    "Other",
]
samples = [
    ("Black headphones", 0, 0, "found"),
    ("Navy backpack", 1, 1, "lost"),
    ("Sage water bottle", 2, 3, "found"),
    ("Brown leather wallet", 3, 6, "found"),
    ("White wireless earbuds", 0, 5, "lost"),
    ("Ruled notebook", 5, 0, "found"),
    ("Black sunglasses", 6, 4, "lost"),
    ("Black smartwatch", 0, 1, "found"),
    ("Orange running shoes", 7, 4, "found"),
    ("Blush headphones", 0, 8, "lost"),
    ("Small black backpack", 1, 6, "found"),
    ("White wristwatch", 6, 7, "lost"),
]


def now():
    return int(time.time())


def today():
    return datetime.now(IST).date()


def fail(message, status=400):
    raise HTTPException(status, message)


def uid():
    return secrets.token_hex(12)


accounts.install(app, db)
with db(True) as c:
    c.executescript(
        accounts.SCHEMA
        + """
    create table if not exists reports(
      id text primary key, owner text, kind text, title text, category text, place text,
      day text, note text, question text, created integer, returned integer default 0,
      sample integer default 0, image blob, vec blob);
    create table if not exists threads(
      id text primary key, report text references reports(id) on delete cascade,
      guest text, state text, unique(report,guest));
    create table if not exists messages(
      id integer primary key, thread text references threads(id) on delete cascade,
      sender text, body text, created integer);
    create index if not exists thread_idx on messages(thread);
    create index if not exists guest_idx on threads(guest);
    """
    )
    for i, (title, cat, place, kind) in enumerate(samples, 1):
        if c.execute("select 1 from reports where sample=?", (i,)).fetchone():
            continue
        photo, vec = encode((ROOT / f"samples/{i}.jpg").read_bytes())
        c.execute(
            "insert into reports values (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                f"example{i}",
                "",
                kind,
                title,
                categories[cat],
                places[place],
                "",
                "Example photo for practice searches. This is a fictional listing.",
                "",
                -i,
                0,
                i,
                photo,
                vec,
            ),
        )
demo_vec = encode((ROOT / "samples/13.jpg").read_bytes())[1]
limits = defaultdict(deque)
last_clean = 0


@app.middleware("http")
async def identify(request: Request, call_next):
    global last_clean
    path = request.url.path
    raw = request.cookies.get("fb_device", "")
    new = not re.fullmatch("[a-f0-9]{64}", raw)
    if new:
        raw = secrets.token_hex(32)
    request.state.device = accounts.digest(raw)
    identity = (
        await run_in_threadpool(accounts.account, db, request.cookies.get("fb_session"))
        if path == "/" or path.startswith(("/auth/", "/api/"))
        else None
    )
    request.state.user = identity["id"] if identity else None
    request.state.email = identity["email"] if identity else None
    if path.startswith("/api/") and not identity:
        return JSONResponse({"detail": "Sign in with your RVCE account."}, 401)
    if request.method == "POST":
        if (
            new
            or request.headers.get("x-findback") != "1"
            or request.headers.get("sec-fetch-site", "same-origin")
            not in ("same-origin", "none")
        ):
            return JSONResponse(
                {"detail": "Refresh this page with cookies enabled."}, 403
            )
        bucket = limits[request.client.host if request.client else "local"]
        while bucket and bucket[0] < now() - 60:
            bucket.popleft()
        if len(bucket) >= 60:
            return JSONResponse(
                {"detail": "Too many requests. Try again in a minute."}, 429
            )
        bucket.append(now())
    if path.startswith("/api/") and now() - last_clean >= 600:
        last_clean = now()

        def expire():
            with db(True) as con:
                con.execute(
                    "delete from reports where sample=0 and created<?",
                    (now() - 30 * 86400,),
                )

        await run_in_threadpool(expire)
        for key in list(limits):
            if not limits[key] or limits[key][-1] < now() - 60:
                del limits[key]
    res = await call_next(request)
    if new and path in ["/", "/api/board"]:
        res.set_cookie(
            "fb_device",
            raw,
            httponly=True,
            samesite="lax",
            secure=request.url.scheme == "https",
            max_age=365 * 86400,
        )
    res.headers["X-Content-Type-Options"] = "nosniff"
    res.headers["Referrer-Policy"] = "no-referrer"
    res.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    )
    if path == "/" or path.startswith(("/auth/", "/api/")):
        res.headers["Cache-Control"] = "private, no-store"
    return res


@app.get("/")
def home(request: Request):
    from fastapi.responses import HTMLResponse

    file = "index.html" if request.state.user else "login.html"
    return HTMLResponse(
        (ROOT / "static" / file)
        .read_text(encoding="utf8")
        .replace("__REPO__", accounts.REPO)
    )


@app.get("/example.jpg")
def demo():
    return FileResponse(ROOT / "samples/13.jpg")


@app.get("/api/image/{rid}")
def image(rid: str):
    with db() as con:
        r = con.execute("select image from reports where id=?", (rid,)).fetchone()
    if not r or not r["image"]:
        fail("No image", 404)
    return Response(r["image"], media_type="image/jpeg")


def text(data, key, n=100, required=True):
    val = data.get(key, "")
    if not isinstance(val, str) or len(val) > n or (required and not val.strip()):
        fail("Check the " + key + " field.")
    return val.strip()


async def body(req):
    buf = bytearray()
    async for chunk in req.stream():
        if len(buf) + len(chunk) > 3_000_000:
            fail("Photo too large. Please crop it first.", 413)
        buf.extend(chunk)
    import json

    try:
        d = json.loads(buf)
    except (ValueError, RecursionError):
        fail("Unreadable request.")
    if not isinstance(d, dict):
        fail("Expected a form.")
    return d


def picture(data):
    s = text(data, "image", 2_990_000, False)
    if not s:
        return None, None
    try:
        return encode(base64.b64decode(s, validate=True))
    except (ValueError, binascii.Error):
        fail("Use a smaller, valid photo (JPEG, PNG or WebP).")


def matches(query, rows):
    # Rank by resemblance, never use a score to decide ownership.
    result = []
    for row in rows:
        if (
            row["returned"]
            or row["kind"] == query.get("kind")
            or (row["sample"] and query.get("kind"))
        ):
            continue
        reasons = []
        score = 0
        if query.get("kind"):
            lost, found = (query, row) if query["kind"] == "lost" else (row, query)
            if lost["day"] > found["day"]:
                continue
            if row["owner"] == query["owner"]:
                continue
            if query["category"] == row["category"]:
                score += 0.20
                reasons.append("Same category")
            if query["place"] == row["place"]:
                score += 0.12
                reasons.append("Same area")
            words = lambda v: set(re.findall(r"\w{3,}", v.lower()))
            common = words(query["title"]) & words(row["title"])
            if common:
                score += 0.12
                reasons.append("Shared title words")
        if query["vec"] and row["vec"]:
            cos = similarity(query["vec"], row["vec"])
            if cos >= 0.32:
                score += 0.65 * cos
                reasons.insert(0, "Photo resemblance")
        if score >= 0.19 and (
            "Photo resemblance" in reasons or "Shared title words" in reasons
        ):
            result.append((score, row["id"], reasons))
    return [dict(id=k, reasons=why) for _, k, why in sorted(result, reverse=True)]


fields = "id,owner,kind,title,category,place,day,note,question,created,returned,sample,image is not null as photo,vec"


@app.get("/api/board")
def board(request: Request):
    user = request.state.user
    with db() as con:
        rows = [
            dict(r)
            for r in con.execute(
                f"select {fields} from reports order by created desc,id desc"
            )
        ]
        threads = []
        for thread in con.execute(
            "select t.id,t.report,t.state,r.owner from threads t join reports r on t.report=r.id where t.guest=? or r.owner=?",
            (user, user),
        ):
            msgs = [
                dict(m)
                for m in con.execute(
                    "select id,sender=? as mine,body,created from messages where thread=? order by id",
                    (user, thread["id"]),
                )
            ]
            threads.append(
                dict(
                    id=thread["id"],
                    report=thread["report"],
                    state=thread["state"],
                    author=thread["owner"] == user,
                    messages=msgs,
                )
            )
    for row in rows:
        row["mine"] = row["owner"] == user
        if row["mine"] and not row["returned"]:
            row["matches"] = matches(row, rows)[:6]
    for row in rows:
        del row["vec"], row["owner"]
    return dict(
        items=rows,
        threads=sorted(threads, key=lambda t: -t["messages"][-1]["id"]),
        categories=categories,
        email=request.state.email,
        cloud=cloud.enabled(),
        places=places,
        today=str(today()),
    )


def action(op, d, user):
    if op == "understand":
        message = text(d, "message", 350, False)
        photo, vec = picture(d)
        if not photo and not message:
            fail("Send a message or photo.")
        result = dict(via="local", labels=[], photos=[], intent="", issue=False)
        if photo:
            with db() as con:
                result["photos"] = matches(
                    dict(vec=vec),
                    con.execute(
                        "select id,kind,returned,sample,vec from reports where sample=0"
                    ),
                )
        if cloud.enabled():
            previous = d.get("previous", {})
            prior = (
                {
                    k: text(previous, k, 80, False)
                    for k in ("title", "kind", "cat", "place", "day")
                }
                if isinstance(previous, dict)
                else {}
            )
            try:
                extracted = cloud.extract(
                    message, photo, prior, places, categories, str(today())
                )
                if extracted["day"]:
                    parsed = date.fromisoformat(extracted["day"])
                    extracted["day"] = (
                        str(parsed)
                        if today() - timedelta(days=30) <= parsed <= today()
                        else ""
                    )
                result.update(via="gemini", draft=extracted, intent=extracted["kind"])
                return result
            except cloud.Unavailable as error:
                result["issue"] = str(error)
            except (ValueError, KeyError, TypeError, IndexError, AttributeError):
                result["issue"] = "Gemini returned an incomplete reply."
        else:
            result["issue"] = "Gemini key missing on this server."
        return result
    if op == "search":
        vec = demo_vec if d.get("demo") is True else picture(d)[1]
        if not vec:
            fail("Add a photo first.")
        with db() as con:
            return matches(
                dict(vec=vec),
                con.execute("select id,kind,returned,sample,vec from reports"),
            )
    if op == "report":
        kind = text(d, "kind")
        cat, loc = text(d, "category"), text(d, "place")
        if kind not in ("lost", "found") or cat not in categories or loc not in places:
            fail("Choose an item type, category and place.")
        try:
            day = date.fromisoformat(text(d, "day", 10))
        except ValueError:
            fail("Check the date.")
        if not today() - timedelta(days=30) <= day <= today():
            fail("Use a date within the past 30 days.")
        title = text(d, "title", 64)
        note = text(d, "note", 320, False)
        question = text(d, "question", 160, kind == "found")
        photo, vec = picture(d)
        rid = uid()
        with db(True) as con:
            if (
                con.execute(
                    "select count(*) as total from reports where owner=?", (user,)
                ).fetchone()["total"]
                >= 20
            ):
                fail("Remove an old report first. Limit 20.")
            if (
                con.execute("select count(*) as total from reports").fetchone()["total"]
                >= 512
            ):
                fail("The pilot board is full.")
            con.execute(
                "insert into reports values (?,?,?,?,?,?,?,?,?,?,0,0,?,?)",
                (
                    rid,
                    user,
                    kind,
                    title,
                    cat,
                    loc,
                    str(day),
                    note,
                    question,
                    now(),
                    photo,
                    vec,
                ),
            )
        return {"id": rid}
    with db(True) as con:
        rid = text(d, "report")
        r = con.execute("select * from reports where id=?", (rid,)).fetchone()
        if not r or r["sample"]:
            fail("This listing is unavailable.", 404)
        author = r["owner"] == user
        if op == "delete" and author:
            con.execute("delete from reports where id=?", (rid,))
            return {}
        if r["returned"]:
            fail("This item is already returned.")
        if op == "return" and author:
            con.execute("update reports set returned=1 where id=?", (rid,))
            con.execute("update threads set state='closed' where report=?", (rid,))
            return {}
        if op == "contact" and not author:
            tid = uid()
            try:
                con.execute(
                    "insert into threads values(?,?,?,'pending')", (tid, rid, user)
                )
            except integrity:
                fail("You already contacted this person. Check Inbox.")
        else:
            tid = text(d, "thread")
            t = con.execute(
                "select * from threads where id=? and report=?", (tid, rid)
            ).fetchone()
            if not t or not (author or t["guest"] == user):
                fail("Private conversation.", 403)
            if t["state"] == "closed":
                fail("Conversation closed.")
            if op == "close" or (op == "accept" and author):
                con.execute(
                    "update threads set state=? where id=?",
                    ("open" if op == "accept" else "closed", tid),
                )
                return {}
            if op != "message" or t["state"] != "open":
                fail("Wait for the report author to accept.", 403)
        msg = text(d, "body", 500)
        if (
            con.execute(
                "select count(*) as total from messages where thread=?", (tid,)
            ).fetchone()["total"]
            >= 100
        ):
            fail("Thread limit reached.")
        con.execute(
            "insert into messages(thread,sender,body,created) values(?,?,?,?)",
            (tid, user, msg, now()),
        )
        return {"id": tid}


@app.post("/api/{op}")
async def post(op: str, request: Request):
    return await run_in_threadpool(action, op, await body(request), request.state.user)
