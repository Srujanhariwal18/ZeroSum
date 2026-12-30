import hmac
import json
import os
import secrets
import threading
import time
import unicodedata
from collections import Counter
from datetime import date, datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StrictInt

from finance import history, ledger, overview, revision, split, suggestions
from identity import (
    auth,
    check,
    digest,
    find,
    public,
    secret,
    session,
    setting,
    verify_device,
)
from integrity import audit_change, validate
from storage import Local, Sheets

app = FastAPI(
    title="Friends Expense Tracker",
    description="Sign requests with the registered device. See README for the protocol. Amounts are integer paise.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")],
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
    allow_headers=["*"],
)

setup = os.environ["SETUP_KEY"]
if len(secret) < 32 or len(setup) < 16:
    raise RuntimeError("Set strong APP_SECRET and SETUP_KEY")
store = Local(os.environ["LOCAL_FILE"]) if os.getenv("LOCAL_FILE") else Sheets()
lock = threading.Lock()
cache = None
until = 0
limits = Counter()
reports = {}


def uid():
    return str(uuid4())


@app.exception_handler(RequestValidationError)
async def invalid(r, e):
    return JSONResponse(
        {"detail": ", ".join(str(x["loc"][-1]) + " " + x["msg"] for x in e.errors())},
        422,
    )


@app.middleware("http")
async def prepare(r: Request, next):
    if r.method != "OPTIONS":
        minute = int(time.time() / 60)
        if minute != getattr(app.state, "minute", 0):
            limits.clear()
            app.state.minute = minute
        sensitive = r.url.path in (
            "/api/group/create",
            "/api/group/join",
            "/api/device/recover",
            "/api/unlock",
        )
        k = (r.client.host if r.client else "-", sensitive)
        limits[k] += 1
        if limits[k] > (15 if sensitive else 180):
            return JSONResponse({"detail": "Try again next minute"}, 429)
        data = bytearray()
        async for part in r.stream():
            data.extend(part)
            if len(data) > 4000000:
                return JSONResponse({"detail": "Request too large"}, 413)
        r._body = bytes(data)
        try:
            r.state.body = r._body.decode("utf8")
        except UnicodeDecodeError:
            return JSONResponse({"detail": "UTF-8 required"}, 400)
    res = await next(r)
    res.headers["Cache-Control"] = "no-store"
    return res


def run(r, fn, table="", guest=False):
    global cache, until
    write = bool(table)
    op = r.headers.get("idempotency-key", "")
    if write:
        try:
            check(str(UUID(op)) == op, "Use a UUID Idempotency-Key", 422)
        except ValueError:
            raise HTTPException(422, "UUID Idempotency-Key required")
    with lock:
        if (
            cache is None
            or time.monotonic() >= until
            or (write and isinstance(store, Sheets))
        ):
            if cache is None or not isinstance(store, Sheets) or store.changed():
                cache = None
                loaded = store.load()
                validate(loaded)
                cache = loaded
            until = time.monotonic() + 10
        m = None if guest else auth(r, cache, op)
        if not write:
            return fn(cache, m)
        fingerprint = digest(
            r.method + r.url.path + r.state.body + r.headers.get("x-member", "")
        )
        for log in reversed(cache["ACTIVITY_LOGS"]):
            if log["log_id"] == op:
                check(
                    log["details"].split("|", 1)[0] == fingerprint,
                    "Operation ID reused",
                    409,
                )
                return {"id": log["entity_id"], "duplicate": True}
        d = {
            k: [row.copy() for row in rows] if k != "ACTIVITY_LOGS" else rows.copy()
            for k, rows in cache.items()
        }
        now = datetime.now(timezone.utc).isoformat()
        result = fn(d, m, now)
        d["ACTIVITY_LOGS"].append(
            dict(
                log_id=op,
                member_id=m["member_id"] if m else result["id"],
                action=r.method + " " + r.url.path,
                entity_type=table,
                entity_id=result["id"],
                details=fingerprint + "|" + audit_change(cache, d, table, result),
                created_at=now,
            )
        )
        validate(d)
        until = 0
        old, cache = cache, None
        store.commit(old, d)
        reports.clear()
        cache = d
        until = time.monotonic() + 10
        return result


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Name(Input):
    name: str = Field(min_length=1, max_length=70)


