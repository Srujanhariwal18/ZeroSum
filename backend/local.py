"""Serve the built client and API on loopback, using a file or Google Sheets."""

import argparse
import hashlib
import json
import os
import re
import secrets
from pathlib import Path

import uvicorn
from fastapi import HTTPException
from fastapi.staticfiles import StaticFiles
from google.auth.exceptions import GoogleAuthError

from storage import Sheets

ROOT = Path(__file__).resolve().parents[1]
KEYS = ("APP_SECRET", "SETUP_KEY")


def data_home():
    default = (
        Path(os.getenv("LOCALAPPDATA") or Path.home() / ".local" / "share") / "ZeroSum"
    )
    home = Path(os.getenv("ZEROSUM_HOME") or default).resolve()
    if home.is_relative_to(ROOT):
        raise SystemExit("Choose a ZEROSUM_HOME outside the source directory.")
    return home


def configure_keys(directory, initialized, use_env=False):
    """Only persist app-generated keys. Never write Google credentials to disk."""
    if use_env and any(os.getenv(k) for k in KEYS):
        if not all(os.getenv(k) for k in KEYS):
            raise SystemExit("Supply APP_SECRET and SETUP_KEY together.")
        return False
    config = directory / "config.json"
    if not config.exists():
        if initialized:
            raise SystemExit(
                "Existing ledger detected. Restore its original config.json or "
                "supply the original Sheets APP_SECRET and SETUP_KEY."
            )
        with config.open("x", encoding="utf8") as out:
            json.dump({k: secrets.token_urlsafe(36) for k in KEYS}, out)
    values = json.loads(config.read_text(encoding="utf8"))
    os.environ.update({k: values[k] for k in KEYS})
    return True


def configure_local(home):
    directory = home / "local"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    ledger = directory / "ledger.json"
    legacy = ROOT / ".local"
    if (legacy / "config.json").exists():
        print("Keep the legacy .local directory private and out of Git.")
        if not ledger.exists() and not (directory / "config.json").exists():
            for name in ("config.json", "ledger.json"):
                source = legacy / name
                if source.is_file():
                    with (directory / name).open("xb") as out:
                        out.write(source.read_bytes())
            print(f"Copied legacy local data to {directory}. Originals preserved.")
    elif (legacy / "ledger.json").exists() and not ledger.exists():
        raise SystemExit("Restore the legacy .local/config.json before starting.")
    configure_keys(directory, ledger.exists())
    os.environ["LOCAL_FILE"] = str(ledger)
    return directory, not ledger.exists()


def saved_connection(home):
    """Load only the chosen workbook and key file. Never mix two connections."""
    try:
        config = json.loads((home / "connection.json").read_text(encoding="utf-8-sig"))
        sheet = config["workbook"].strip()
        credential = Path(config["credential"]).read_text(encoding="utf-8-sig")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", sheet) or not credential.strip():
            raise ValueError
    except (OSError, KeyError, ValueError, TypeError, AttributeError):
        raise SystemExit(
            "Check connection.json and the Google key file it points to."
        ) from None
    os.environ.update(SHEET_ID=sheet, GOOGLE_SERVICE_ACCOUNT_JSON=credential)
    os.environ.pop("LOCAL_FILE", None)
    return sheet_directory(home, sheet)


def sheet_directory(home, sheet):
    return home / "sheets" / hashlib.sha256(sheet.encode()).hexdigest()[:20]


def configure_sheets(home, *, saved=False):
    if saved or not (os.getenv("SHEET_ID") or os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON")):
        directory = saved_connection(home)
        configure_keys(directory, True)
        return directory, False
    sheet = os.getenv("SHEET_ID", "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", sheet) or not os.getenv(
        "GOOGLE_SERVICE_ACCOUNT_JSON"
    ):
        raise SystemExit("Sheets mode needs SHEET_ID and GOOGLE_SERVICE_ACCOUNT_JSON.")
    os.environ["SHEET_ID"] = sheet
    os.environ.pop("LOCAL_FILE", None)
    directory = sheet_directory(home, sheet)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        data = Sheets().load()
    except (HTTPException, GoogleAuthError, KeyError, TypeError, ValueError):
        raise SystemExit(
            "Cannot open the workbook. Check the service account JSON, editor "
            "access, Sheets API, sheet ID and worksheet headers."
        ) from None
    initialized = bool(data["MEMBERS"])
    generated = configure_keys(directory, initialized, use_env=True)
    return directory, generated and not initialized


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("local", "sheets"), default="local", nargs="?")
    sheets = parser.parse_args().mode == "sheets"
    port = int(os.getenv("ZEROSUM_PORT", "8001" if sheets else "8000"))
    home = data_home()
    directory, show_key = configure_sheets(home) if sheets else configure_local(home)
    os.environ.setdefault("BACKUP_DIR", str(directory / "backups"))
    os.environ["FRONTEND_ORIGIN"] = f"http://localhost:{port}"
    from main import app

    app.mount("/", StaticFiles(directory=ROOT / "frontend" / "dist", html=True))
    print("Storage mode", "Google Sheets" if sheets else "local file")
    print(f"Private data folder {directory}")
    print(f"Open http://localhost:{port} in your browser.")
    if show_key:
        print("First group setup key:", os.environ["SETUP_KEY"])
    uvicorn.run(app, host="127.0.0.1", port=port, access_log=False)


if __name__ == "__main__":
    main()
