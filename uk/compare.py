"""Two comparator boundaries. No labels or fixture identifiers."""
import sys
from pathlib import Path

from adapter import unique
from reconcile import movements

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evaluations.cross_channel_recovery.evaluate import evaluate
sys.path.pop(0)


def provider(data, now):
    # Resource-local handler. No PSP statement reconciliation or intent dedup.
    rows = list(unique(r for r in data["events"] if r["observed"] <= now))
    debits = movements(rows, "cash", "debit")
    credits = movements(rows, "cash", "credit")
    result = {}
    for i in data["instructions"]:
        own = [r for r in rows if r["instruction"] == i]
        refs = {d["scheme"] for d in debits if d["instruction"] == i and d["scheme"]}
        latest = {}
        for e in sorted(own, key=lambda e: e["occurred"]):
            if e["source"] in ("lookup", "status"):
                latest[e["payment"]] = e["state"]
        if any(not c["original"] or sum(d["scheme"] == c["original"] for d in debits) != 1 for c in credits):
            v = "unlinked"
        elif any(c["original"] in refs for c in credits) or "returned" in latest.values():
            v = "return_observed"
        elif any(e["source"] == "receiver" for e in own):
            v = "available"
        elif any(e["source"] == "scheme" for e in own):
            v = "availability_unknown"
        elif "accepted" in latest.values():
            v = "accepted"
        elif any(d["instruction"] == i for d in debits):
            v = "paid_once"
        else:
            v = "pending"
        result[i] = v
    return result


def existing(data, now):
    trace = dict(schema="cross-channel-trace-v1", case_id="offline", repetition=1, provenance={},
                 terminal_tick=now, starting_balance_minor=0, decision_snapshots=[],
                 instructions=[dict(instruction_id=i, amount_minor=a, currency="GBP",
                                    deadline_tick=data["cutoff"]+1) for i, a in data["instructions"].items()],
                 feed_status=dict.fromkeys("AB", "complete" if all(data["complete"].values()) else "partial"),
                 channel_events={"A": [], "B": []}, attempt_mapping=[], bank_events=[])
    seen = set()
    for e in unique(r for r in data["events"] if r["observed"] <= now):
        ch = "A" if e["channel"] == "app" else "B"
        link = dict(channel=ch, attempt_id=e["attempt"], local_id=e["payment"], instruction_id=e["instruction"])
        fields = dict(tick=e["observed"], amount_minor=e["pence"], currency="GBP", **link)
        if e["source"] == "ledger":
            kind = "DEBIT" if e["state"] == "debit" else "CORRECTION"
            trace["bank_events"].append(dict(fields, kind=kind, event_id=e["entry"]))
        elif e["source"] == "cash" and e["state"] == "debit":
            # One posted outbound movement represents both roles in v1.
            for kind in ("SETTLEMENT", "PROVIDER_POST"):
                trace["channel_events"][ch].append(dict(fields, kind=kind, event_id=e["entry"]+kind))
        elif e["source"] not in ("client", "lookup", "status"):
            continue
        if e["attempt"] not in seen:
            seen.add(e["attempt"])
            trace["attempt_mapping"].append(dict(link, created_tick=e["observed"]))
    mapping = {"duplicate_settlement": "duplicate_debit", "unresolved": "pending"}
    return {r["instruction_id"]: mapping.get(r["financial"], r["financial"])
            for r in evaluate(trace)["instructions"]}
