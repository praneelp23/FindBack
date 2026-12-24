"""Vercel entry point. Keep the board closed until persistent storage is configured."""

import os
from pathlib import Path
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse
import accounts

if os.getenv("VERCEL") and not os.getenv("DATABASE_URL"):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    root = Path(__file__).parent / "static"
    app.mount("/static", StaticFiles(directory=root), name="static")

    @app.get("/")
    def home():
        html = (
            (root / "login.html")
            .read_text(encoding="utf8")
            .replace("__REPO__", accounts.REPO)
        )
        return HTMLResponse(
            html.replace(
                'role="alert"></p>',
                'role="alert">Campus sign-in is awaiting server setup.</p>',
            ),
            headers={"Cache-Control": "no-store"},
        )

    @app.post("/auth/start/{purpose}")
    def pending(purpose: str):
        return JSONResponse({"detail": "Campus sign-in is awaiting server setup."}, 503)
else:
    from campus import app as app
