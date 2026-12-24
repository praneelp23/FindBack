"""Vercel entry point. Keep the board closed until persistent storage is configured."""

import os
from pathlib import Path
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse
import accounts

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
if os.getenv("VERCEL") and not (
    os.getenv("DATABASE_URL") or os.getenv("FINDBACK_DB_DATABASE_URL")
):
    root = Path(__file__).parent / "static"
    app.mount("/static", StaticFiles(directory=root), name="static")

    accounts.install_stars(app)

    @app.get("/")
    def home():
        html = accounts.render_links((root / "login.html").read_text(encoding="utf8"))
        return HTMLResponse(
            html.replace(
                'role="alert"></p>',
                'role="alert">Campus access is paused until the host connects the database.</p>',
            ),
            headers={"Cache-Control": "no-store"},
        )

    @app.post("/auth/start/{purpose}")
    def pending(purpose: str):
        action = "Registration" if purpose == "register" else "Google sign-in"
        return JSONResponse(
            {
                "detail": action
                + " is unavailable. The host needs to connect the campus database and configure Google sign-in."
            },
            503,
        )
else:
    from campus import app as app
