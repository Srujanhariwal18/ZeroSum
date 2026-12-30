"""Serve the prebuilt local client and a loopback development API."""

import json
import os
import secrets
from pathlib import Path

import uvicorn
from fastapi.staticfiles import StaticFiles


def main():
    root = Path(__file__).resolve().parents[1]
    directory = root / ".local"
    directory.mkdir(mode=0o700, exist_ok=True)
    config = directory / "config.json"
    if not config.exists():
        with config.open("x") as out:
            json.dump(
                {
                    name: secrets.token_urlsafe(36)
                    for name in ["APP_SECRET", "SETUP_KEY"]
                },
                out,
            )
    os.environ.update(
        json.loads(config.read_text()),
        LOCAL_FILE=str(directory / "ledger.json"),
        FRONTEND_ORIGIN="http://localhost:8000",
    )
    from main import app

    app.mount("/", StaticFiles(directory=root / "frontend" / "dist", html=True))
    print("Open http://localhost:8000 in your browser.")
    if not (directory / "ledger.json").exists():
        print("First group setup key:", os.environ["SETUP_KEY"])
    uvicorn.run(app, host="127.0.0.1", port=8000, access_log=False)


if __name__ == "__main__":
    main()
