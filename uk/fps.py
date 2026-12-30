"""Offline CLI. Writes only to stdout."""
import argparse
import json
from pathlib import Path

from adapter import normalize
from compare import existing, provider
from reconcile import reconcile, snapshot
from simulate import CASES, simulate, griffin_export, starling_export


def timeline(data):
    times = sorted({e["observed"] for e in data["events"]}
                   | {r["observed"] for r in data.get("allocation_register", [])}
                   | {data["cutoff"]})
    frames = []
    for t in times:
        detail, account = snapshot(data, t)
        frames.append(dict(second=t, account=account, provider=provider(data, t), existing=existing(data, t),
                           uk={i: r["verdict"] for i, r in detail.items()}, detail=detail))
    return frames


def score(data, truth):
    start, expected = truth
    if set(expected) != set(data["instructions"]) or not 0 <= start <= data["cutoff"]:
        raise ValueError("truth register or start")
    frames = timeline(data)
    final = frames[-1]
    report = dict(first_signal=start, account=final["account"], expected=expected, observed=final["detail"])
    if any(len(values) not in (3, 4) for values in expected.values()):
        raise ValueError("expected verdict, debit and credit errors, optional leg errors")
    target = {i: values[0] for i, values in expected.items()}
    for model in ("provider", "existing", "uk"):
        actual = final[model]
        latency = None
        for frame in reversed(frames):
            if frame[model] != target:
                break
            latency = max(0, frame["second"] - start)
        report[model] = dict(verdict=actual, match=actual == target, seconds=latency,
                             missed_duplicates=sum(v in ("duplicate_debit", "excess_credit") and actual[i] != v
                                                   for i, v in target.items()),
                             false_repeat_alerts=sum(v == "paid_once" and len(target) > 1 and
                                                     actual[i] in ("duplicate_debit", "excess_credit")
                                                     for i, v in target.items()),
                             false_certainty=sum(v in ("incomplete", "unlinked", "availability_unknown", "allocation_unknown")
                                                 and actual[i] in ("available", "restored", "partially_restored", "missing_credit")
                                                 for i, v in target.items()),
                             unresolved=sum(v in ("pending", "unlinked", "incomplete", "availability_unknown",
                                                  "missing_credit", "return_observed", "allocation_unknown", "allocation_mismatch") for v in actual.values()))
    unresolved = {"pending", "unlinked", "incomplete", "availability_unknown",
                  "missing_credit", "allocation_unknown", "allocation_mismatch"}
    report["uk"]["unresolved"] = sum(bool(unresolved.intersection(r["findings"]))
                                     for r in final["detail"].values())
    report["uk"]["amounts_match"] = all(
        [final["detail"][i][k] for k in ("debit_error", "credit_error")] == values[1:3]
        and (len(values) == 3 or values[3] == {
            key: leg["error"] for key, leg in final["detail"][i]["legs"].items()})
        for i, values in expected.items())
    return report


def benchmark():
    truth = json.loads(Path(__file__).with_name("truth.json").read_text())
    cases = {f"UK{n:02}": score(normalize(simulate(n)), truth[f"UK{n:02}"]) for n in CASES}
    totals = {m: {k: sum(c[m][k] for c in cases.values()) for k in
                  ("match", "missed_duplicates", "false_repeat_alerts", "false_certainty", "unresolved")}
              for m in ("provider", "existing", "uk")}
    rows = [r for case in cases.values() for r in case["observed"].values()]
    errors = [leg["error"] for r in rows for leg in r["legs"].values() if leg["error"] is not None]
    totals["uk"].update(
        leg_excess=sum(max(0, x) for x in errors),
        leg_shortfall=sum(max(0, -x) for x in errors),
        instructions=len(rows),
        affected=sum(r["verdict"] not in ("restored", "partially_restored", "available", "accepted", "paid_once") for r in rows),
        excess_debit=sum(max(0, r["debit_error"] or 0) for r in rows),
        excess_credit=sum(max(0, r["credit_error"] or 0) for r in rows),
        missing_credit=sum(max(0, -(r["credit_error"] or 0)) for r in rows),
        unknown_credit_instructions=sum(r["credit_error"] is None for r in rows),
        unattributed_cash=sum(c["account"]["unmatched_pence"] for c in cases.values()))
    return dict(cases=cases, totals=totals)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True, dest="action")
    sim = sub.add_parser("simulate")
    sim.add_argument("number", type=int, choices=CASES)
    formats = sim.add_mutually_exclusive_group()
    formats.add_argument("--griffin", action="store_true")
    formats.add_argument("--starling", action="store_true")
    check = sub.add_parser("check")
    check.add_argument("export", type=Path)
    check.add_argument("--truth", type=Path)
    sub.add_parser("benchmark")
    args = parser.parse_args()
    try:
        if args.action == "simulate":
            result = simulate(args.number)
            if args.griffin:
                result = griffin_export(result)
            if args.starling:
                result = starling_export(result)
        elif args.action == "check":
            data = normalize(json.loads(args.export.read_text()))
            result = (score(data, json.loads(args.truth.read_text())) if args.truth
                      else dict(trace=data, timeline=timeline(data)))
        else:
            result = benchmark()
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
