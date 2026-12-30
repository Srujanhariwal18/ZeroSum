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

os.environ.update(APP_SECRET="a" * 40, SETUP_KEY="b" * 32, LOCAL_FILE="test.json")
import main as a


@pytest.fixture(autouse=True)
def clean(tmp_path):
    a.cache = None
    a.store = a.Local(tmp_path / "db.json")
    a.limits.clear()


client = TestClient(a.app)


class User:
    def __init__(self, name, code=None, status=201):
        self.key = ec.generate_private_key(ec.SECP256R1())
        key = base64.b64encode(
            self.key.public_key().public_bytes(
                Encoding.X962, PublicFormat.UncompressedPoint
            )
        ).decode()
        d = self.call(
            "POST",
            "group/join" if code else "group/create",
            dict(name=name, code=code or "b" * 32, key=key, pin="123456"),
            status,
        )
        self.id = d.get("id")
        self.token = d.get("session", "")
        self.code = d.get("invite")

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
    w = User("Kit", c["activation"])
    assert w.id == c["id"]
    w.token = ""
    w.call("GET", "members", status=401)
    w.call("POST", "unlock", dict(pin="000000"), 403)
    w.token = w.call("POST", "unlock", dict(pin="123456"))["session"]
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
    x.call("DELETE", "expenses/" + e, status=403)
    s.call("PUT", "expenses/" + e, bill(s, 10000, x, y))
    assert s.call("GET", "expenses/" + e)["shares"][s.id] == 3334
    s.call("DELETE", "expenses/" + e)
    assert s.call("GET", "balances/" + s.id)["net"] == 0
    s.call("PATCH", "members/" + y.id + "/deactivate")
    s.call("POST", "expenses", bill(s, 100, y), 422)
    assert s.call("GET", "balances/" + y.id)["net"] == -4000


def test_payment():
    u = User("U")
    v = User("V", u.code)
    v.call("POST", "expenses", bill(u, 20000, v), 201)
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
    b = bill(v, 10000, u)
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
    assert data["category"] == {"Other": 80000}


def test_lost_ack(monkeypatch):
    u = User("A")
    commit = a.store.commit

    def failed(old, new):
        commit(old, new)
        a.unavailable()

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
    from storage import FIELDS, Sheets, empty

    s = Sheets.__new__(Sheets)
    s.ids = {}
    s.uncertain = 0
    tables = {}
    names = {}

    def fake(path="", body=None, params=None):
        if path == "":
            return {
                "sheets": [
                    {
                        "properties": {
                            "title": k,
                            "sheetId": id,
                            "gridProperties": {"rowCount": 1000},
                        }
                    }
                    for id, k in names.items()
                ]
            }
        if path == "/values:batchGet":
            return {"valueRanges": [{"values": tables[k]} for k in FIELDS]}
        assert path == ":batchUpdate"
        for req in body["requests"]:
            if "addSheet" in req:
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
    a.store = s
    u = User("Ann")
    v = User("Vic", u.code)
    e = u.call("POST", "expenses", bill(v, 123, v, u), 201)
    u.call("PUT", "expenses/" + e["id"], bill(u, 10))
    assert len(s.load()["PARTICIPANTS"]) == 1
    assert s.load()["EXPENSES"][0]["amount_paise"] == 10


def test_recovery_and_revocation(monkeypatch, capsys):
    import recover, sys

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
    w = User("friend", code)
    assert w.id == v.id and w.call("GET", "balances/" + w.id)["net"] == -300
    User("friend", code, 403)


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
