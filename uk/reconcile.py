"""Observation-only UK reconciliation. Times are simulated seconds."""
from collections import defaultdict
from adapter import unique


def movements(rows, source, direction):
    return [r for r in rows if r["source"] == source and r["state"] == direction]


def total(rows):
    return sum(e["pence"] for e in rows)


def unique_assignment(legs, missing, budget=10000):
    """Find one exact cover by entry identity. A second solution or timeout vetoes it."""
    residual = {k: v["cash"] - v["ledger"] for k, v in legs.items()}
    if min(residual.values()) < 0 or sum(residual.values()) != total(missing):
        return None
    ordered = sorted(missing, key=lambda p: (-p["pence"], p["entry"]))
    solution = None
    path = {}

    def search(index):
        nonlocal solution, budget
        if index == len(ordered):
            if solution is not None:
                return False
            solution = path.copy()
            return True
        posting = ordered[index]
        for key, remaining in residual.items():
            budget -= 1
            if budget < 0:
                return False
            if remaining < posting["pence"]:
                continue
            path[posting["entry"]] = key
            residual[key] -= posting["pence"]
            if not search(index + 1):
                return False
            residual[key] = remaining
        return True

    if len(ordered) <= 64 and search(0):
        return solution
    return None


def allocations(returns, postings, verified):
    """Use only cash entry IDs belonging to this instruction."""
    legs = {r["entry"]: dict(cash=r["pence"], ledger=0, entries=[], error=None)
            for r in returns}
    unknown, missing, inferred = [], [], {}

    for posting in postings:
        ref = posting.get("refund_leg")
        if ref is None:
            if len(legs) != 1:
                missing.append(posting)
                continue
            ref = next(iter(legs))
            inferred[posting["entry"]] = ref
        if ref not in legs:
            unknown.append(posting["entry"])
            continue
        legs[ref]["ledger"] += posting["pence"]
        legs[ref]["entries"].append(posting["entry"])
    if missing:
        if verified and not unknown and legs:
            inferred = unique_assignment(legs, missing) or {}
        for posting in missing:
            ref = inferred.get(posting["entry"])
            if ref is None:
                unknown.append(posting["entry"])
            else:
                legs[ref]["ledger"] += posting["pence"]
                legs[ref]["entries"].append(posting["entry"])
    if verified and not unknown:
        for leg in legs.values():
            leg["error"] = leg["ledger"] - leg["cash"]
    return legs, unknown, inferred


def reconcile(data, now):
    rows = list(unique(e for e in data["events"] if e["observed"] <= now))
    refs = defaultdict(list)
    for d in movements(rows, "cash", "debit"):
        if d["scheme"]:
            refs[d["scheme"]].append(d["instruction"])
    credits, unmatched = defaultdict(list), []
    for c in movements(rows, "cash", "credit"):
        ids = refs.get(c["original"], [])
        if len(ids) == 1:
            credits[ids[0]].append(c)
        else:
            unmatched.append(c)
    result = {}
    for i, amount in data["instructions"].items():
        own = [r for r in rows if r["instruction"] == i and not (r["source"] == "cash" and r["state"] == "credit")]
        cash = movements(own, "cash", "debit")
        debits = movements(own, "ledger", "debit")
        restorations = movements(own, "ledger", "credit")
        statuses = {}
        for r in sorted(own, key=lambda r: r["occurred"]):
            if r["source"] in ("status", "lookup"):
                statuses[r["payment"]] = r["state"]
            elif r["source"] == "client":
                statuses.setdefault(r["payment"], "unknown")
        qualified = any(r["source"] == "scheme" for r in own)
        posted = any(r["source"] == "receiver" for r in own)
        returned = "returned" in statuses.values()
        cd, cc, ld, lc = map(total, (cash, credits[i], debits, restorations))
        complete = all(data["complete"].values())
        final = now == data["cutoff"]
        unclear = bool(unmatched) or (returned and not cc)
        # Compare distinct posting totals per instruction, capped at authorised principal.
        debit_error = ld - (amount if cash else 0)
        credit_error = lc - min(cc, amount)
        legs, unassigned, inferred = allocations(
            credits[i], restorations, complete and final and not unclear and cc <= amount
            and len(cash) == 1 and cd == amount and not debit_error)
        if not complete:
            verdict = "incomplete"
        elif unclear:
            verdict = "unlinked"
        elif len(cash) > 1 or len(debits) > 1:
            verdict = "duplicate_debit"
        elif (cd and cd != amount) or cc > amount:
            verdict = "cash_mismatch"
        elif credit_error > 0:
            verdict = "excess_credit"
        elif debit_error or credit_error:
            verdict = ("missing_credit" if credit_error < 0 and not debit_error else "ledger_mismatch") if final else "pending"
        elif unassigned:
            verdict = "allocation_unknown" if final else "pending"
        elif any(leg["cash"] != leg["ledger"] for leg in legs.values()):
            verdict = "allocation_mismatch" if final else "pending"
        elif cc:
            verdict = "restored" if cc == amount else "partially_restored"
        elif posted:
            verdict = "available"
        elif qualified:
            verdict = "availability_unknown"
        elif "accepted" in statuses.values():
            verdict = "accepted"
        elif cd:
            verdict = "paid_once"
        else:
            verdict = "pending"
        result[i] = dict(legs=legs, inferred_entries=inferred, unassigned_entries=unassigned,
                         verdict=verdict, submission=statuses, scheme="qualified" if qualified else "unknown",
                         availability="posted" if posted else "unknown",
                         cash_debit=cd, cash_credit=cc, ledger_debit=ld, ledger_credit=lc,
                         customer_delta=lc-ld if data["complete"]["ledger"] else None,
                         debit_error=debit_error if complete and final else None,
                         credit_error=credit_error if complete and final and not unclear else None,
                         unmatched_pence=total(unmatched), evidence=[e["event"] for e in own + credits[i]])
    return result
