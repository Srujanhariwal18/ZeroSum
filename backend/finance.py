from collections import Counter, defaultdict
from datetime import date

from storage import unavailable


def revision(d):
    return d["ACTIVITY_LOGS"][-1]["log_id"] if d["ACTIVITY_LOGS"] else ""


def suggestions(rows):
    # A connected settlement component needs at least size-1 edges.
    # Maximize disjoint zero-sum components by counting zero prefixes over permutations.
    ids = [k for k, x in rows.items() if x["net"]]
    if len(ids) > 16:
        return greedy(rows)
    size = 1 << len(ids)
    sums = [0] * size
    count = [0] * size
    previous = [0] * size
    for mask in range(1, size):
        bits = mask
        low = mask & -mask
        sums[mask] = sums[mask ^ low] + rows[ids[low.bit_length() - 1]]["net"]
        best = -1
        while bits:
            bit = bits & -bits
            sub = mask ^ bit
            if count[sub] > best:
                best = count[sub]
                previous[mask] = sub
            bits ^= bit
        count[mask] = best + int(sums[mask] == 0)
    mask = size - 1
    result = []
    group = {}
    while mask:
        nxt = previous[mask]
        id = ids[(mask ^ nxt).bit_length() - 1]
        group[id] = rows[id]
        if sums[nxt] == 0:
            result.extend(greedy(group))
            group = {}
        mask = nxt
    return result


def split(amount, payer, chosen):
    ids = list(dict.fromkeys([payer, *chosen]))
    q, r = divmod(amount, len(ids))
    return {id: q + (i < r) for i, id in enumerate(ids)}


def category_for(value):
    """Group legacy labels on read without rewriting historical bills."""
    if value in {
        "Food",
        "Groceries",
        "Dining",
        "Snacks",
        "Breakfast",
        "Lunch",
        "Dinner",
    }:
        return "Food"
    return value if value in {"Petrol", "Tea"} else "Others"


def history(d, all_records=False):
    parts = defaultdict(dict)
    for p in d["PARTICIPANTS"]:
        parts[p["expense_id"]][p["member_id"]] = p["share_amount_paise"]
    return [
        dict(e, category=category_for(e["category"]), shares=parts[e["expense_id"]])
        for e in reversed(d["EXPENSES"])
        if all_records or e["status"] != "deleted"
    ]


def ledger(d):
    result = {
        x["member_id"]: dict(**x, paid=0, share=0, sent=0, received=0, visits=0)
        for x in d["MEMBERS"]
    }
    for e in history(d, True):
        payer = e["paid_by_member_id"]
        if payer not in e["shares"] or sum(e["shares"].values()) != e["amount_paise"]:
            unavailable()
        if e["status"] != "active":
            continue
        result[payer]["paid"] += e["amount_paise"]
        for id, amount in e["shares"].items():
            result[id]["share"] += amount
            result[id]["visits"] += 1
    for s in d["SETTLEMENTS"]:
        if s["status"] == "confirmed":
            result[s["from_member_id"]]["sent"] += s["amount_paise"]
            result[s["to_member_id"]]["received"] += s["amount_paise"]
    for x in result.values():
        x["net"] = x["paid"] - x["share"] + x["sent"] - x["received"]
    if sum(x["net"] for x in result.values()):
        unavailable()
    return result


def greedy(rows):
    import heapq

    debt = [(v["net"], k) for k, v in rows.items() if v["net"] < 0]
    credit = [(-v["net"], k) for k, v in rows.items() if v["net"] > 0]
    for q in (debt, credit):
        heapq.heapify(q)
    result = []
    while debt:
        a, x = heapq.heappop(debt)
        b, y = heapq.heappop(credit)
        n = min(-a, -b)
        result.append(dict(from_member_id=x, to_member_id=y, amount_paise=n))
        if a + n:
            heapq.heappush(debt, (a + n, x))
        if b + n:
            heapq.heappush(credit, (b + n, y))
    return result


def overview(d, m):
    rows = ledger(d)
    periods = {k: Counter() for k in ["daily", "weekly", "monthly", "category"]}
    count = 0
    for e in d["EXPENSES"]:
        if e["status"] != "active":
            continue
        count += 1
        day = e["expense_date"]
        for k, label in zip(
            periods,
            [
                day,
                date.fromisoformat(day).strftime("%G-W%V"),
                day[:7],
                category_for(e["category"]),
            ],
        ):
            periods[k][label] += e["amount_paise"]
    bills = history(d)
    bills.sort(key=lambda b: b["expense_date"], reverse=True)
    return dict(
        revision=revision(d),
        reviews=[b for b in bills if b["status"] != "active"],
        history_count=len(bills),
        payment_count=len(d["SETTLEMENTS"]),
        me=m["member_id"],
        members=list(rows.values()),
        expenses=bills[:20],
        settlements=d["SETTLEMENTS"][:-21:-1],
        suggestions=suggestions(rows),
        total=sum(periods["daily"].values()),
        outstanding=sum(max(0, x["net"]) for x in rows.values()),
        visits=count,
        **periods,
    )
