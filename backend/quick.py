"""Personal launcher for an already connected ZeroSum spreadsheet."""

import hashlib
import json
import os
import socket
import threading
import time
import webbrowser
from pathlib import Path
from urllib.request import urlopen

import uvicorn
from fastapi.staticfiles import StaticFiles

from local import ROOT, configure_keys, data_home

PORT = 8001
SITE = f"http://localhost:{PORT}"


def running():
    try:
        with urlopen(SITE + "/launcher-ready", timeout=1) as res:
            return json.load(res).get("ok") is True
    except (OSError, ValueError, AttributeError):
        return False


def start():
    if running():
        webbrowser.open(SITE)
        return
    home = data_home()
    config = json.loads((home / "connection.json").read_text(encoding="utf-8-sig"))
    sheet = config["workbook"]
    directory = home / "sheets" / hashlib.sha256(sheet.encode()).hexdigest()[:20]
    configure_keys(directory, True)
    os.environ.pop("LOCAL_FILE", None)
    os.environ.update(
        SHEET_ID=sheet,
        GOOGLE_SERVICE_ACCOUNT_JSON=Path(config["credential"]).read_text(
            encoding="utf-8-sig"
        ),
        FRONTEND_ORIGIN=SITE,
        BACKUP_DIR=str(directory / "backups"),
    )
    from main import app

    @app.get("/launcher-ready", include_in_schema=False)
    def ready():
        return {"ok": True}

    app.mount("/", StaticFiles(directory=ROOT / "frontend" / "dist", html=True))

    def open_ready():
        for _ in range(80):
            if running():
                webbrowser.open(SITE)
                return
            time.sleep(0.15)

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", PORT))
        listener.listen()
        print(
            f"ZeroSum is running at {SITE}\nMinimize this window while you use the app. Close it to stop."
        )
        threading.Thread(target=open_ready, daemon=True).start()
        uvicorn.Server(
            uvicorn.Config(
                app, host="127.0.0.1", port=PORT, access_log=False, log_level="warning"
            )
        ).run(sockets=[listener])


if __name__ == "__main__":
    try:
        start()
    except (OSError, ValueError, KeyError):
        raise SystemExit(
            "Could not start. Check the saved connection, your Google key file and port 8001."
        ) from None
