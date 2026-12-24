"""Short-lived OAuth challenges and revocable server sessions."""

import hashlib, json, os, re, secrets, time
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from fastapi import Request as WebRequest
from fastapi.responses import RedirectResponse, JSONResponse

REPO = os.getenv("GITHUB_REPOSITORY_NAME", "praneelp23/FindBack")
if not re.fullmatch(r"[\w.-]+/[\w.-]+", REPO):
    raise RuntimeError("Check repository name")
ORIGIN = (
    os.getenv("APP_URL")
    or (
        "https://" + os.environ["VERCEL_PROJECT_PRODUCTION_URL"]
        if os.getenv("VERCEL_PROJECT_PRODUCTION_URL")
        else "http://127.0.0.1:8000"
    )
).rstrip("/")
SCHEMA = """
create table if not exists accounts(id text primary key,email text unique not null,subject text unique not null);
create table if not exists sessions(token text primary key,account text references accounts(id),expires bigint);
create table if not exists challenges(token text primary key,device text,purpose text,expires bigint);
"""


def render_links(html):
    profile = os.getenv(
        "LINKEDIN_URL", "https://www.linkedin.com/in/pranneell23/"
    ).strip()
    link = ""
    if re.fullmatch(r"https://(?:www\.)?linkedin\.com/in/[a-zA-Z0-9_-]+/?", profile):
        link = f'<a href="{profile}" target="_blank" rel="noopener">LinkedIn ↗</a>'
    return html.replace("__REPO__", REPO).replace("<!--linkedin-->", link)


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def account(db, token):
    if not token:
        return None
    with db() as con:
        return con.execute(
            "select id,email from accounts join sessions on account=id where token=? and expires>?",
            (digest(token), int(time.time())),
        ).fetchone()


