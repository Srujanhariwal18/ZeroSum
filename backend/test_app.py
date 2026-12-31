import base64
import json
import os
import time
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.asymmetric import ec, utils
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi.testclient import TestClient

os.environ.pop("BACKUP_DIR", None)
os.environ.update(APP_SECRET="a" * 40, SETUP_KEY="b" * 32, LOCAL_FILE="test.json")
import main as a


@pytest.fixture(autouse=True)
def clean(tmp_path):
    a.cache = None
    a.store = a.Local(tmp_path / "db.json")
    a.limits.clear()


client = TestClient(a.app)


class User:
    def __init__(self, name, code=None, status=201, *, pending=False, recovery=False):
        self.key = ec.generate_private_key(ec.SECP256R1())
        key = base64.b64encode(
            self.key.public_key().public_bytes(
                Encoding.X962, PublicFormat.UncompressedPoint
            )
        ).decode()
        joining = bool(code) and not recovery
        path = (
            "group/join"
            if joining
            else "device/recover"
            if recovery
            else "group/create"
        )
        payload = dict(name=name, code=code or "b" * 32, key=key)
        if not joining:
            payload["pin"] = "123456"
        d = self.call(
            "POST", path, payload, 202 if joining and status == 201 else status
        )
        self.id = d.get("id")
        self.token = d.get("session", "")
        self.code = d.get("invite")
        if not code:
            User.owner = self
        if joining and not pending and self.id:
            User.owner.call("PATCH", f"group/requests/{self.id}/approve")
            self.finish()

    def finish(self):
        d = self.call("GET", "group/join/status")
        self.id = d["member_id"]
        self.token = d["session"]

    def call(self, method, path, data=None, status=200, op=None):
        op = op or str(uuid4())
        ts = str(int(time.time()))
        body = json.dumps(data) if data else ""
        path = "/api/" + path
        h = {"Content-Type": "application/json", "Idempotency-Key": op}
        if hasattr(self, "id"):
            msg = "\n".join([self.id, ts, op, method, path, body])
            sig = utils.decode_dss_signature(
                self.key.sign(msg.encode(), ec.ECDSA(SHA256()))
            )
            h.update(
                {
                    "x-member": self.id,
                    "x-session": self.token,
                    "x-time": ts,
                    "x-signature": base64.b64encode(
                        b"".join(i.to_bytes(32) for i in sig)
                    ).decode(),
                }
            )
        res = client.request(method, path, headers=h, content=body)
        assert res.status_code == status, res.text
        return res.json()


def test_identity():
    u = User("Owner")
    v = User("Vic", u.code)
    User(" vic ", u.code, 409)
    User("New", "badinvitation", 403)
    v.call("PATCH", "members/" + u.id, dict(name="X"), 403)
    c = u.call("POST", "members", dict(name="Kit"), 201)
    w = User("Kit", u.code)
    assert w.id == c["id"]
    w.token = ""
    w.call("GET", "members", status=401)
    w.call("POST", "unlock", dict(pin="000000"), 403)
    w.token = w.call("POST", "unlock", dict(pin=""))["session"]
    assert len(w.call("GET", "members")) == 3
    w.key = v.key
    w.call("GET", "members", status=401)


def bill(payer, amount, *people):
    return dict(
        description="Tea",
        amount_paise=amount,
        paid_by_member_id=payer.id,
        expense_date="2026-01-01",
        participants=[x.id for x in people],
    )


def test_scenario():
    s = User("Srujan")
    x, y, z, w = [User(n, s.code) for n in "ABCD"]
    e = s.call("POST", "expenses", bill(s, 20000, x, y, z), 201)["id"]
    x.call("POST", "expenses", bill(x, 12000, y, w), 201)
    assert [m["net"] for m in s.call("GET", "balances")] == [
        15000,
        3000,
        -9000,
        -5000,
        -4000,
    ]
    v = s.call("GET", "expenses/" + e)["updated_at"]
    x.call("DELETE", "expenses/" + e, dict(version=v), status=403)
    s.call("PUT", "expenses/" + e, dict(bill(s, 10000, x, y), version=v))
    assert s.call("GET", "expenses/" + e)["shares"][s.id] == 3334
    s.call(
        "DELETE",
        "expenses/" + e,
        dict(version=s.call("GET", "expenses/" + e)["updated_at"]),
    )
    assert s.call("GET", "balances/" + s.id)["net"] == 0
    s.call("PATCH", "members/" + y.id + "/deactivate")
    s.call("POST", "expenses", bill(s, 100, y), 422)
    assert s.call("GET", "balances/" + y.id)["net"] == -4000


