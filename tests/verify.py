"""Run from the project root with python -m unittest discover -s tests -p verify.py."""

import tempfile, os, unittest
from pathlib import Path
from fastapi.testclient import TestClient
import base64

sandbox = tempfile.TemporaryDirectory()
os.environ["DATA_DIR"] = sandbox.name
from unittest.mock import patch
from urllib.parse import urlparse, parse_qs
from uuid import uuid4

# Use only a disposable database in integration tests.
os.environ.pop("DATABASE_URL", None)
os.environ.pop("FINDBACK_DB_DATABASE_URL", None)
if os.getenv("TEST_DATABASE_URL"):
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
from app import app


def data(n):
    return base64.b64encode(Path(f"samples/{n}.jpg").read_bytes()).decode()


def sign(c, name, mode="register", **overrides):
    with patch.dict(
        os.environ, {"GOOGLE_CLIENT_ID": "test", "GOOGLE_CLIENT_SECRET": "test"}
    ):
        link = c.post(
            "/auth/start/" + mode, headers={"X-Campus-Email": name + "@rvce.edu.in"}
        ).json()["url"]
    state = parse_qs(urlparse(link).query)["state"][0]
    identity = dict(
        email=name + "@rvce.edu.in", sub=name, hd="rvce.edu.in", email_verified=True
    )
    identity.update(overrides)
    with patch("accounts.google", return_value=identity):
        return c.get(
            "/auth/google",
            params=dict(code="example", state=state),
            follow_redirects=False,
        )


def client(name=None):
    c = TestClient(app, headers={"X-Findback": "1"})
    c.get("/")
    assert sign(c, name or uuid4().hex).headers["location"] == "/"
    c.get("/")
    return c


def board(c):
    return c.get("/api/board").json()


class Pilot(unittest.TestCase):
    def test_practice_retrieval(self):
        c = client()
        for n, top in [(13, "example9"), (14, "example1")]:
            hits = c.post("/api/search", json={"image": data(n)}).json()
            self.assertEqual(hits[0]["id"], top)
        self.assertFalse(any(not r["sample"] for r in board(c)["items"]))

    def test_two_devices(self):
        a, b, stranger = client(), client(), client()
        report = dict(
            kind="found",
            title="Orange shoes",
            day=board(a)["today"],
            category="Clothing",
            place="Main Gate",
            question="Which mark?",
            image=data(9),
        )
        rid = a.post("/api/report", json=report).json()["id"]
        other = {**report, "kind": "lost", "image": data(13), "title": "Lost trainers"}
        lid = b.post("/api/report", json=other).json()["id"]
        mine = next(i for i in board(b)["items"] if i["id"] == lid)
        self.assertEqual(mine["matches"][0]["id"], rid)
        self.assertIn("Photo resemblance", mine["matches"][0]["reasons"])
        tid = b.post("/api/contact", json=dict(report=rid, body="Blue ink")).json()[
            "id"
        ]
        d = dict(report=rid, thread=tid, body="Meet at the library")
        self.assertEqual(b.post("/api/message", json=d).status_code, 403)
        self.assertEqual(b.post("/api/accept", json=d).status_code, 403)
        self.assertTrue(a.post("/api/accept", json=d).is_success)
        self.assertTrue(b.post("/api/message", json=d).is_success)
        self.assertEqual(board(a)["threads"][0]["messages"][-1]["body"], d["body"])
        self.assertEqual(board(stranger)["threads"], [])
        for op in ["accept", "close", "return", "delete", "message"]:
            self.assertFalse(stranger.post("/api/" + op, json=d).is_success)
        self.assertTrue(a.post("/api/return", json=d).is_success)
        self.assertFalse(b.post("/api/message", json=d).is_success)
        self.assertTrue(a.post("/api/delete", json=d).is_success)
        self.assertEqual(board(b)["threads"], [])
        self.assertTrue(b.post("/api/delete", json=dict(report=lid)).is_success)

    def test_invalid(self):
        c = client()
        self.assertEqual(c.post("/api/search", json={"image": "bad"}).status_code, 400)
        self.assertEqual(c.post("/api/report", json={}).status_code, 400)
        self.assertEqual(TestClient(app).post("/api/report", json={}).status_code, 401)
        self.assertEqual(
            c.post(
                "/api/contact", json={"report": "example1", "body": "x"}
            ).status_code,
            404,
        )


import json
from unittest.mock import patch
import gemini