class Pin(Input):
    pin: str = Field(default="", pattern=r"^([0-9]{6,12})?$")


class Register(Name, Pin):
    key: str = Field(max_length=100)
    code: str = Field(min_length=8, max_length=200)


def norm(s):
    return " ".join(unicodedata.normalize("NFKC", s).casefold().split())


def unique(d, name, skip=None):

    check(
        all(
            x["member_id"] == skip or norm(x["member_name"]) != norm(name)
            for x in d["MEMBERS"]
        ),
        "Name already registered",
        409,
    )


def add(d, name, t, admin=False):
    unique(d, name)
    id = uid()
    d["MEMBERS"].append(
        dict(
            member_id=id,
            member_name=name,
            status="active",
            role="admin" if admin else "member",
            joined_at=t,
            updated_at=t,
        )
    )
    return id


def admin(m):
    check(m["role"] == "admin")


def group_code(seed):
    raw = digest("group-code:" + seed)[:10].upper()
    return "ZS-" + raw[:5] + "-" + raw[5:]


def invite(d):
    seed = uid()
    setting(d, "invite-seed", seed)
    code = group_code(seed)
    setting(d, "invite", digest(code))
    return code


def register(r, b, first):
    def action(d, m, t):
        public(b.key)
        check(
            all(x["setting_value"] != b.key for x in d["SETTINGS"]),
            "Device already registered",
            409,
        )
        if first:
            check(
                not d["MEMBERS"] and hmac.compare_digest(digest(setup), digest(b.code)),
                "Invalid setup key or already configured",
            )
            id = add(d, b.name, t, True)
        else:
            id = setting(d, "claim:" + digest(b.code))
            check(id, "Invalid recovery code")
            expiry = setting(d, "expiry:" + digest(b.code))
            check(expiry, "Use a device reset code")
            check(not expiry or int(expiry) > time.time(), "Activation code expired")
            person = find(d, "MEMBERS", id)
            check(
                person["member_name"] == b.name and person["status"] == "active",
                "Check name and activation code",
            )
            setting(d, "claim:" + digest(b.code), "")
        setting(d, "device:" + id, b.key)
        setting(d, "pin:" + id, digest(id + b.pin))
        return {
            "id": id,
            **session(id, b.key),
            **({"invite": invite(d)} if first else {}),
        }

    return run(r, action, "MEMBERS", True)


@app.post("/api/group/create", status_code=201)
def create(r: Request, b: Register):
    return register(r, b, True)


class JoinRequest(Name):
    key: str = Field(max_length=100)
    code: str = Field(min_length=8, max_length=200)


def requests_for(d):
    for row in d["SETTINGS"]:
        if row["setting_key"].startswith("join:"):
            request = json.loads(row["setting_value"])
            if request["status"] == "pending":
                yield request


def request_for(d, id):
    raw = setting(d, "join:" + id)
    check(raw, "Request not found", 404)
    return json.loads(raw)


def available(d, key):
    check(
        all(
            x["setting_value"] != key
            for x in d["SETTINGS"]
            if x["setting_key"].startswith("device:")
        ),
        "Device already registered",
        409,
    )