def test_payment():
    u = User("U")
    v = User("V", u.code)
    u.call("POST", "expenses", bill(u, 20000, v), 201)
    s = v.call("GET", "settlements/suggestions")[0]
    s.update(settlement_date="2026-01-02")
    p = v.call("POST", "settlements", s, 201)["id"]
    v.call("PATCH", f"settlements/{p}/confirm", status=403)
    s.update(amount_paise=4000, status="confirmed")
    u.call("POST", "settlements", s, 201)
    u.call("PATCH", f"settlements/{p}/confirm", status=409)
    u.call("PATCH", f"settlements/{p}/cancel")
    s.update(amount_paise=6000)
    u.call("POST", "settlements", s, 201)
    assert u.call("GET", "analytics/overview")["outstanding"] == 0
    u.call("POST", "settlements", s, 409)
    u.call("POST", "settlements", dict(s, to_member_id=v.id), 422)
    u.call("POST", "settlements", dict(s, amount_paise=0), 422)


def test_concurrent_and_retry():
    from concurrent.futures import ThreadPoolExecutor

    u = User("Owner")
    v = User("Friend", u.code)
    b = bill(u, 10000, v)
    op = str(uuid4())

    def submit(i):
        return u.call("POST", "expenses", b, 201, op if i < 5 else None)

    with ThreadPoolExecutor(8) as pool:
        out = list(pool.map(submit, range(12)))
    assert len({x["id"] for x in out}) == 8
    u.call("POST", "expenses", bill(u, 5), 409, op)
    a.cache = None
    data = u.call("GET", "analytics/overview")
    assert data["total"] == 80000 and len(data["expenses"]) == 8
    assert data["monthly"] == {"2026-01": 80000}
    assert data["category"] == {"Others": 80000}


def test_lost_ack(monkeypatch):
    u = User("A")
    commit = a.store.commit

    def failed(old, new):
        commit(old, new)
        from storage import unavailable

        unavailable()

    monkeypatch.setattr(a.store, "commit", failed)
    op = str(uuid4())
    u.call("POST", "expenses", bill(u, 999), 503, op)
    assert u.call("POST", "expenses", bill(u, 999), 201, op)["duplicate"]
    assert len(u.call("GET", "expenses")) == 1


def test_scale():
    ids = [str(uuid4()) for _ in range(10000)]
    shares = a.split(10000, ids[0], ids)
    assert len(shares) == sum(shares.values()) == 10000
    assert list(a.split(10000, ids[0], ids[:3]).values()) == [3334, 3333, 3333]


def test_sheets_transport(monkeypatch):
    from unittest.mock import Mock

    import requests

    from storage import Sheets

    s = Sheets.__new__(Sheets)
    s.url = "https://example.invalid"
    s.http = Mock()
    monkeypatch.setattr(time, "sleep", lambda t: None)
    ok = Mock(ok=True)
    ok.json.return_value = {"ok": True}
    s.http.request.side_effect = [
        Mock(ok=False, status_code=429),
        requests.Timeout(),
        ok,
    ]
    assert s.call()["ok"]
    s.http.request.side_effect = requests.Timeout()
    with pytest.raises(a.HTTPException):
        s.call(":batchUpdate", {"requests": [{}]})
    assert s.http.request.call_count == 4


