"""Install a live, human-readable view in an existing ZeroSum database once."""

from local import data_home, saved_connection
from storage import FIELDS, Sheets

TITLE = "ZeroSum"
MONEY = {"type": "CURRENCY", "pattern": '"₹"#,##0.00'}
DARK = {"red": 0.07, "green": 0.25, "blue": 0.20}
MINT = {"red": 0.87, "green": 0.95, "blue": 0.90}
WHITE = {"red": 1, "green": 1, "blue": 1}


def recent(table, columns, limit, status_col, excluded):
    # Dates are ISO strings. Break ties with the creation timestamp.
    created = "H" if table == "EXPENSES" else "I"
    values = ",".join(columns + [f"{table}!{created}2:{created}"])
    return (
        f"=IFNA(ARRAY_CONSTRAIN(SORT(FILTER(ARRAYFORMULA(HSTACK({values})),"
        f'{table}!A2:A<>"",{table}!{status_col}2:{status_col}<>"{excluded}"),'
        f'1,FALSE,7,FALSE),{limit},6),"")'
    )


def name(column):
    return f"VLOOKUP({column},MEMBERS!A2:B,2,FALSE)"


def view_rows():
    bills = recent(
        "EXPENSES",
        [
            "EXPENSES!E2:E",
            "EXPENSES!B2:B",
            name("EXPENSES!D2:D"),
            "EXPENSES!C2:C/100",
            'IF(REGEXMATCH(EXPENSES!K2:K,"^(Food|Groceries|Dining|Snacks|Breakfast|Lunch|Dinner)$"),"Food",IF(REGEXMATCH(EXPENSES!K2:K,"^(Petrol|Tea)$"),EXPENSES!K2:K,"Others"))',
            "EXPENSES!J2:J",
        ],
        15,
        "J",
        "deleted",
    )
    payments = recent(
        "SETTLEMENTS",
        [
            "SETTLEMENTS!E2:E",
            name("SETTLEMENTS!B2:B"),
            name("SETTLEMENTS!C2:C"),
            "SETTLEMENTS!D2:D/100",
            "SETTLEMENTS!F2:F",
            "SETTLEMENTS!G2:G",
        ],
        10,
        "F",
        "cancelled",
    )
    return {
        1: ["ZeroSum", "Group spending", "", "", "", ""],
        2: [
            "Total spent",
            "Active expenses",
            "Members",
            "Repaid",
            "Bills to review",
            "Pending payments",
        ],
        3: [
            '=SUMIF(EXPENSES!J2:J,"active",EXPENSES!C2:C)/100',
            '=COUNTIF(EXPENSES!J2:J,"active")',
            '=COUNTIF(MEMBERS!C2:C,"active")',
            '=SUMIF(SETTLEMENTS!F2:F,"confirmed",SETTLEMENTS!D2:D)/100',
            '=COUNTIF(EXPENSES!J2:J,"pending")+COUNTIF(EXPENSES!J2:J,"disputed")',
            '=COUNTIF(SETTLEMENTS!F2:F,"pending")',
        ],
        4: ["Latest 15 expenses", "Only active expenses count towards total spending."],
        5: ["Date", "Expense", "Paid by", "Amount", "Category", "Status"],
        6: [bills],
        21: [
            "Latest 10 payments",
            "Only confirmed payments count towards the repaid total.",
        ],
        22: ["Date", "From", "To", "Amount", "Status", "Notes"],
        23: [payments],
        33: [
            "How to update",
            "Add or edit records in ZeroSum. This view updates automatically.",
        ],
    }


def install(db):
    meta = db.call(params={"fields": "sheets(properties(sheetId,title))"})
    ids = {s["properties"]["title"]: s["properties"]["sheetId"] for s in meta["sheets"]}
    if TITLE in ids:
        return ids[TITLE]
    if not FIELDS.keys() <= ids.keys():
        raise SystemExit("Open your existing ZeroSum database first.")
    gid = max(ids.values()) + 1
    props = {
        "title": TITLE,
        "sheetId": gid,
        "index": 0,
        "gridProperties": {
            "rowCount": 33,
            "columnCount": 6,
            "hideGridlines": True,
            "frozenRowCount": 3,
        },
    }
    ops = [{"addSheet": {"properties": props}}]
    source = view_rows()
    rows = []
    for n in range(1, 34):
        band = n in (1, 4, 21, 33)
        heading = n in (2, 5, 22)
        cells = []
        for col in range(6):
            fmt = {
                "backgroundColor": DARK
                if band
                else MINT
                if heading or n == 3
                else WHITE,
                "textFormat": {
                    "foregroundColor": WHITE if band else DARK,
                    "bold": band or heading or n == 3,
                    "fontSize": 14 if n == 3 else 10,
                },
                "verticalAlignment": "MIDDLE",
                "wrapStrategy": "WRAP",
            }
            if (n == 3 and col in (0, 3)) or (
                col == 3 and (6 <= n <= 20 or 23 <= n <= 32)
            ):
                fmt["numberFormat"] = MONEY
            cell = {"userEnteredFormat": fmt}
            if col < len(source.get(n, [])):
                value = source[n][col]
                cell["userEnteredValue"] = {
                    "formulaValue" if value.startswith("=") else "stringValue": value
                }
            cells.append(cell)
        rows.append({"values": cells})
    ops.append(
        {
            "updateCells": {
                "start": {"sheetId": gid, "rowIndex": 0, "columnIndex": 0},
                "fields": "userEnteredValue,userEnteredFormat",
                "rows": rows,
            }
        }
    )
    for n in (1, 4, 21, 33):
        ops.append(
            {
                "mergeCells": {
                    "range": {
                        "sheetId": gid,
                        "startRowIndex": n - 1,
                        "endRowIndex": n,
                        "startColumnIndex": 1,
                        "endColumnIndex": 6,
                    },
                    "mergeType": "MERGE_ALL",
                }
            }
        )
    for i, width in enumerate([165, 235, 155, 140, 150, 175]):
        ops.append(
            {
                "updateDimensionProperties": {
                    "range": {
                        "sheetId": gid,
                        "dimension": "COLUMNS",
                        "startIndex": i,
                        "endIndex": i + 1,
                    },
                    "properties": {"pixelSize": width},
                    "fields": "pixelSize",
                }
            }
        )
    ops.append(
        {
            "updateDimensionProperties": {
                "range": {
                    "sheetId": gid,
                    "dimension": "ROWS",
                    "startIndex": 0,
                    "endIndex": 33,
                },
                "properties": {"pixelSize": 34},
                "fields": "pixelSize",
            }
        }
    )
    db.call(":batchUpdate", {"requests": ops})
    return gid


if __name__ == "__main__":
    saved_connection(data_home())
    print("Overview tab ID", install(Sheets()))