@app.post("/api/group/join", status_code=202)
def join(r: Request, b: JoinRequest):
    def action(d, m, t):
        public(b.key)
        code = b.code.upper() if setting(d, "invite-seed") else b.code
        check(
            hmac.compare_digest(setting(d, "invite") or "", digest(code)),
            "Invalid group code",
        )
        available(d, b.key)
        for item in requests_for(d):
            if item["key"] == b.key and norm(item["name"]) == norm(b.name):
                return dict(id=item["id"], status="pending")
            check(
                norm(item["name"]) != norm(b.name) and item["key"] != b.key,
                "A request already exists for this name or device",
                409,
            )
        match = next(
            (x for x in d["MEMBERS"] if norm(x["member_name"]) == norm(b.name)), None
        )
        if match:
            check(
                match["status"] == "active"
                and match["role"] == "member"
                and setting(d, "device:" + match["member_id"]) is None,
                "Name already registered. Use Recover access if this is your account.",
                409,
            )
        id = uid()
        entry = dict(
            id=id,
            name=b.name,
            key=b.key,
            status="pending",
            created_at=t,
            link=match["member_id"] if match else None,
        )
        setting(d, "join:" + id, json.dumps(entry))
        return dict(id=id, status="pending")

    return run(r, action, "SETTINGS", True)


@app.get("/api/group/join/status")
def join_status(r: Request):
    def action(d, m):
        id = r.headers.get("x-member", "")
        item = request_for(d, id)
        verify_device(r, id, item["key"], r.headers.get("idempotency-key", ""))
        if item["status"] == "approved":
            member = item["member_id"]
            check(
                setting(d, "device:" + member) == item["key"]
                and setting(d, "pin:" + member) == digest(member)
                and find(d, "MEMBERS", member)["status"] == "active",
                "This device is no longer approved",
                401,
            )
            return dict(status="approved", **session(member, item["key"]))
        return dict(status=item["status"])

    return run(r, action, guest=True)


@app.patch("/api/group/requests/{request_id}/{decision}")
def decide(r: Request, request_id: str, decision: Literal["approve", "reject"]):
    def action(d, m, t):
        admin(m)
        item = request_for(d, request_id)
        check(item["status"] == "pending", "Request already handled", 409)
        if decision == "approve":
            available(d, item["key"])
            id = item["link"]
            if id:
                person = find(d, "MEMBERS", id)
                check(
                    person["status"] == "active"
                    and person["role"] == "member"
                    and norm(person["member_name"]) == norm(item["name"])
                    and setting(d, "device:" + id) is None,
                    "Profile changed. Reject the request and verify the friend again.",
                    409,
                )
            else:
                id = add(d, item["name"], t)
            setting(d, "device:" + id, item["key"])
            setting(d, "pin:" + id, digest(id))
            item.update(status="approved", member_id=id)
        else:
            item["status"] = "rejected"
        setting(d, "join:" + request_id, json.dumps(item))
        return dict(id=request_id, status=item["status"], reason=item["name"])

    return run(r, action, "SETTINGS")


@app.get("/api/group/invite")
def show_code(r: Request):
    def action(d, m):
        admin(m)
        seed = setting(d, "invite-seed")
        return dict(invite=group_code(seed) if seed else None)

    return run(r, action)


@app.post("/api/device/recover", status_code=201)
def restore_device(r: Request, b: Register):
    return register(r, b, False)


@app.post("/api/unlock")
def unlock(r: Request, b: Pin):
    def action(d, m):
        id = m["member_id"]
        check(
            hmac.compare_digest(digest(id + b.pin), setting(d, "pin:" + id)),
            "Incorrect PIN",
        )
        return session(id, setting(d, "device:" + id))

    return run(r, action)


@app.post("/api/group/invite")
def rotate(r: Request):
    def action(d, m, t):
        admin(m)
        for item in requests_for(d):
            item["status"] = "rejected"
            setting(d, "join:" + item["id"], json.dumps(item))
        return dict(id=m["member_id"], invite=invite(d))

    return run(r, action, "SETTINGS")


@app.get("/api/group/details")
def details(r: Request):
    return run(r, lambda d, m: dict(me=m, members=len(d["MEMBERS"]), currency="INR"))


@app.get("/api/group/members")
@app.get("/api/members")
def members(r: Request):
    return run(r, lambda d, m: d["MEMBERS"])