def test_sheets_batch(monkeypatch):
    from storage import Sheets, empty

    s = Sheets.__new__(Sheets)
    s.ids = {}
    s.uncertain = 0
    tables = {}
    names = {}

    markers = []

    def fake(path="", body=None, params=None):
        if path == "":
            return {
                "namedRanges": markers,
                "sheets": [
                    {
                        "properties": {
                            "title": k,
                            "sheetId": id,
                            "gridProperties": {"rowCount": 1000},
                        }
                    }
                    for id, k in names.items()
                ],
            }
        if path == "/values:batchGet":
            import re

            result = []
            for area in params["ranges"]:
                name, _, bounds = area.partition("!")
                rows = tables[name.strip("'")]
                if bounds:
                    lo, hi = map(int, re.findall(r"[0-9]+", bounds))
                    rows = rows[lo - 1 : hi]
                result.append({"values": rows})
            return {"valueRanges": result}
        assert path == ":batchUpdate"
        for req in body["requests"]:
            if "updateNamedRange" in req:
                if (
                    not markers
                    or markers[0]["namedRangeId"]
                    != req["updateNamedRange"]["namedRange"]["namedRangeId"]
                ):
                    raise a.HTTPException(409, "stale")
            elif "deleteNamedRange" in req:
                markers.clear()
            elif "addNamedRange" in req:
                if markers:
                    raise a.HTTPException(409, "duplicate")
                markers.append(req["addNamedRange"]["namedRange"])
            elif "addSheet" in req:
                p = req["addSheet"]["properties"]
                names[p["sheetId"]] = p["title"]
                tables[p["title"]] = []
            elif "repeatCell" in req:
                r = req["repeatCell"]["range"]
                del tables[names[r["sheetId"]]][r["startRowIndex"] :]
            else:
                op = req["updateCells"]
                start = op["start"]
                rows = tables[names[start["sheetId"]]]
                index = start["rowIndex"]
                rows[index : index + len(op["rows"])] = [
                    [next(iter(c["userEnteredValue"].values())) for c in row["values"]]
                    for row in op["rows"]
                ]
        return {}

    monkeypatch.setattr(s, "call", fake)
    assert s.load() == empty()
    import copy

    stale = copy.copy(s)
    a.store = s
    u = User("Ann")
    with pytest.raises(a.HTTPException, match="409"):
        stale.commit(empty(), a.cache)
    v = User("Vic", u.code)
    e = u.call("POST", "expenses", bill(v, 123, v, u), 201)
    u.call("PUT", "expenses/" + e["id"], dict(bill(u, 10), version=e["version"]))
    assert len(s.load()["PARTICIPANTS"]) == 1
    assert s.load()["EXPENSES"][0]["amount_paise"] == 10


def test_recovery_and_revocation(monkeypatch, capsys):
    import sys

    import recover

    u = User("owner")
    v = User("friend", u.code)
    u.call("POST", "expenses", bill(u, 600, v), 201)
    monkeypatch.setattr(recover, "store", a.store)
    monkeypatch.setattr(sys, "argv", ["recover.py", v.id])
    monkeypatch.setattr("builtins.input", lambda _: v.id)
    recover.main()
    code = capsys.readouterr().out.strip().split()[-1]
    a.cache = None
    v.call("GET", "balances", status=401)
    w = User("friend", code, recovery=True)
    assert w.id == v.id and w.call("GET", "balances/" + w.id)["net"] == -300
    User("friend", code, 403, recovery=True)


def test_tampered_ledger_and_expiry():
    u = User("owner")
    u.call("POST", "expenses", bill(u, 200), 201)
    u.token = "1.invalid"
    u.call("GET", "balances", status=401)
    d = a.store.load()
    d["PARTICIPANTS"][0]["share_amount_paise"] = 201
    with pytest.raises(a.HTTPException):
        a.validate(d)


def test_mass_registration():
    u = User("Admin")
    for i in range(100):
        u.call("POST", "members", {"name": "Friend " + str(i)}, 201)
    a.cache = None
    assert len(u.call("GET", "members")) == 101


