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


def allocations(returns, postings, verified, register):
    """Use only cash entry IDs belonging to this instruction."""
    legs = {r["entry"]: dict(cash=r["pence"], ledger=0, entries=[], error=None)
            for r in returns}
    unknown, missing, inferred = [], [], {}

    for posting in postings:
        ref = posting.get("refund_leg")
        linked = register.get(posting["entry"], set())
        if linked:
            if len(linked) != 1 or (ref is not None and ref not in linked):
                unknown.append(posting["entry"])
                continue
            ref = next(iter(linked))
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
        # A unique arithmetic fit cannot establish the historical assignment.
        # Retain the candidate for review without posting it into verified totals.
        unknown.extend(posting["entry"] for posting in missing)
    if verified and not unknown:
        for leg in legs.values():
            leg["error"] = leg["ledger"] - leg["cash"]
    return legs, unknown, inferred


def receiver_confirmed(cash, receipts, amount):
    # A receiver record is a full-posting assertion, never an additive fragment.
    if len(cash) != 1 or not receipts:
        return False
    outbound = cash[0]
    keys = ("scheme", "attempt", "channel", "payment", "pence")
    return bool(outbound["scheme"] and outbound["pence"] == amount
                and len({r["entry"] or r["event"] for r in receipts}) == 1
                and all(all(r[k] == outbound[k] for k in keys) for r in receipts))


def reconcile(data, now):
    return snapshot(data, now)[0]


def snapshot(data, now):
    rows = list(unique(e for e in data["events"] if e["observed"] <= now))
    register = defaultdict(set)
    for link in data.get("allocation_register", []):
        if link["observed"] <= now:
            register[link["entry"]].add(link["cash_entry"])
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
        receipts = [r for r in own if r["source"] == "receiver"]
        posted = receiver_confirmed(cash, receipts, amount) and data["complete"]["cash"]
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
            and len(cash) == 1 and cd == amount and not debit_error, register)
        findings = []
        if len(cash) > 1 or len(debits) > 1:
            findings.append("duplicate_debit")
        if any(d["pence"] != amount for d in cash) or cc > amount:
            findings.append("cash_mismatch")
        if lc > amount or (complete and not unclear and credit_error > 0):
            findings.append("excess_credit")
        if complete and final:
            if debit_error and "duplicate_debit" not in findings:
                findings.append("ledger_mismatch")
            if not unclear and credit_error < 0:
                findings.append("missing_credit")
        if not complete:
            findings.append("incomplete")
        if unclear:
            findings.append("unlinked")
        if receipts and not posted:
            findings.append("availability_unknown")
        if findings:
            verdict = findings[0]
        elif debit_error or credit_error:
            verdict = "pending"
        elif unassigned:
            verdict = "allocation_unknown" if final else "pending"
        elif any(leg["cash"] != leg["ledger"] for leg in legs.values()):
            verdict = "allocation_mismatch" if final else "pending"
        elif cc:
            verdict = "restored" if cc == amount else "partially_restored"
        elif posted:
            verdict = "available"
        elif qualified or receipts:
            verdict = "availability_unknown"
        elif "accepted" in statuses.values():
            verdict = "accepted"
        elif cd:
            verdict = "paid_once"
        else:
            verdict = "pending"
        if not findings:
            findings.append(verdict)
        evidence = {r["entry"]: sorted(register[r["entry"]]) for r in restorations
                    if r["entry"] in register}
        result[i] = dict(register_links=evidence, findings=findings, legs=legs, inferred_entries=inferred, unassigned_entries=unassigned,
                         verdict=verdict, submission=statuses, scheme="qualified" if qualified else "unknown",
                         availability="posted" if posted else "unknown",
                         cash_debit=cd, cash_credit=cc, ledger_debit=ld, ledger_credit=lc,
                         customer_delta=lc-ld if data["complete"]["ledger"] else None,
                         debit_error=debit_error if complete and final else None,
                         credit_error=credit_error if complete and final and not unclear else None,
                         evidence=[e["event"] for e in own + credits[i]])
    return result, dict(unmatched_pence=total(unmatched),
                        unmatched_entries=[e["entry"] for e in unmatched])