@app.post("/api/members", status_code=201)
def member(r: Request, b: Name):
    def action(d, m, t):
        admin(m)
        id = add(d, b.name, t)
        return dict(id=id)

    return run(r, action, "MEMBERS")


@app.patch("/api/members/{member_id}")
def rename(r: Request, member_id: str, b: Name):
    def action(d, m, t):
        check(m["role"] == "admin" or m["member_id"] == member_id)
        unique(d, b.name, member_id)
        find(d, "MEMBERS", member_id).update(member_name=b.name, updated_at=t)
        return dict(id=member_id)

    return run(r, action, "MEMBERS")


@app.patch("/api/members/{member_id}/deactivate")
def leave(r: Request, member_id: str):
    def action(d, m, t):
        admin(m)
        check(member_id != m["member_id"], "Cannot deactivate owner", 409)
        find(d, "MEMBERS", member_id).update(status="inactive", updated_at=t)
        return dict(id=member_id)

    return run(r, action, "MEMBERS")


class Money(Input):
    amount_paise: int = Field(strict=True, gt=0, le=99999999999)
    notes: str = Field(default="", max_length=500)


class Version(Input):
    version: str
    reason: str = Field(default="", max_length=300)


def check_version(e, version):
    check(
        version == e["updated_at"],
        "This expense changed. Refresh and reopen it before saving.",
        409,
    )


class Expense(Money):
    version: str | None = None
    description: str = Field(min_length=1, max_length=120)
    paid_by_member_id: UUID
    expense_date: date
    participants: list[UUID]
    category: Literal[
        "Other",
        "Groceries",
        "Rent",
        "Utilities",
        "Travel",
        "Transport",
        "Shopping",
        "Dining",
        "Entertainment",
        "Health",
        "Education",
        "Subscriptions",
        "Gifts",
        "Household",
        "Tea",
        "Coffee",
        "Snacks",
        "Breakfast",
        "Lunch",
        "Dinner",
    ] = "Other"
    custom_shares: dict[UUID, StrictInt] | None = None


def save(r, b, id=None):
    def action(d, m, t):
        data = b.model_dump(mode="json")
        version = data.pop("version")
        custom = data.pop("custom_shares")
        shares = split(
            b.amount_paise, data["paid_by_member_id"], data.pop("participants")
        )
        check(
            shares.keys()
            <= {x["member_id"] for x in d["MEMBERS"] if x["status"] == "active"},
            "Select active members only",
            422,
        )
        if custom is not None:
            check(
                custom.keys() == shares.keys()
                and all(x >= 0 for x in custom.values())
                and sum(custom.values()) == b.amount_paise,
                "Exact shares must cover every participant and total the bill",
                422,
            )
            shares = {k: custom[k] for k in shares}
        if id:
            e = editable(d, m, id)
            check_version(e, version)
            check(e["status"] != "disputed", "Resolve the dispute first", 409)
            # Fill holes from the tail instead of shifting all subsequent rows.
            parts = d["PARTICIPANTS"]
            positions = [i for i, p in enumerate(parts) if p["expense_id"] == id]
            for index in reversed(positions[len(shares) :]):
                parts[index] = parts[-1]
                parts.pop()
        else:
            e = dict(
                expense_id=uid(),
                created_by=m["member_id"],
                created_at=t,
                status="active",
            )
            d["EXPENSES"].append(e)
            positions = []
        e.update(**data, updated_at=t)
        e["status"] = (
            "active" if m["member_id"] == e["paid_by_member_id"] else "pending"
        )
        positions = iter(positions)
        for member, amount in shares.items():
            index = next(positions, len(d["PARTICIPANTS"]))
            d["PARTICIPANTS"][index : index + 1] = [
                dict(
                    participant_id=uid(),
                    expense_id=e["expense_id"],
                    member_id=member,
                    share_amount_paise=amount,
                )
            ]
        return dict(id=e["expense_id"], shares=shares, version=t, status=e["status"])

    return run(r, action, "EXPENSES")


