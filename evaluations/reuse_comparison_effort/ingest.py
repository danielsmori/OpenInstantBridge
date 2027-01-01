"""Shared, measured ingress for two unrelated synthetic export interfaces."""
import argparse
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def integer(value, name):
    require(type(value) is int and value >= 0, name)
    return value


def identity(value):
    require(type(value) is dict and
            ((set(value) == {"kind", "value"} and value["kind"] == "payment") or
             (set(value) == {"type", "value"} and value["type"] == "payment")) and
            type(value["value"]) is str, "typed payment ID")
    return value["value"]


def alpha(raw):
    require(set(raw) == {"schema", "records"} and raw["schema"] == "alpha-v1", "alpha schema")
    result = []
    for row in raw["records"]:
        require(set(row) == {"envelope", "money", "observations"}, "alpha fields")
        require(set(row["envelope"]) == {"id", "observed_at"} and
                row["envelope"]["observed_at"] == "2026-12-01T00:00:00Z", "alpha envelope")
        case = identity(row["envelope"]["id"])
        money, obs = row["money"], row["observations"]
        require(set(money) == {"currency", "bridge_dollars", "core_dollars"} and
                money["currency"] == "USD", "alpha money")
        def cents(value):
            if value is None:
                return None
            require(type(value) is str, "money type")
            try:
                amount = Decimal(value) * 100
            except InvalidOperation as exc:
                raise ValueError("money syntax") from exc
            require(amount == amount.to_integral_value() and amount >= 0, "money precision")
            return int(amount)
        result.append((case, cents(money["bridge_dollars"]), cents(money["core_dollars"]), obs))
    return result


def beta_v1(raw):
    require(set(raw) == {"schema", "accounts", "rail", "postings"} and
            raw["schema"] == "beta-v1", "beta schema")
    def index(rows):
        found = {}
        for row in rows:
            case = identity(row["id"])
            require(case not in found, "conflicting duplicate event ID")
            found[case] = row
        return found
    accounts, rail, postings = (index(raw[name]) for name in ("accounts", "rail", "postings"))
    require(set(accounts) == set(rail) == set(postings), "split feed coverage")
    result = []
    for case in sorted(accounts):
        account, r, p = accounts[case], rail[case], postings[case]
        require(set(account) == {"id", "currency", "bridge_minor", "core_minor"} and
                account["currency"] == "USD", "account fields")
        require(set(r) == {"id", "submission_count", "settlement_count", "original_ids",
                           "response_lost", "offsetting_credit_minor"} and
                set(p) == {"id", "count", "feed_complete"}, "feed fields")
        result.append((case, account["bridge_minor"], account["core_minor"],
                       {"posting": p["count"], "submission": r["submission_count"],
                        "settlement": r["settlement_count"], "references": r["original_ids"],
                        "posting_feed_complete": p["feed_complete"],
                        "response_lost": r["response_lost"],
                        "offsetting_credit_minor": r["offsetting_credit_minor"]}))
    return result


def beta_v2(raw):
    require(set(raw) == {"schema", "records"} and raw["schema"] == "beta-v2", "beta v2 schema")
    result = []
    for row in raw["records"]:
        require(set(row) == {"transaction"}, "beta v2 envelope")
        tx = row["transaction"]
        require(set(tx) == {"id", "currency", "time_ms", "balances", "rail", "posting"} and
                tx["currency"] == "USD" and type(tx["time_ms"]) is int and
                tx["time_ms"] == 1796083200000, "beta v2 transaction")
        require(set(tx["balances"]) == {"bridge_micro", "core_micro"} and
                set(tx["rail"]) == {"submissions", "settlements", "original",
                                    "response_lost", "offsetting_credit_micro"} and
                set(tx["posting"]) == {"count", "complete"}, "beta v2 fields")
        def minor(micro):
            if micro is None:
                return None
            integer(micro, "micro unit")
            require(micro % 10000 == 0, "micro unit precision")
            return micro // 10000
        originals = tx["rail"]["original"]
        require(type(originals) is list and all(type(ref) is dict and
                set(ref) == {"kind", "value"} and ref["kind"] == "provider" and
                type(ref["value"]) is str for ref in originals), "original ID")
        result.append((identity(tx["id"]), minor(tx["balances"]["bridge_micro"]),
                       minor(tx["balances"]["core_micro"]),
                       {"posting": tx["posting"]["count"],
                        "posting_feed_complete": tx["posting"]["complete"],
                        "submission": tx["rail"]["submissions"],
                        "settlement": tx["rail"]["settlements"],
                        "references": [ref["value"] for ref in originals],
                        "response_lost": tx["rail"]["response_lost"],
                        "offsetting_credit_minor": minor(tx["rail"]["offsetting_credit_micro"])}))
    return result


