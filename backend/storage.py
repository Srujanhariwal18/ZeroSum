import json
import os
import random
import time
from pathlib import Path

import requests
from fastapi import HTTPException
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import AuthorizedSession
from google.oauth2.service_account import Credentials

FIELDS = {
    k: v.split()
    for k, v in {
        "MEMBERS": "member_id member_name status role joined_at updated_at",
        "EXPENSES": "expense_id description amount_paise paid_by_member_id expense_date notes created_by created_at updated_at status category",
        "PARTICIPANTS": "participant_id expense_id member_id share_amount_paise",
        "SETTLEMENTS": "settlement_id from_member_id to_member_id amount_paise settlement_date status notes recorded_by created_at",
        "SETTINGS": "setting_key setting_value",
        "ACTIVITY_LOGS": "log_id member_id action entity_type entity_id details created_at",
    }.items()
}


def empty():
    return {k: [] for k in FIELDS}


def unavailable():
    raise HTTPException(
        503, "Storage unavailable or inconsistent. Refresh before retrying."
    )


class Local:
    def __init__(self, path):
        self.path = Path(path)

    def load(self):
        return (
            json.loads(self.path.read_text(encoding="utf8"))
            if self.path.exists()
            else empty()
        )

    def commit(self, old, new):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(new), encoding="utf8")
        tmp.replace(self.path)
        if self.load() != new:
            unavailable()


def cell(x):
    return {"userEnteredValue": {"numberValue" if type(x) == int else "stringValue": x}}


class Sheets:
    def __init__(self):
        cred = Credentials.from_service_account_info(
            json.loads(os.environ["GOOGLE_SERVICE_ACCOUNT_JSON"]),
            scopes=["https://www.googleapis.com/auth/spreadsheets"],
        )
        self.http = AuthorizedSession(cred)
        self.url = (
            "https://sheets.googleapis.com/v4/spreadsheets/" + os.environ["SHEET_ID"]
        )
        self.ids = {}
        self.uncertain = 0

    def call(self, path="", body=None, params=None):
        for i in range(4):
            try:
                r = self.http.request(
                    "POST" if body else "GET",
                    self.url + path,
                    json=body,
                    params=params,
                    timeout=25,
                )
                if r.ok:
                    return r.json()
                if r.status_code != 429 and (body or r.status_code < 500):
                    break
            except (requests.RequestException, GoogleAuthError, ValueError):
                if body:
                    break
            if i < 3:
                time.sleep(2**i + random.random())
        unavailable()

    def init(self):
        meta = self.call(
            params={
                "fields": "sheets(properties(sheetId,title,gridProperties(rowCount)))"
            }
        )
        self.ids = {
            p["title"]: p["sheetId"] for p in (x["properties"] for x in meta["sheets"])
        }
        self.capacity = {
            x["properties"]["title"]: x["properties"]
            .get("gridProperties", {})
            .get("rowCount", 0)
            for x in meta["sheets"]
        }
        missing = [k for k in FIELDS if k not in self.ids]
        if missing:
            ops = []
            for k in missing:
                n = max([0, *self.ids.values()]) + 1
                self.ids[k] = n
                ops.append(
                    {
                        "addSheet": {
                            "properties": {
                                "sheetId": n,
                                "title": k,
                                "gridProperties": {
                                    "frozenRowCount": 1,
                                    "columnCount": len(FIELDS[k]),
                                    "rowCount": 1000,
                                },
                            }
                        }
                    }
                )
                ops.append(self.update(k, 0, [FIELDS[k]]))
            self.ids = {}
            self.call(":batchUpdate", {"requests": ops})
            self.init()

    def update(self, k, i, rows):
        return {
            "updateCells": {
                "start": {"sheetId": self.ids[k], "rowIndex": i, "columnIndex": 0},
                "fields": "userEnteredValue",
                "rows": [{"values": [cell(x) for x in row]} for row in rows],
            }
        }

    def load(self):
        if time.monotonic() < self.uncertain:
            unavailable()
        if not self.ids:
            self.init()
        data = self.call(
            "/values:batchGet",
            params={
                "ranges": ["'" + k + "'" for k in FIELDS],
                "valueRenderOption": "UNFORMATTED_VALUE",
            },
        )
        db = empty()
        for (k, cols), block in zip(FIELDS.items(), data["valueRanges"], strict=True):
            rows = block.get("values", [])
            if not rows or rows[0] != cols:
                unavailable()
            for row in rows[1:]:
                if not row or not row[0] or len(row) > len(cols):
                    unavailable()
                db[k].append(dict(zip(cols, row + [""] * (len(cols) - len(row)))))
        return db

    def commit(self, old, new):
        ops = []
        for k, cols in FIELDS.items():
            needed = len(new[k]) + 1
            if needed > self.capacity[k]:
                ops.append(
                    {
                        "appendDimension": {
                            "sheetId": self.ids[k],
                            "dimension": "ROWS",
                            "length": max(1000, needed - self.capacity[k]),
                        }
                    }
                )
            start = None
            rows = []
            for i, row in enumerate(new[k]):
                if i < len(old[k]) and old[k][i] == row:
                    continue
                if start is None or i != start + len(rows):
                    if rows:
                        ops.append(self.update(k, start + 1, rows))
                    rows = []
                    start = i
                rows.append([row[c] for c in cols])
            if rows:
                ops.append(self.update(k, start + 1, rows))
            if len(old[k]) > len(new[k]):
                ops.append(
                    {
                        "repeatCell": {
                            "range": {
                                "sheetId": self.ids[k],
                                "startRowIndex": needed,
                                "endRowIndex": len(old[k]) + 1,
                            },
                            "cell": {},
                            "fields": "userEnteredValue",
                        }
                    }
                )
        self.ids = {}
        try:
            self.call(":batchUpdate", {"requests": ops})
        except HTTPException:
            # Never replay an ambiguous write. Allow time for the server to finish.
            self.uncertain = time.monotonic() + 190
            raise
        if self.load() != new:
            self.uncertain = float("inf")
            unavailable()
