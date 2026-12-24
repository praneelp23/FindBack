"""Start a local server without writing credentials to disk."""

import os, getpass
import uvicorn

if __name__ == "__main__":
    if not os.getenv("GEMINI_API_KEY"):
        key = getpass.getpass(
            "Paste Gemini API key here (hidden), then Enter. Enter alone starts local mode: "
        ).strip()
        if key:
            os.environ["GEMINI_API_KEY"] = key
    print("Open http://127.0.0.1:8000 after startup. Press Ctrl+C to stop.")
    uvicorn.run("app:app", host="127.0.0.1", port=8000)
