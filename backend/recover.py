"""Offline operator action. Stop all API writers and verify the member out of band first."""

import argparse
import secrets
import time
from copy import deepcopy
from datetime import datetime, timezone

from main import check, digest, find, setting, store, uid, validate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("member_id")
    args = parser.parse_args()
    old = store.load()
    validate(old)
    data = deepcopy(old)
    id = args.member_id
    m = find(data, "MEMBERS", id)
    check(m["status"] == "active")
    if (
        input(
            "Revoke access for "
            + m["member_name"]
            + "? Type the member UUID to proceed: "
        ).strip()
        != id
    ):
        return
    for row in data["SETTINGS"]:
        if row["setting_key"].startswith("claim:") and row["setting_value"] == id:
            row["setting_value"] = ""
    setting(data, "device:" + id, "")
    setting(data, "pin:" + id, "")
    code = secrets.token_urlsafe(24)
    setting(data, "claim:" + digest(code), id)
    setting(data, "expiry:" + digest(code), str(int(time.time()) + 900))
    data["ACTIVITY_LOGS"].append(
        dict(
            log_id=uid(),
            member_id=id,
            action="Operator device reset",
            entity_type="MEMBERS",
            entity_id=id,
            details="Offline recovery",
            created_at=datetime.now(timezone.utc).isoformat(),
        )
    )
    validate(data)
    store.commit(old, data)
    print("Private single-use activation code:", code)


if __name__ == "__main__":
    main()