def editable(d, m, id):
    e = find(d, "EXPENSES", id)
    check(e["created_by"] == m["member_id"] or m["role"] == "admin")
    check(e["status"] != "deleted", "Already deleted", 409)
    return e


@app.post("/api/expenses", status_code=201)
def expense(r: Request, b: Expense):
    return save(r, b)


@app.put("/api/expenses/{expense_id}")
def edit(r: Request, expense_id: str, b: Expense):
    return save(r, b, expense_id)


@app.delete("/api/expenses/{expense_id}")
def delete(r: Request, expense_id: str, b: Version):
    def action(d, m, t):
        e = editable(d, m, expense_id)
        check_version(e, b.version)
        e.update(status="deleted", updated_at=t)
        return dict(id=expense_id)

    return run(r, action, "EXPENSES")


@app.get("/api/expenses")
def expenses(r: Request):
    return run(r, lambda d, m: history(d))


@app.get("/api/expenses/{expense_id}")
def detail(r: Request, expense_id: str):
    def action(d, m):
        check(
            find(d, "EXPENSES", expense_id)["status"] != "deleted",
            "Expense not found",
            404,
        )
        return next(e for e in history(d) if e["expense_id"] == expense_id)

    return run(r, action)


@app.get("/api/balances")
@app.get("/api/analytics/members")
def balances(r: Request):
    return run(r, lambda d, m: list(ledger(d).values()))


@app.get("/api/balances/{member_id}")
def balance(r: Request, member_id: str):
    def action(d, m):
        find(d, "MEMBERS", member_id)
        return ledger(d)[member_id]

    return run(r, action)


class Payment(Money):
    from_member_id: UUID
    to_member_id: UUID
    settlement_date: date
    status: Literal["pending", "confirmed"] = "pending"


def valid_payment(d, s):
    rows = ledger(d)
    f, t = s["from_member_id"], s["to_member_id"]
    check(f != t and f in rows and t in rows, "Select two different members", 422)
    check(
        s["amount_paise"] <= min(-rows[f]["net"], rows[t]["net"]),
        "Amount exceeds current balances",
        409,
    )


@app.get("/api/settlements/suggestions")
def suggest(r: Request):
    return run(r, lambda d, m: suggestions(ledger(d)))


@app.get("/api/settlements")
def payments(r: Request):
    return run(r, lambda d, m: d["SETTLEMENTS"][::-1])


@app.post("/api/settlements", status_code=201)
def pay(r: Request, b: Payment):
    def action(d, m, t):
        s = dict(
            settlement_id=uid(),
            **b.model_dump(mode="json"),
            recorded_by=m["member_id"],
            created_at=t,
        )
        check(
            m["role"] == "admin"
            or m["member_id"]
            in (
                [s["to_member_id"]]
                if s["status"] == "confirmed"
                else [s["from_member_id"], s["to_member_id"]]
            ),
            "Only the receiver or admin can confirm. Send as pending instead.",
        )
        valid_payment(d, s)
        d["SETTLEMENTS"].append(s)
        return dict(id=s["settlement_id"])

    return run(r, action, "SETTLEMENTS")


def transition(r, id, confirm):
    def action(d, m, t):
        s = find(d, "SETTLEMENTS", id)
        pending = s["status"] == "pending"
        check(
            m["role"] == "admin"
            or m["member_id"] == s["to_member_id"]
            or (pending and not confirm and m["member_id"] == s["from_member_id"])
        )
        check(
            pending or (not confirm and s["status"] == "confirmed"),
            "Invalid settlement state",
            409,
        )
        if confirm:
            valid_payment(d, s)
        s["status"] = "confirmed" if confirm else "cancelled"
        return dict(id=id)

    return run(r, action, "SETTLEMENTS")


@app.patch("/api/settlements/{settlement_id}/confirm")
def confirm(r: Request, settlement_id: str):
    return transition(r, settlement_id, True)


