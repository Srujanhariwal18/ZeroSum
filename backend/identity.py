import base64
import hmac
import os
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric import ec, utils
from cryptography.hazmat.primitives.hashes import SHA256
from fastapi import HTTPException

from storage import FIELDS

secret = os.environ["APP_SECRET"].encode()


def digest(s):
    return hmac.new(secret, s.encode(), "sha256").hexdigest()


def check(ok, msg="Forbidden", status=403):
    if not ok:
        raise HTTPException(status, msg)


def setting(d, key, value=None):
    for row in d["SETTINGS"]:
        if row["setting_key"] == key:
            if value is not None:
                row["setting_value"] = value
            return row["setting_value"]
    if value is not None:
        d["SETTINGS"].append(dict(setting_key=key, setting_value=value))
    return value


def find(d, table, id):
    for row in d[table]:
        if row[FIELDS[table][0]] == id:
            return row
    raise HTTPException(404, "Record not found")


def public(key):
    try:
        return ec.EllipticCurvePublicKey.from_encoded_point(
            ec.SECP256R1(), base64.b64decode(key, validate=True)
        )
    except ValueError:
        raise HTTPException(422, "Invalid device key")


def auth(r, d, op):
    h = r.headers
    id = h.get("x-member", "")
    device = setting(d, "device:" + id)
    check(device, "Activate this device first", 401)
    m = find(d, "MEMBERS", id)
    check(m["status"] == "active", "Member inactive", 401)
    verify_device(r, id, device, op)
    if r.url.path != "/api/unlock":
        token = h.get("x-session", "")
        expiry, _, mac = token.partition(".")
        check(
            expiry.isascii()
            and expiry.isdigit()
            and len(expiry) <= 12
            and int(expiry) > time.time()
            and mac.isascii()
            and hmac.compare_digest(mac, digest(id + device + expiry)),
            "Unlock this device",
            401,
        )
    return m


def session(id, key):
    exp = str(int(time.time()) + 30 * 86400)
    return dict(member_id=id, session=exp + "." + digest(id + key + exp))


def verify_device(r, id, device, op):
    h = r.headers
    ts = h.get("x-time", "")
    try:
        assert_time = abs(time.time() - int(ts)) < 300
        sig = base64.b64decode(h.get("x-signature", ""), validate=True)
        if not assert_time or len(sig) != 64:
            raise ValueError()
        msg = "\n".join([id, ts, op, r.method, r.url.path, r.state.body])
        public(device).verify(
            utils.encode_dss_signature(
                int.from_bytes(sig[:32]), int.from_bytes(sig[32:])
            ),
            msg.encode(),
            ec.ECDSA(SHA256()),
        )
    except (ValueError, InvalidSignature):
        raise HTTPException(401, "Device signature invalid or expired")
