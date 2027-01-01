"""Deterministic synthetic observations. No expected labels."""
from copy import deepcopy


CASES = range(1, 24)


def simulate(n):
    if n not in CASES:
        raise ValueError("case must be 1..23")
    instructions = {"i1": 10000}
    if n in (4, 7):
        instructions["i2"] = 10000
    events = []

    def emit(t, source, state, p=1, occurred=None, pence=10000):
        k = len(events) + 1
        credit = state == "credit"
        inbound = credit and source == "cash"
        row = dict(source=source, observed=t, occurred=t if occurred is None else occurred,
                   event=f"e{k}", instruction=None if inbound else f"i{1 if n == 6 else p}",
                   attempt=None if inbound else f"a{p}", channel="support" if p == 2 else "app",
                   payment="inbound" if inbound else f"p{p}", scheme="return" if inbound else f"s{p}",
                   original=f"s{p}" if inbound and n != 4 else None, currency="GBP",
                   pence=pence, state=state, entry=f"x{k}" if source in ("cash", "ledger") else None)
        events.append(row)

    if n == 22:
        data = simulate(6)
        data["events"].append(dict(simulate(4)["events"][-1], event="unmatched", entry="return"))
        return data
    if n == 23:
        data = simulate(9)
        data["events"][-1]["pence"] = 1
        return data
    if n == 5:
        emit(1, "client", "timeout")
        emit(3, "client", "410")
        emit(6, "lookup", "accepted")
    else:
        for p in range(1, 3 if n in (4, 6, 7) else 2):
            emit(p, "cash", "debit", p)
            if n != 11:
                emit(p + 1, "ledger", "debit", p)
            emit(p + 2, "status", "delivered", p)
    if n in (1, 2, 3, 4, 11, 12):
        emit(5, "cash", "credit")
        if n == 2:
            events.append(dict(events[-1], observed=6))
        if n in (1, 2, 3):
            emit(7, "ledger", "credit")
        if n != 4:
            emit(8, "status", "returned")
        if n == 3:
            emit(9, "ledger", "credit")
    if n == 13:
        emit(5, "cash", "credit", pence=3750)
        emit(7, "ledger", "credit", pence=3750)
    if n == 14:
        emit(5, "cash", "credit")
        emit(7, "ledger", "credit", pence=5000)
        emit(8, "status", "returned")
        emit(9, "ledger", "credit", pence=5000)
    if n in (15, 16, 17, 18):
        emit(5, "cash", "credit", pence=4000)
        first = events[-1]["entry"]
        emit(7, "ledger", "credit", pence=3000 if n == 16 else 4000)
        events[-1]["refund_leg"] = first
        emit(9, "cash", "credit", pence=6000)
        events[-1].update(payment="inbound2", scheme="return2")
        second = events[-1]["entry"]
        amounts = {16: [7000], 17: [2000, 4000]}.get(n, [6000])
        for tick, value in enumerate(amounts, 11):
            emit(tick, "ledger", "credit", pence=value)
            if n != 18:
                events[-1]["refund_leg"] = second
    if n in (19, 20, 21):
        # Equal legs, unique split, and two ways to partition distinct entries.
        first, amounts = {19: (5000, [5000, 5000]), 20: (4000, [3500, 4000, 2500]),
                          21: (4000, [4000, 3000, 2000, 1000])}[n]
        emit(5, "cash", "credit", pence=first)
        emit(6, "cash", "credit", pence=10000-first)
        events[-1].update(payment="inbound2", scheme="return2")
        for tick, value in enumerate(amounts, 7):
            emit(tick, "ledger", "credit", pence=value)
    if n in (8, 9):
        emit(4, "scheme", "qualified")
        if n == 9:
            emit(18, "receiver", "posted")
    if n == 10:
        emit(7, "status", "processing", occurred=0)
    return dict(instructions=instructions, cutoff=20, complete=dict(cash=True, ledger=n != 11),
                events=sorted(events, key=lambda e: e["observed"]))


def griffin_export(data):
    out = deepcopy(data)
    for e in out["events"]:
        if e["source"] in ("cash", "lookup", "status"):
            e["payment-url"] = "/v0/payments/" + e.pop("payment")
            e["unique-scheme-identifier"] = e.pop("scheme")
            e["original-unique-scheme-identifier"] = e.pop("original")
            amount = e.pop("pence")
            e["payment-amount"] = {"currency": e.pop("currency"), "value": f"{amount//100}.{amount%100:02}"}
            key = "direction" if e["source"] == "cash" else "submission-status"
            state = e.pop("state")
            e[key] = "delivered" if state == "accepted" else state
    return out


def starling_export(data):
    """Joined settled account feed. All return linkage is local evidence."""
    out = deepcopy(data)
    for row in out["events"]:
        if row["source"] == "cash":
            row.update(feedItemUid=row.pop("entry"), status="SETTLED",
                       direction={"credit": "IN", "debit": "OUT"}[row.pop("state")],
                       amount=dict(currency=row.pop("currency"), minorUnits=row.pop("pence")))
    return out