@app.patch("/api/settlements/{settlement_id}/cancel")
def cancel(r: Request, settlement_id: str):
    return transition(r, settlement_id, False)


@app.get("/api/analytics/overview")
def dashboard(r: Request):
    def get(d, m):
        key = revision(d)
        if key not in reports:
            reports.clear()
            reports[key] = overview(d, m)
        pending = (
            [{k: v for k, v in item.items() if k != "key"} for item in requests_for(d)]
            if m["role"] == "admin"
            else []
        )
        return dict(reports[key], me=m["member_id"], requests=pending)

    return run(r, get)


@app.get("/api/analytics/monthly")
def monthly(r: Request):
    return run(r, lambda d, m: overview(d, m)["monthly"])


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/api/revision")
def current(r: Request):
    return run(r, lambda d, m: dict(revision=revision(d)))


@app.get("/api/audit")
def audit(r: Request, offset: int = 0):
    def action(d, m):
        admin(m)
        return [
            dict(
                log,
                details=json.loads(log["details"].split("|", 1)[1])
                if "|" in log["details"]
                else {},
            )
            for log in d["ACTIVITY_LOGS"][::-1][max(offset, 0) : max(offset, 0) + 30]
        ]

    return run(r, action)


@app.get("/api/expenses/{expense_id}/activity")
def activity(r: Request, expense_id: str):
    def action(d, m):
        check(
            find(d, "EXPENSES", expense_id)["status"] != "deleted",
            "Expense not found",
            404,
        )
        return [
            dict(
                log,
                details=json.loads(log["details"].split("|", 1)[1])
                if "|" in log["details"]
                else {},
            )
            for log in reversed(d["ACTIVITY_LOGS"])
            if log["entity_id"] == expense_id
        ]

    return run(r, action)


@app.patch("/api/expenses/{expense_id}/{decision}")
def review(
    r: Request,
    expense_id: str,
    decision: Literal["approve", "dispute", "resolve", "reject"],
    b: Version,
):
    def action(d, m, t):
        e = find(d, "EXPENSES", expense_id)
        check(e["status"] != "deleted", "Expense not found", 404)
        check_version(e, b.version)
        if decision == "approve":
            check(
                m["member_id"] == e["paid_by_member_id"], "Only the payer can approve"
            )
            check(e["status"] == "pending", "Approval no longer required", 409)
            status = "active"
        elif decision == "dispute":
            check(
                m["role"] == "admin"
                or any(
                    p["member_id"] == m["member_id"] and p["expense_id"] == expense_id
                    for p in d["PARTICIPANTS"]
                )
            )
            check(
                e["status"] in ("pending", "active") and b.reason,
                "Enter a reason for this dispute",
                422,
            )
            status = "disputed"
        else:
            admin(m)
            check(e["status"] == "disputed" and b.reason, "Provide a resolution", 422)
            status = "deleted" if decision == "reject" else "pending"
        e.update(status=status, updated_at=t)
        return dict(id=expense_id, reason=b.reason)

    return run(r, action, "EXPENSES")


@app.post("/api/members/{member_id}/recover")
def recovery(r: Request, member_id: str):
    def action(d, m, t):
        admin(m)
        person = find(d, "MEMBERS", member_id)
        check(
            person["role"] != "admin" and person["status"] == "active",
            "Use offline recovery for the owner",
            409,
        )
        for row in d["SETTINGS"]:
            if (
                row["setting_key"].startswith("claim:")
                and row["setting_value"] == member_id
            ):
                row["setting_value"] = ""
        setting(d, "device:" + member_id, "")
        setting(d, "pin:" + member_id, "")
        code = secrets.token_urlsafe(24)
        setting(d, "claim:" + digest(code), member_id)
        setting(d, "expiry:" + digest(code), str(int(time.time()) + 900))
        return dict(id=member_id, activation=code)

    return run(r, action, "MEMBERS")