def test_stale_and_deleted():
    u = User("Admin")
    v = User("Guest", u.code)
    b = bill(v, 10000, u)
    res = v.call("POST", "expenses", b, 201)
    path = "expenses/" + res["id"]
    ver = dict(version=res["version"])
    changed = v.call("PUT", path, dict(b, **ver, amount_paise=20000))
    u.call("PUT", path, dict(b, **ver, notes="stale"), 409)
    u.call("DELETE", path, ver, 409)
    assert u.call("GET", path)["amount_paise"] == 20000
    u.call("DELETE", path, dict(version=changed["version"]))
    for key in (path, path + "/activity"):
        v.call("GET", key, status=404)
    assert (
        v.call("GET", "expenses")
        == v.call("GET", "analytics/overview")["expenses"]
        == []
    )
    v.call("GET", "audit", status=403)
    assert u.call("GET", "audit")[0]["details"]["before"]["amount_paise"] == 20000


def test_review():
    u = User("Admin")
    v = User("Payer", u.code)
    w = User("Observer", u.code)
    res = u.call("POST", "expenses", bill(v, 900, u), 201)
    path = "expenses/" + res["id"]
    ver = dict(version=res["version"])
    assert u.call("GET", "analytics/overview")["total"] == 0
    u.call("PATCH", path + "/approve", ver, 403)
    v.call("PATCH", path + "/approve", ver)
    assert w.call("GET", "analytics/overview")["total"] == 900

    def review(user, name, status=200):
        user.call(
            "PATCH",
            path + "/" + name,
            dict(
                version=user.call("GET", path)["updated_at"], reason="Incorrect split"
            ),
            status,
        )

    review(w, "dispute", 403)
    review(v, "dispute")
    assert v.call("GET", "analytics/overview")["total"] == 0
    review(v, "reject", 403)
    review(u, "resolve")
    review(v, "approve")
    assert len(v.call("GET", path + "/activity")) == 5


def test_online_recovery():
    u = User("Admin")
    v = User("Friend", u.code)
    path = "members/" + v.id + "/recover"
    v.call("POST", path, status=403)
    stale = u.call("POST", path)["activation"]
    v.call("GET", "balances", status=401)
    code = u.call("POST", path)["activation"]
    User("Friend", stale, 403, recovery=True)
    w = User("Friend", code, recovery=True)
    assert w.id == v.id
    User("Friend", code, 403, recovery=True)


def test_optimal():
    from finance import greedy, suggestions

    rows = {i: dict(net=n) for i, n in enumerate([-8, -7, -5, 10, 8, 2])}
    plan = suggestions(rows)
    assert len(plan) == 4 and len(plan) < len(greedy(rows))
    for x in plan:
        rows[x["from_member_id"]]["net"] += x["amount_paise"]
        rows[x["to_member_id"]]["net"] -= x["amount_paise"]
    assert all(x["net"] == 0 for x in rows.values())


def test_snapshots(tmp_path):
    from backup import read

    u = User("Admin")
    u.call("POST", "expenses", bill(u, 200), 201)
    path = next((tmp_path / "backups").glob("*.enc"))
    saved = read(path)
    assert saved["MEMBERS"][0]["member_id"] == u.id
    a.validate(saved)
    assert b"Admin" not in path.read_bytes()


def test_custom_shares():
    u = User("Owner")
    v = User("Member", u.code)
    b = dict(
        bill(u, 2000000, v),
        category="Others",
        description="Apartment",
        custom_shares={u.id: 1200000, v.id: 800000},
    )
    u.call("POST", "expenses", b, 201)
    assert u.call("GET", "analytics/overview")["category"] == {"Others": 2000000}
    assert v.call("GET", "balances/" + v.id)["net"] == -800000
    for custom in (
        {u.id: 2000000},
        {u.id: 2000001, v.id: -1},
        {u.id: 1200000, v.id: 800001},
        {u.id: 1200000.5, v.id: 799999.5},
    ):
        u.call("POST", "expenses", dict(b, custom_shares=custom), 422)


