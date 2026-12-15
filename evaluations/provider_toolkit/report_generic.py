"""Create a portable incident/recovery report from validated normalized inputs."""
import argparse
from pathlib import Path

from model import read_json, write_json
from scorer import score


def build(observations, expectations, alerts):
    result = score(observations, expectations, alerts)
    indexed = {c["case_id"]: c for c in observations["cases"]}
    units = {case_id: [r for r in result["assessment_units"] if r["case_id"] == case_id]
             for case_id in indexed}
    cases = []
    for summary in result["cases"]:
        case_id = summary["case_id"]
        events = sorted(indexed[case_id]["events"], key=lambda event:
                        ("submission pending recovery terminal".split().index(event["phase"]),
                         str(event["time"]["value"]), event["event_id"]))
        timeline = [{key: event[key] for key in ("event_id", "event_type", "source", "phase",
                                                 "operation", "complete", "time", "source_ref")}
                    | {key: event[key] for key in ("amount_minor", "count", "state") if key in event}
                    for event in events]
        cases.append({"case_id": case_id, "scenario": summary["scenario"],
                      "repetition": summary["repetition"], "currency": indexed[case_id]["currency"],
                      "transaction_outcome": summary["transaction_outcome"],
                      "financial_effect": summary["financial_effect"],
                      "recovery": summary["recovery"], "evidence_complete": summary["evidence_complete"],
                      "assessment_units": units[case_id], "timeline": timeline})
    issue_count = sum(row["observed"] == "issue" for row in result["assessment_units"])
    return {"schema": "provider-incident-report-v1", "dataset_id": result["dataset_id"],
            "source_revision": result["source_revision"],
            "scope": "Offline analysis of supplied sanitized records; alert origins retained",
            "summary": f"{len(cases)} case(s), {issue_count} independently observed assessment issue(s).",
            "severity": {"value": "review_required" if issue_count else "no_observed_issue",
                         "rationale": "Project triage label based on observed assessment units; institution severity unavailable."},
            "expected_financial_effect": "Predeclared per-unit expectations in supplied fixture",
            "actual_financial_effect": "See per-case signed bridge-minus-core differences and evidence completeness",
            "alert_quality": result["metrics"], "duplicate_alerts": result["duplicates"],
            "late_alerts": result["late"], "unmatched_alerts": result["unmatched"],
            "cause": {"status": "unavailable", "text": "Cause was not established by input observations."},
            "responsible_party": "unavailable; assign with the institution",
            "corrective_action": {"status": "suggested", "text":
                                  "Investigate observed differences and repeat the same case with independent terminal records."},
            "repeat_test": "unavailable unless a paired case is supplied",
            "unresolved_questions": ["Which required records or alert feeds are missing?",
                                      "Who owns investigation and correction?",
                                      "What independent record proves closure?"],
            "limitations": ["Supplied records must be sanitized and pseudonymous.",
                            "An incomplete alert feed cannot establish a missed alert.",
                            "A final outcome must be visible in the core balance for terminal agreement."],
            "cases": cases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations")
    parser.add_argument("expectations")
    parser.add_argument("alerts")
    parser.add_argument("output_json", type=Path)
    parser.add_argument("--pdf", type=Path)
    args = parser.parse_args()
    report = build(*(read_json(path) for path in
                     (args.observations, args.expectations, args.alerts)))
    write_json(args.output_json, report)
    if args.pdf:
        from report_pdf import render_generic
        render_generic(report, args.pdf)


if __name__ == "__main__":
    main()
