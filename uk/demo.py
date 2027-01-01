"""Render read-only evaluator snapshots into a self-contained HTML file."""
import json
from pathlib import Path

from adapter import normalize
from fps import timeline
from simulate import simulate

CASES = {16: "Balanced but misallocated", 17: "Correct split", 18: "Inferred reference",
         21: "Ambiguous allocation", 22: "Two faults", 23: "Partial receiver proof"}


def render():
    scenarios = {}
    for n, name in CASES.items():
        frames = []
        for frame in timeline(normalize(simulate(n))):
            r = frame["detail"]["i1"]
            frames.append([frame["second"], r["customer_delta"], r["ledger_credit"],
                           r["cash_credit"], r["findings"], r["legs"], r["inferred_entries"],
                           frame["account"]["unmatched_pence"], r["unassigned_entries"]])
        scenarios[f"UK{n}"] = [name, frames]
    template = Path(__file__).with_name("demo.template.html").read_text()
    return template.replace("/*DATA*/{}", json.dumps(scenarios, separators=(",", ":")))


if __name__ == "__main__":
    print(render(), end="")
