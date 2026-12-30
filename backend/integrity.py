import json

from finance import ledger
from storage import FIELDS, unavailable


def validate(d):
    for table, rows in d.items():
        ids = [x[FIELDS[table][0]] for x in rows]
        if len(ids) != len(set(ids)):
            unavailable()
        for row in rows:
            if set(row) != set(FIELDS[table]):
                unavailable()
            for col, value in row.items():
                if col.endswith("_paise") and (
                    type(value) != int or value < (0 if table == "PARTICIPANTS" else 1)
                ):
                    unavailable()
    members = {x["member_id"] for x in d["MEMBERS"]}
    expenses = {x["expense_id"] for x in d["EXPENSES"]}
    pairs = set()
    for p in d["PARTICIPANTS"]:
        pair = (p["expense_id"], p["member_id"])
        if pair in pairs or pair[0] not in expenses or pair[1] not in members:
            unavailable()
        pairs.add(pair)
    for s in d["SETTLEMENTS"]:
        if (
            s["status"] not in ("confirmed", "pending", "cancelled")
            or s["from_member_id"] == s["to_member_id"]
            or not {s["from_member_id"], s["to_member_id"]} <= members
        ):
            unavailable()
    for e in d["EXPENSES"]:
        if e["status"] not in ("active", "deleted", "pending", "disputed"):
            unavailable()
    if d["EXPENSES"] or d["SETTLEMENTS"]:
        ledger(d)


def audit_change(old, new, table, result):
    def snapshot(data):
        if table not in ("MEMBERS", "EXPENSES", "SETTLEMENTS"):
            return None
        row = next(
            (r for r in reversed(data[table]) if r[FIELDS[table][0]] == result["id"]),
            None,
        )
        if row and table == "EXPENSES":
            return dict(
                row,
                shares={
                    p["member_id"]: p["share_amount_paise"]
                    for p in data["PARTICIPANTS"]
                    if p["expense_id"] == result["id"]
                },
            )
        return row

    changes = dict(
        before=snapshot(old), after=snapshot(new), reason=result.get("reason", "")
    )
    raw = json.dumps(changes, separators=(",", ":"))
    if len(raw) > 45000:
        for key in ("before", "after"):
            if changes[key]:
                changes[key]["participant_count"] = len(changes[key].pop("shares", {}))
        raw = json.dumps(changes)
    return raw