def fetch(url, form=None, token=None, method=None):
    headers = {"Accept": "application/json", "User-Agent": "FindBack-RVCE"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = Request(
        url,
        data=urlencode(form).encode() if form else None,
        headers=headers,
        method=method,
    )
    with urlopen(req, timeout=10) as r:
        return {} if r.status == 204 else json.load(r)


def google(code):
    token = fetch(
        "https://oauth2.googleapis.com/token",
        dict(
            client_id=os.environ["GOOGLE_CLIENT_ID"],
            client_secret=os.environ["GOOGLE_CLIENT_SECRET"],
            code=code,
            grant_type="authorization_code",
            redirect_uri=ORIGIN + "/auth/google",
        ),
    )["access_token"]
    return fetch("https://openidconnect.googleapis.com/v1/userinfo", token=token)


def star(code):
    token = fetch(
        "https://github.com/login/oauth/access_token",
        dict(
            client_id=os.environ["GH_APP_ID"],
            client_secret=os.environ["GH_APP_SECRET"],
            code=code,
            redirect_uri=ORIGIN + "/auth/github",
        ),
    )["access_token"]
    fetch("https://api.github.com/user/starred/" + REPO, token=token, method="PUT")


def back(status):
    return RedirectResponse("/?status=" + status, 303)


def install_stars(app):
    @app.post("/auth/start/star")
    def start_star(request: WebRequest):
        if request.headers.get("x-findback") != "1" or request.headers.get(
            "sec-fetch-site", "same-origin"
        ) not in ("same-origin", "none"):
            return JSONResponse({"detail": "Refresh the page and try again."}, 403)
        if not os.getenv("GH_APP_ID") or not os.getenv("GH_APP_SECRET"):
            return {"manual": True, "url": "https://github.com/" + REPO}
        state = secrets.token_urlsafe(32)
        args = dict(
            client_id=os.environ["GH_APP_ID"],
            state=state,
            redirect_uri=ORIGIN + "/auth/github",
        )
        res = JSONResponse(
            {"url": "https://github.com/login/oauth/authorize?" + urlencode(args)}
        )
        res.set_cookie(
            "fb_star",
            digest(state),
            max_age=600,
            secure=ORIGIN.startswith("https:"),
            httponly=True,
            samesite="lax",
        )
        return res

    @app.get("/auth/github")
    def finish_star(request: WebRequest, state: str = "", code: str = ""):
        status = "star_failed"
        if (
            code
            and state
            and secrets.compare_digest(
                request.cookies.get("fb_star", ""), digest(state)
            )
        ):
            try:
                star(code)
                status = "starred"
            except (OSError, KeyError, ValueError, TypeError):
                pass
        res = back(status)
        res.delete_cookie("fb_star")
        return res


def install(app, db):
    install_stars(app)

    @app.post("/auth/start/{purpose}")
    def start(purpose: str, request: WebRequest):
        if purpose not in ("login", "register"):
            return JSONResponse({}, 400)
        email = request.headers.get("x-campus-email", "").strip().lower()
        if purpose == "register":
            if len(email) > 254 or not re.fullmatch(
                r"[a-z0-9._%+-]+@rvce\.edu\.in", email
            ):
                return JSONResponse({"detail": "Enter your @rvce.edu.in email."}, 400)
            purpose = "register:" + digest(email)
        key, secret = "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET"
        if not os.getenv(key) or not os.getenv(secret):
            return JSONResponse(
                {
                    "detail": "Google login needs setup. Ask the host to configure Google OAuth."
                },
                503,
            )
        state = secrets.token_urlsafe(32)
        now = int(time.time())
        with db(True) as con:
            con.execute("delete from sessions where expires<=?", (now,))
            con.execute(
                "delete from challenges where expires<=? or device=?",
                (now, request.state.device),
            )
            con.execute(
                "insert into challenges values (?,?,?,?)",
                (digest(state), request.state.device, purpose, now + 600),
            )
        args = dict(
            client_id=os.getenv(key),
            state=state,
            redirect_uri=ORIGIN + "/auth/google",
        )
        if purpose.startswith("register:"):
            args["login_hint"] = email
        base = "https://accounts.google.com/o/oauth2/v2/auth"
        args.update(
            response_type="code",
            scope="openid email",
            hd="rvce.edu.in",
            prompt="select_account",
        )
        return {"url": base + "?" + urlencode(args)}

    @app.get("/auth/{provider}")
    def finish(provider: str, request: WebRequest, state: str = "", code: str = ""):
        now = int(time.time())
        with db(True) as con:
            challenge = con.execute(
                "delete from challenges where token=? and device=? and expires>? returning purpose",
                (digest(state), request.state.device, now),
            ).fetchone()
        if not challenge or not code:
            return back("retry")
        purpose = challenge["purpose"]
        try:
            if provider != "google":
                return back("retry")
            identity = google(code)
            email = identity["email"].lower()
            subject = identity["sub"]
            if (
                not subject
                or identity.get("email_verified") is not True
                or identity.get("hd") != "rvce.edu.in"
                or not re.fullmatch(r"[^@\s]+@rvce\.edu\.in", email)
            ):
                return back("domain")
        except (KeyError, OSError, ValueError, TypeError, AttributeError):
            return back("retry")
        if purpose.startswith("register:"):
            if purpose != "register:" + digest(email):
                return back("mismatch")
            purpose = "register"
        raw = secrets.token_hex(32)
        with db(True) as con:
            if purpose == "register":
                con.execute(
                    "insert into accounts values (?,?,?) on conflict do nothing",
                    (secrets.token_hex(16), email, subject),
                )
            row = con.execute(
                "select id from accounts where subject=? and email=?", (subject, email)
            ).fetchone()
            if not row:
                return back("register" if purpose == "login" else "retry")
            con.execute(
                "delete from sessions where token=?",
                (digest(request.cookies.get("fb_session", "")),),
            )
            con.execute(
                "insert into sessions values (?,?,?)",
                (digest(raw), row["id"], now + 604800),
            )
        res = RedirectResponse("/", 303)
        res.set_cookie(
            "fb_session",
            raw,
            httponly=True,
            samesite="lax",
            secure=ORIGIN.startswith("https:"),
            max_age=604800,
        )
        res.delete_cookie("fb_device")
        return res

    @app.post("/auth/logout")
    def logout(request: WebRequest):
        with db(True) as con:
            con.execute(
                "delete from sessions where token=?",
                (digest(request.cookies.get("fb_session", "")),),
            )
            con.execute(
                "delete from challenges where device=?", (request.state.device,)
            )
        res = JSONResponse({"ok": True})
        res.delete_cookie("fb_session")
        return res