def test_overview_window():
    u = User("Owner")
    for n in range(25):
        u.call("POST", "expenses", dict(bill(u, n + 1), category="Petrol"), 201)
    data = u.call("GET", "analytics/overview")
    assert (
        data["total"] == 325
        and len(data["expenses"]) == 20
        and data["history_count"] == 25
    )
    assert data["revision"] == u.call("GET", "revision")["revision"]
    assert len(u.call("GET", "expenses")) == 25


def test_recovery_expiration(monkeypatch):
    u = User("Owner")
    v = User("Member", u.code)
    code = u.call("POST", "members/" + v.id + "/recover")["activation"]
    future = time.time() + 901
    monkeypatch.setattr(time, "time", lambda: future)
    User("Member", code, 403, recovery=True)


def test_balance_plan_randomized():
    import random

    rng = random.Random(810)
    for n in [2, 3, 4, 8, 10, 16, 17, 45, 101]:
        amounts = [rng.randint(-200, 200) for _ in range(n - 1)]
        amounts.append(-sum(amounts))
        plan = a.suggestions({i: dict(net=x) for i, x in enumerate(amounts)})
        for t in plan:
            debit, credit, value = (
                t["from_member_id"],
                t["to_member_id"],
                t["amount_paise"],
            )
            assert 0 < value <= min(-amounts[debit], amounts[credit])
            amounts[debit] += value
            amounts[credit] -= value
        assert not any(amounts)


def test_recovery_from_failed_verification(monkeypatch):
    u = User("Owner")
    data = a.store.load()
    a.until = 0

    def bad():
        return dict(data, EXPENSES=[{"expense_id": "broken"}])

    monkeypatch.setattr(a.store, "load", bad)
    u.call("GET", "balances", status=503)
    assert a.cache is None


def test_no_shared_code_for_recovery():
    u = User("Owner")
    key = ec.generate_private_key(ec.SECP256R1())
    payload = dict(
        name="New",
        code=u.code,
        key=base64.b64encode(
            key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
        ).decode(),
    )
    u.call("POST", "device/recover", payload, 403)
    assert len(u.call("GET", "members")) == 1


def test_restore_refuses_nonempty_target(tmp_path):
    import subprocess
    import sys

    u = User("Sam")
    u.call("POST", "expenses", bill(u, 120000), 201)
    from backup import snapshot

    snapshot(a.store.load(), tmp_path / "source")
    target = tmp_path / "restored.json"
    archive = next((tmp_path / "source").glob("*.enc"))

    def restore():
        return subprocess.run(
            [
                sys.executable,
                str(a.__file__).replace("main.py", "backup.py"),
                str(archive),
                "--restore-empty",
            ],
            env={**os.environ, "LOCAL_FILE": str(target)},
            capture_output=True,
        )

    assert restore().returncode == 0
    assert a.Local(target).load()["EXPENSES"][0]["amount_paise"] == 120000
    assert restore().returncode != 0


def test_join_is_private_until_approved():
    owner = User("Owner")
    guest = User("Friend", owner.code.lower(), pending=True)
    assert not guest.token
    assert guest.call("GET", "group/join/status") == {"status": "pending"}
    for endpoint in (
        "members",
        "balances",
        "analytics/overview",
        "expenses",
        "group/invite",
    ):
        guest.call("GET", endpoint, status=401)
    assert len(owner.call("GET", "members")) == 1
    request = owner.call("GET", "analytics/overview")["requests"][0]
    assert request["id"] == guest.id and "key" not in request
    other = User("Other", owner.code)
    assert other.call("GET", "analytics/overview")["requests"] == []
    other.call("GET", "group/invite", status=403)
    path = f"group/requests/{guest.id}/approve"
    other.call("PATCH", path, status=403)
    key = guest.key
    guest.key = other.key
    guest.call("GET", "group/join/status", status=401)
    guest.key = key
    owner.call("PATCH", path)
    owner.call("PATCH", path, status=409)
    a.cache = None
    guest.finish()
    assert guest.call("GET", "analytics/overview")["me"] == guest.id
    User(" FRIEND ", owner.code, 409)