@patch.dict(os.environ, {"GEMINI_API_KEY": "test-only", "GEMINI_MODEL": ""})
class GeminiTests(unittest.TestCase):
    def setUp(self):
        gemini.model.cache_clear()
        self.addCleanup(gemini.model.cache_clear)

    @patch("gemini.request")
    def test_photo(self, send):
        c = client()
        self.assertTrue(board(c)["cloud"])
        item = dict(
            kind="lost",
            cat="Accessories",
            title="Orange shoes",
            place="Central Library",
            day="",
            new_item=False,
            reply="Were these your shoes?",
        )
        send.side_effect = [
            {
                "models": [
                    dict(
                        name="models/gemini-2.5-flash",
                        supportedGenerationMethods=["generateContent"],
                    )
                ]
            },
            dict(candidates=[dict(content=dict(parts=[dict(text=json.dumps(item))]))]),
        ]
        before = board(c)["items"]
        response = c.post(
            "/api/understand",
            json=dict(
                message="actually library",
                image=data(13),
                previous=dict(title="Orange shoes", inbox="private-secret"),
                cloud=True,
            ),
        ).json()
        self.assertEqual(response["draft"], item)
        path, payload = send.call_args.args
        self.assertEqual(path, "models/gemini-2.5-flash:generateContent")
        parts = payload["contents"][0]["parts"]
        self.assertIn("Orange shoes", parts[0]["text"])
        self.assertNotIn("private-secret", parts[0]["text"])
        self.assertTrue(parts[1]["inline_data"]["data"])
        self.assertNotIn("test-only", str(response))
        self.assertEqual(before, board(c)["items"])

    @patch("gemini.request")
    def test_fallback(self, send):
        c = client()
        for flag, key in [(True, "")]:
            with patch.dict(os.environ, {"GEMINI_API_KEY": key}):
                self.assertEqual(
                    c.post(
                        "/api/understand", json=dict(message="hi", cloud=flag)
                    ).json()["via"],
                    "local",
                )
        send.assert_not_called()
        send.side_effect = gemini.Unavailable("Quota reached")
        self.assertEqual(
            c.post("/api/understand", json=dict(message="hi", cloud=True)).json()[
                "issue"
            ],
            "Quota reached",
        )


class Access(unittest.TestCase):
    def test_access(self):
        c = TestClient(app, headers={"X-Findback": "1"})
        assert "Welcome back" in c.get("/").text
        for url in ["/api/board", "/api/image/example1"]:
            self.assertEqual(c.get(url).status_code, 401)
        name = uuid4().hex
        for bad in [
            dict(email="user@rvce.edu.in.fake"),
            dict(email="user@gmail.com"),
            dict(email="user@students.rvce.edu.in"),
            dict(hd=None),
            dict(email_verified=False),
            dict(hd="other.edu"),
        ]:
            for mode in ("login", "register"):
                with self.subTest(mode=mode, identity=bad):
                    self.assertEqual(
                        sign(c, name, mode, **bad).headers["location"],
                        "/?status=domain",
                    )
                    self.assertEqual(c.get("/api/board").status_code, 401)
        self.assertEqual(
            sign(c, name, "login").headers["location"], "/?status=register"
        )
        sign(c, name)
        c.get("/")
        self.assertEqual(board(c)["email"], name + "@rvce.edu.in")
        self.assertEqual(
            c.get("/auth/google?code=x&state=fake", follow_redirects=False).headers[
                "location"
            ],
            "/?status=retry",
        )
        old = c.cookies.get("fb_session")
        c.post("/auth/logout")
        self.assertEqual(
            c.get("/api/board", headers={"cookie": "fb_session=" + old}).status_code,
            401,
        )
        self.assertEqual(sign(c, name, "login").headers["location"], "/")

    @patch("accounts.star")
    def test_star(self, star):
        c = client()
        with patch.dict(os.environ, {"GH_APP_ID": "fake", "GH_APP_SECRET": "fake"}):
            url = c.post("/auth/start/star").json()["url"]
        state = parse_qs(urlparse(url).query)["state"][0]
        for _ in range(2):
            c.get("/auth/github?code=code&state=" + state)
        star.assert_called_once_with("code")

    @patch("accounts.star")
    def test_public_star_and_links(self, star):
        c = TestClient(app, headers={"X-Findback": "1"})
        with patch.dict(
            os.environ,
            {
                "LINKEDIN_URL": "https://www.linkedin.com/in/example/",
                "GH_APP_ID": "test",
                "GH_APP_SECRET": "test",
            },
        ):
            html = c.get("/").text
            self.assertIn("linkedin.com/in/example/", html)
            self.assertIn("/issues/new", html)
            url = c.post("/auth/start/star").json()["url"]
            state = parse_qs(urlparse(url).query)["state"][0]
            c.get("/auth/github?code=test&state=" + state)
            star.assert_called_once_with("test")
            self.assertEqual(c.get("/api/board").status_code, 401)

    def test_registration_email_binding(self):
        c = TestClient(app, headers={"X-Findback": "1"})
        c.get("/")
        self.assertEqual(
            c.post(
                "/auth/start/register", headers={"X-Campus-Email": "test@gmail.com"}
            ).status_code,
            400,
        )
        self.assertEqual(
            sign(c, "first", email="second@rvce.edu.in").headers["location"],
            "/?status=mismatch",
        )
        self.assertEqual(c.get("/api/board").status_code, 401)
