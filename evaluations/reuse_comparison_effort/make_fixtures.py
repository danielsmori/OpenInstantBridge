"""Create predeclared synthetic source exports; not used by either scoring arm."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent / "fixtures"
CASES = {
    "clean": (100000, 100000, 1, 1, 1, ["o-clean"], True),
    "lost_confirmation": (100000, 100000, 1, 2, 1, ["o-lost"], True),
    "missing_posting": (100000, 100000, 0, 1, 1, ["o-post"], True),
    "balanced_double_settlement": (100000, 100000, 1, 1, 2, ["o-double"], True),
    "incomplete": (100000, None, None, 1, None, [], False),
    "ambiguous_reference": (100000, 100000, 1, 1, 1, ["o-a", "o-b"], True),
}


def write(name, value):
    (HERE / name).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def make():
    HERE.mkdir(parents=True, exist_ok=True)
    expected = {}
    alpha, accounts, rail, postings, migrated = [], [], [], [], []
    for case, (bridge, core, posting, submission, settlement, refs, feed_complete) in CASES.items():
        expected[case] = {"final_balance": "undetermined" if core is None else "agree" if bridge == core else "mismatch",
                          "missing_posting": "undetermined" if posting is None else "issue" if posting == 0 else "clean",
                          "extra_submission": "issue" if submission > 1 else "clean",
                          "duplicate_settlement": "undetermined" if settlement is None else "issue" if settlement > 1 else "clean",
                          "reference": "unavailable" if not refs else "ambiguous" if len(refs) > 1 else "linked",
                          "response": "lost" if case == "lost_confirmation" else "observed",
                          "offsetting_credit_minor": 30000 if case == "balanced_double_settlement" else 0}
        base = {"case": case, "bridge": bridge, "core": core, "posting": posting,
                "submission": submission, "settlement": settlement, "references": refs,
                "posting_feed_complete": feed_complete,
                "response_lost": case == "lost_confirmation",
                "offsetting_credit_minor": 30000 if case == "balanced_double_settlement" else 0}
        alpha.append({"envelope": {"id": {"type": "payment", "value": case},
                                   "observed_at": "2026-12-01T00:00:00Z"},
                      "money": {"currency": "USD", "bridge_dollars": f"{bridge / 100:.2f}",
                                "core_dollars": None if core is None else f"{core / 100:.2f}"},
                      "observations": {k: base[k] for k in ("posting", "submission", "settlement", "references", "posting_feed_complete", "response_lost", "offsetting_credit_minor")}})
        ident = {"kind": "payment", "value": case}
        accounts.append({"id": ident, "currency": "USD", "bridge_minor": bridge, "core_minor": core})
        rail.append({"id": ident, "submission_count": submission, "settlement_count": settlement,
                     "original_ids": refs, "response_lost": base["response_lost"],
                     "offsetting_credit_minor": base["offsetting_credit_minor"]})
        postings.append({"id": ident, "count": posting, "feed_complete": feed_complete})
        migrated.append({"transaction": {"id": ident, "currency": "USD", "time_ms": 1796083200000,
                                           "balances": {"bridge_micro": bridge * 10000,
                                                        "core_micro": None if core is None else core * 10000},
                                           "rail": {"submissions": submission, "settlements": settlement,
                                                    "response_lost": base["response_lost"],
                                                    "offsetting_credit_micro": base["offsetting_credit_minor"] * 10000,
                                                    "original": [{"kind": "provider", "value": ref} for ref in refs]},
                                           "posting": {"count": posting, "complete": feed_complete}}})
    write("expected.json", expected)
    write("alpha.json", {"schema": "alpha-v1", "records": alpha})
    write("beta-v1.json", {"schema": "beta-v1", "accounts": accounts, "rail": rail, "postings": postings})
    write("beta-v2.json", {"schema": "beta-v2", "records": migrated})
    bad = json.loads((HERE / "alpha.json").read_text())
    bad["records"][0]["customer_name"] = "PROHIBITED"
    write("negative-personal-field.json", bad)
    bad = json.loads((HERE / "beta-v2.json").read_text())
    bad["records"][0]["transaction"]["balances"]["bridge_micro"] = 1000000001
    write("negative-money-unit.json", bad)
    bad = json.loads((HERE / "beta-v1.json").read_text())
    bad["rail"].append({**bad["rail"][0], "submission_count": 2})
    write("negative-duplicate-id.json", bad)
    names = sorted(p.name for p in HERE.glob("*.json"))
    (HERE / "SHA256SUMS").write_text("".join(
        f"{hashlib.sha256((HERE / name).read_bytes()).hexdigest()}  {name}\n" for name in names))


if __name__ == "__main__":
    make()
