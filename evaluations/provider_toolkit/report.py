"""Generate a deterministic JSON incident report from the preserved overnight traces."""
import argparse
import json
from pathlib import Path

from historical import ROOT, convert_dataset, overnight
from model import SCHEMA, write_json
from scorer import score


def build_report():
    pairs = {}
    totals = {}
    scored = {}
    for label in ("before", "after"):
        observations, expectations, alerts, totals[label] = convert_dataset(label)
        scored[label] = score(observations, expectations, alerts)
        raw = ROOT / "evidence" / ("raw" if label == "before" else "after/raw")
        fixture = json.loads((ROOT / ("fixture.json" if label == "before" else "after-fixture.json")).read_text())
        rows, _, errors = overnight.verify(fixture, raw)
        if errors or len(rows) != 36:
            raise ValueError(f"{label} historical verification failed: {errors}")
        pairs[label] = rows
    if set(pairs["before"]) != set(pairs["after"]):
        raise ValueError("paired case IDs differ")
    runs = []
    for run_id in sorted(pairs["before"]):
        old, new = pairs["before"][run_id], pairs["after"][run_id]
        data = {"case_id": run_id, "routing_before": old["routing"]["verdict"],
                "routing_after": new["routing"]["verdict"],
                "evidence_before": old["evidence"]["overall"],
                "evidence_after": new["evidence"]["overall"]}
        for label, item in (("before", old), ("after", new)):
            balance = item["balance"]
            data[label] = {"bridge_minor": balance["bridge_final_minor"],
                           "core_minor": balance["synthetic_core_final_minor"],
                           "bridge_minus_core_minor": balance["bridge_minus_core_minor"],
                           "currency": "USD", "verdict": balance["verdict"],
                           "source_ref": "evaluations/overnight-core-recovery/evidence/" +
                           ("raw/" if label == "before" else "after/raw/") + run_id + ".json"}
        runs.append(data)
    mismatch = [r for r in runs if r["before"]["verdict"] == "mismatch"]
    if (len(runs) != 36 or len(mismatch) != 6 or
            any(r["before"]["bridge_minus_core_minor"] != 30000 for r in mismatch) or
            any(r["after"]["verdict"] != "agree" for r in runs) or
            any(r["routing_before"] != "expected" or r["routing_after"] != "expected" for r in runs)):
        raise ValueError("overnight results differ from predeclared 36-case expectation")
    example_path = ROOT / "evidence/raw/capped-offline_unknown-1.json"
    example = json.loads(example_path.read_text())
    timeline = [{"sequence": step["sequence"], "observation": "synthetic_run_step",
                 "bridge_available_minor": step.get("bridge_available_minor"),
                 "core_available_minor": step.get("core_available_minor"),
                 "source_ref": "evaluations/overnight-core-recovery/evidence/raw/capped-offline_unknown-1.json"}
                for step in example["steps"]]
    return {"schema": "incident-recovery-report-v1", "source_revision":
            "d9cffbac96577789c566eb4ff020e40394a1c79f",
            "generated_from": ["evaluations/overnight-core-recovery/fixture.json",
                               "evaluations/overnight-core-recovery/after-fixture.json",
                               "evaluations/overnight-core-recovery/evidence/raw/",
                               "evaluations/overnight-core-recovery/evidence/after/raw/"],
            "scope": "Project-run overnight experiment; bridge, core and rail are synthetic",
            "summary": "Six original lost-confirmation runs ended with bridge USD 300 above the synthetic core; the corrected runs agree at the named terminal recovery observation.",
            "severity": {"value": "experimental_financial_mismatch", "rationale":
                         "A complete synthetic trace records a terminal USD 300 available-balance difference; this is not a measured bank incident."},
            "expected_financial_effect": "Terminal bridge and synthetic-core available balances agree after final outcome is visible.",
            "actual_financial_effect": {"before_agree": 30, "before_mismatch": 6,
                                        "after_agree": 36, "original_mismatch_minor": 30000,
                                        "currency": "USD"},
            "routing": {"before_expected": 36, "after_expected": 36},
            "alert_quality": {"before": scored["before"]["metrics"]["all"],
                              "after": scored["after"]["metrics"]["all"],
                              "status": "undetermined; complete historical native alert feeds unavailable"},
            "timeline": timeline, "cause": {"status": "project_explanation",
            "text": "Original reconciliation could confirm a debit outside the individually eligible checked set; the corrected cycle retains unresolved work until a final outcome and core balance are available.",
            "source_ref": "evaluations/overnight-core-recovery/RECOVERY-FIX.md"},
            "responsible_party": "unavailable; no institution assigned",
            "corrective_action": {"status": "project_implemented",
                                  "text": "Eligibility-scoped reconciliation in merged PR 168; retest against preserved 36 cases.",
                                  "source_ref": "evaluations/overnight-core-recovery/evidence/BEFORE-AFTER.md"},
            "repeat_test": {"before": totals["before"], "after": totals["after"]},
            "unresolved_questions": ["Can the institution supply a complete independent alert feed?",
                                      "When is a final outcome reflected in its core available balance?",
                                      "What funds may be authorized during a core outage?"],
            "limitations": ["36 repeated synthetic cases do not estimate real-bank incident frequency.",
                            "Financial agreement after recovery does not establish spending authorization during an outage.",
                            "A final outcome must be visible in the core balance for this comparison.",
                            "No provider-native alert quality is measured by the preserved traces."],
            "paired_runs": runs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_json", type=Path)
    args = parser.parse_args()
    write_json(args.output_json, build_report())
    print(f"wrote {args.output_json}")


if __name__ == "__main__":
    main()