def normalize(raw):
    schema = raw.get("schema")
    rows = (alpha(raw) if schema == "alpha-v1" else
            beta_v1(raw) if schema == "beta-v1" else beta_v2(raw))
    result = []
    seen = set()
    for case, bridge, core, obs in rows:
        require(case not in seen, "conflicting duplicate event ID")
        seen.add(case)
        require(type(case) is str and case.replace("_", "").isalnum(), "case ID")
        integer(bridge, "bridge balance")
        if core is not None:
            integer(core, "core balance")
        require(set(obs) == {"posting", "submission", "settlement", "references",
                             "posting_feed_complete", "response_lost", "offsetting_credit_minor"},
                "observation fields")
        for key in ("posting", "submission", "settlement"):
            if obs[key] is not None:
                integer(obs[key], key)
        require(type(obs["posting_feed_complete"]) is bool and
                type(obs["response_lost"]) is bool and
                type(obs["references"]) is list and
                all(type(x) is str and x.strip() for x in obs["references"]), "reference/feed type")
        require(obs["submission"] is not None, "submission count required")
        require(not obs["posting_feed_complete"] or obs["posting"] is not None,
                "complete posting feed requires count")
        require(obs["posting_feed_complete"] or obs["posting"] is None,
                "incomplete posting feed cannot assert count")
        integer(obs["offsetting_credit_minor"], "offsetting credit")
        result.append({"case": case, "bridge": bridge, "core": core, **obs})
    return sorted(result, key=lambda row: row["case"])


def artifacts(rows, source_ref):
    records, units, feeds = [], [], []
    for row in rows:
        case = row["case"]
        def event(kind, source, operation, tick, **values):
            records.append({"case_id": case, "scenario": "synthetic_reuse_effort", "repetition": 1,
                            "correlation_key": case, "currency": "USD", "event_id": f"{case}.{kind}.{source}",
                            "event_type": kind, "source": source, "phase": "terminal", "operation": operation,
                            "complete": True, "time_basis": "simulated_tick", "time_value": tick,
                            "source_ref": source_ref, **values})
        event("balance", "bridge", "account", 1, amount_minor=row["bridge"])
        if row["core"] is not None:
            event("balance", "core", "account", 2, amount_minor=row["core"])
        if row["posting"] is not None:
            event("posting", "core", "payment", 3, count=row["posting"])
        event("submission", "rail", "payment", 4, count=row["submission"])
        event("outcome", "bridge", "account", 5, state="COMPLETED")
        labels = {"final_balance": "undetermined" if row["core"] is None else
                  "issue" if row["core"] != row["bridge"] else "clean",
                  "missing_posting": "undetermined" if row["posting"] is None else
                  "issue" if row["posting"] == 0 else "clean",
                  "extra_submission": "issue" if row["submission"] > 1 else "clean"}
        for check, label in labels.items():
            unit = {"case_id": case, "check": check, "expected": label,
                    "operation": "account" if check == "final_balance" else "payment",
                    "reason": "predeclared_synthetic", "source_ref": source_ref,
                    "trigger_phase": "terminal", "window_end_phase": "terminal"}
            if check == "missing_posting":
                unit["reference_count"] = 1
            units.append(unit)
        feeds.append({"case_id": case, "status": "complete", "alerts": []})
    export = {"schema": "generic-export-v1", "dataset_id": "reuse-effort-synthetic-v1",
              "source_revision": "synthetic-v1", "records": records}
    mapping = {"schema": "generic-mapping-v1", "fields": {key: key for key in
               ("case_id", "scenario", "repetition", "correlation_key", "currency", "event_id",
                "event_type", "source", "phase", "operation", "complete", "time_basis",
                "time_value", "source_ref", "amount_minor", "count", "state")}}
    return export, mapping, {"schema": "provider-evaluation-v1", "dataset_id": export["dataset_id"],
                             "units": units}, {"schema": "provider-evaluation-v1",
                                                  "dataset_id": export["dataset_id"], "feeds": feeds}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = normalize(json.loads(args.source.read_text()))
    args.output.mkdir(parents=True, exist_ok=True)
    source_ref = "evaluations/reuse_comparison_effort/fixtures/" + args.source.name
    for name, value in zip(("export", "mapping", "expectations", "alerts"), artifacts(rows, source_ref)):
        (args.output / f"{name}.json").write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    (args.output / "supplement.json").write_text(json.dumps(rows, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