def test_rejection_and_code_rotation():
    owner = User("Owner")
    guest = User("First", owner.code, pending=True)
    User("FIRST", owner.code, 409)
    owner.call("PATCH", f"group/requests/{guest.id}/reject")
    assert guest.call("GET", "group/join/status") == {"status": "rejected"}
    guest.call("GET", "members", status=401)
    second = User("First", owner.code, pending=True)
    next_code = owner.call("POST", "group/invite")["invite"]
    assert second.call("GET", "group/join/status") == {"status": "rejected"}
    assert owner.call("GET", "group/invite")["invite"] == next_code
    User("First", owner.code, 403)
    User("First", next_code)


def test_approval_preserves_unclaimed_ledger():
    owner = User("Owner")
    id = owner.call("POST", "members", dict(name="Sam"), 201)["id"]
    owner.call("POST", "expenses", dict(bill(owner, 10000), participants=[id]), 201)
    sam = User("sam", owner.code)
    assert sam.id == id and sam.call("GET", "balances/" + id)["net"] == -5000
    owner.call("POST", "members/" + id + "/recover")
    User("sam", owner.code, 409)


def test_session_lifetime_and_pinless_unlock(monkeypatch):
    owner = User("Owner")
    friend = User("Friend", owner.code)
    now = int(time.time())
    expiry = int(friend.token.split(".")[0])
    assert abs(expiry - now - 30 * 86400) < 10
    monkeypatch.setattr(time, "time", lambda: expiry)
    friend.call("GET", "members", status=401)
    friend.token = friend.call("POST", "unlock", dict(pin=""))["session"]
    assert friend.call("GET", "group/details")["me"]["member_id"] == friend.id


def test_reset_before_first_poll_revokes_request():
    owner = User("Owner")
    friend = User("Friend", owner.code, pending=True)
    owner.call("PATCH", f"group/requests/{friend.id}/approve")
    profile = owner.call("GET", "members")[1]["member_id"]
    code = owner.call("POST", "members/" + profile + "/recover")["activation"]
    friend.call("GET", "group/join/status", status=401)
    assert User("Friend", code, recovery=True).id == profile
    friend.call("GET", "group/join/status", status=401)


def test_concurrent_approval_is_single_use():
    from concurrent.futures import ThreadPoolExecutor

    owner = User("Owner")
    friend = User("Friend", owner.code, pending=True)

    def attempt(n):
        try:
            owner.call("PATCH", f"group/requests/{friend.id}/approve")
            return True
        except AssertionError as err:
            assert "already handled" in str(err)
            return False

    with ThreadPoolExecutor(4) as pool:
        assert sum(pool.map(attempt, range(4))) == 1
    assert len(owner.call("GET", "members")) == 2


def test_old_group_codes_upgrade():
    owner = User("Owner")
    old = "abCd12345_9"
    d = a.store.load()
    a.setting(d, "invite", a.digest(old))
    d["SETTINGS"] = [
        row for row in d["SETTINGS"] if row["setting_key"] != "invite-seed"
    ]
    a.store.commit(a.cache, d)
    a.cache = None
    assert owner.call("GET", "group/invite")["invite"] is None
    User("First", old, pending=True)
    new = owner.call("POST", "group/invite")["invite"]
    User("First", old, 403)
    assert User("First", new).token


def test_four_categories():
    from finance import category_for

    u = User("Owner")
    choices = ["Food", "Petrol", "Tea", "Others"]
    for category in choices:
        u.call(
            "POST",
            "expenses",
            dict(
                bill(u, 100),
                category=category,
                description="Taxi" if category == "Others" else category,
            ),
            201,
        )
    u.call("POST", "expenses", dict(bill(u, 100), category="Rent"), 422)
    u.call(
        "POST",
        "expenses",
        dict(bill(u, 100), category="Others", description="   "),
        422,
    )
    assert u.call("GET", "analytics/overview")["category"] == dict.fromkeys(
        choices, 100
    )
    assert category_for("Groceries") == "Food"
    assert category_for("Travel") == "Others"
