"""Seeded synthetic authoring and comparison. No expected fields enter the exports."""
import argparse
from collections import Counter
import json
from random import Random

from adapter import normalize, unique
from compare import provider, existing
from reconcile import snapshot
from simulate import simulate

FAMILIES = ("repeat", "partial", "split", "misallocated", "missing", "duplicate",
            "concurrent", "short", "over", "replay", "ambiguous", "hidden_swap")


def author(rng, family, withheld=None):
    # Pick permitted principal and fault before materializing observations.
    amount = rng.randint(500, 900000) * 2
    delta = rng.randint(1, amount // 10)
    first = rng.randint(amount // 4, amount // 2 - 1)
    fixture = dict(repeat=7, partial=13, split=17, misallocated=16, missing=11,
                   duplicate=6, concurrent=22, short=1, over=1, replay=2,
                   ambiguous=19, hidden_swap=15)[family]
    label = dict(repeat="paid_once", partial="partially_restored", split="restored",
                 misallocated="allocation_mismatch", missing="incomplete",
                 duplicate="duplicate_debit", concurrent="duplicate_debit",
                 short="missing_credit", over="excess_credit", replay="restored",
                 ambiguous="allocation_unknown", hidden_swap="allocation_mismatch")[family]
    debit = amount if family in ("duplicate", "concurrent") else 0
    credit = {"short": -delta, "over": delta}.get(family, 0)
    if family == "missing":
        debit = credit = None
    if family == "concurrent":
        credit = None
    expected = dict(label=label, debit=debit, credit=credit,
                    unmapped=amount if family == "concurrent" else 0)
    d = simulate(fixture)
    d["instructions"] = dict.fromkeys(d["instructions"], amount)
    amounts = {
        "partial": [first, first],
        "split": [first, first, amount-first, delta, amount-first-delta],
        "misallocated": [first, first-delta, amount-first, amount-first+delta],
        "ambiguous": [amount//2]*4,
        # Hidden truth assigns the second amount to the first leg and vice versa.
        "hidden_swap": [first, amount-first, amount-first, first],
        "short": [amount, amount-delta], "over": [amount, amount+delta],
    }
    values = iter(amounts.get(family, []))
    for e in d["events"]:
        e["pence"] = next(values, amount) if e["state"] == "credit" else amount
        if family == "hidden_swap":
            ref = e.pop("refund_leg", None)
            if ref is not None and withheld is not None:
                withheld.append(dict(entry=e["entry"], cash_entry=ref, observed=d["cutoff"]))
        e["observed"] += rng.randint(0, 5)
    rng.shuffle(d["events"])
    return d, expected


def totals_only(data):
    # A PSP with deduplicated books and linked cash but no allocation register.
    rows = list(unique(data["events"]))
    result = {}
    for i, principal in data["instructions"].items():
        if not all(data["complete"].values()):
            result[i] = "incomplete"
            continue
        outgoing = [e for e in rows if e["source"] == "cash" and e["instruction"] == i]
        refs = {e["scheme"] for e in outgoing}
        returned = sum(e["pence"] for e in rows if e["source"] == "cash"
                       and e["state"] == "credit" and e["original"] in refs)
        ledger = Counter()
        for e in rows:
            if e["source"] == "ledger" and e["instruction"] == i:
                ledger[e["state"]] += e["pence"]
        if ledger["debit"] > principal:
            result[i] = "duplicate_debit"
        elif ledger["credit"] != returned:
            result[i] = "missing_credit" if ledger["credit"] < returned else "excess_credit"
        elif returned:
            result[i] = "restored" if returned == principal else "partially_restored"
        else:
            result[i] = "paid_once"
    return result


def run(seed=186, rounds=40):
    rng = Random(seed)
    counts, failures = {}, Counter()
    paired = dict(cases=rounds, unresolved_without_links=0, false_restorations=0,
                  detected_with_register=0, signed_errors_verified=0)
    for family in FAMILIES:
        scores = dict(provider=0, existing=0, totals_only=0, uk=0, amounts=0, permutation=0)
        for _ in range(rounds):
            withheld = []
            raw, truth = author(rng, family, withheld)
            data = normalize(raw)
            end = data["cutoff"]
            detail, account = snapshot(data, end)
            actual = {i: r["verdict"] for i, r in detail.items()}
            for name, output in (("provider", provider(data, end)), ("existing", existing(data, end)),
                                 ("totals_only", totals_only(data)), ("uk", actual)):
                scores[name] += output == dict.fromkeys(data["instructions"], truth["label"])
            scores["amounts"] += (account["unmatched_pence"] == truth["unmapped"] and
                                  all((r["debit_error"], r["credit_error"]) ==
                                      (truth["debit"], truth["credit"]) for r in detail.values()))
            if withheld:
                row = detail["i1"]
                paired["unresolved_without_links"] += row["verdict"] == "allocation_unknown"
                paired["false_restorations"] += row["verdict"] in ("restored", "partially_restored")
                enriched = normalize(dict(raw, allocation_register=withheld))
                verified = snapshot(enriched, end)[0]["i1"]
                paired["detected_with_register"] += verified["verdict"] == truth["label"]
                amounts = {e["entry"]: e["pence"] for e in raw["events"] if e["state"] == "credit"}
                paired["signed_errors_verified"] += all(
                    verified["legs"][r["cash_entry"]]["error"] ==
                    amounts[r["entry"]] - amounts[r["cash_entry"]] for r in withheld)
            raw["events"].reverse()
            reversed_rows, other = snapshot(normalize(raw), end)
            keys = ("verdict", "debit_error", "credit_error", "findings", "availability")
            scores["permutation"] += (account == other and all(
                row[k] == reversed_rows[i][k] for i, row in detail.items() for k in keys))
        counts[family] = scores
        failures.update({k: rounds-v for k,v in scores.items()})
    strict_misses = failures["uk"]
    return dict(seed=seed, per_family=rounds, cases=rounds*len(FAMILIES),
                uk_outcomes=dict(exact_labels=rounds*len(FAMILIES)-strict_misses,
                                 withheld_unresolved=paired["unresolved_without_links"],
                                 other_misses=strict_misses-paired["unresolved_without_links"]),
                passes=counts, failures=dict(failures), hidden_swap_replay=paired)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=186)
    parser.add_argument("--rounds", type=int, default=40)
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("rounds must be positive")
    print(json.dumps(run(args.seed, args.rounds), indent=2, sort_keys=True))
