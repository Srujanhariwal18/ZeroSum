"""Encrypted rolling snapshots. Keep BACKUP_DIR outside the source tree."""

import base64
import gzip
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from cryptography.fernet import Fernet


def codec():
    key = hashlib.sha256(
        ("zerosum-backup-v1:" + os.environ["APP_SECRET"]).encode()
    ).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def snapshot(data, default=None):
    folder = os.environ.get("BACKUP_DIR") or default
    if not folder or not data["MEMBERS"]:
        return
    root = Path(folder)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    name = datetime.now(timezone.utc).strftime("zs-%Y%m%d-%H.enc")
    path = root / name
    if path.exists():
        return
    tmp = root / (name + "." + os.urandom(6).hex() + ".tmp")
    tmp.write_bytes(codec().encrypt(gzip.compress(json.dumps(data).encode())))
    tmp.replace(path)
    for old in sorted(root.glob("zs-????????-??.enc"))[:-168]:
        old.unlink(missing_ok=True)


def read(path):
    return json.loads(gzip.decompress(codec().decrypt(Path(path).read_bytes())))


if __name__ == "__main__":
    import argparse

    from main import store, uid, validate

    parser = argparse.ArgumentParser(
        description="Stop API writers first. Verify a snapshot or restore it to a fresh empty ledger."
    )
    parser.add_argument("file")
    parser.add_argument("--restore-empty", action="store_true")
    args = parser.parse_args()
    db = read(args.file)
    validate(db)
    print("Verified", len(db["EXPENSES"]), "expense records")
    if args.restore_empty:
        old = store.load()
        if any(old.values()):
            raise SystemExit("Target must be empty")
        db["ACTIVITY_LOGS"].append(
            dict(
                log_id=uid(),
                member_id=next(
                    m["member_id"] for m in db["MEMBERS"] if m["role"] == "admin"
                ),
                action="Restore backup",
                entity_type="SETTINGS",
                entity_id=uid(),
                details="Offline restore",
                created_at=datetime.now(timezone.utc).isoformat(),
            )
        )
        store.commit(old, db)
        print(
            "Restore verified. Check access issued after the snapshot before reopening."
        )
