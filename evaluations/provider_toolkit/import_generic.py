"""Map a strictly allowlisted flat synthetic export into provider-evaluation-v1."""
import argparse
import re
import sys

from model import (SCHEMA, InputError, fail, fields, identifier, read_json,
                   validate_observations, write_json)

CASE = ("case_id", "scenario", "repetition", "correlation_key", "currency")
EVENT = ("event_id", "event_type", "source", "phase", "operation", "complete",
         "time_basis", "time_value", "source_ref")
OPTIONAL = ("amount_minor", "count", "state")
NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}\Z")


def convert(export, mapping):
    fields(export, ("schema", "dataset_id", "source_revision", "records"),
           ("schema", "dataset_id", "source_revision", "records"), "export")
    fields(mapping, ("schema", "fields"), ("schema", "fields"), "mapping")
    if export["schema"] != "generic-export-v1" or mapping["schema"] != "generic-mapping-v1":
        fail("import", "unsupported export or mapping version")
    keys = CASE + EVENT
    if not isinstance(mapping["fields"], dict) or not all(k in mapping["fields"] for k in keys):
        fail("mapping.fields", "required case and event fields must be mapped")
    if set(mapping["fields"]) - set(keys + OPTIONAL):
        fail("mapping.fields", "unknown destination field")
    columns = list(mapping["fields"].values())
    if not all(isinstance(c, str) and NAME.fullmatch(c) for c in columns) or len(set(columns)) != len(columns):
        fail("mapping.fields", "column names must be distinct safe identifiers")
    if not isinstance(export["records"], list) or len(export["records"]) > 10000:
        fail("export.records", "expected at most 10000 rows")
    cases = {}
    for n, row in enumerate(export["records"]):
        at = f"export.records[{n}]"
        fields(row, columns, (), at)  # A credential or customer field is never copied or logged.
        def get(name):
            return row.get(mapping["fields"].get(name))
        case_id = get("case_id")
        identifier(case_id, at + ".case_id")
        required = {key: get(key) for key in CASE}
        if any(value is None for value in required.values()):
            fail(at, "missing case field")
        if case_id not in cases:
            cases[case_id] = {**required, "events": []}
        elif any(cases[case_id][key] != value for key, value in required.items()):
            fail(at, "conflicting case fields")
        event = {key: get(key) for key in EVENT if key not in ("time_basis", "time_value")}
        event["currency"] = get("currency")
        event["time"] = {"basis": get("time_basis"), "value": get("time_value")}
        for key in OPTIONAL:
            if get(key) is not None:
                event[key] = get(key)
        if any(value is None for key, value in event.items() if key != "time"):
            fail(at, "missing event field")
        cases[case_id]["events"].append(event)
    result = {"schema": SCHEMA, "dataset_id": export["dataset_id"],
              "source_revision": export["source_revision"],
              "cases": list(cases.values())}
    validate_observations(result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export")
    parser.add_argument("mapping")
    parser.add_argument("output")
    args = parser.parse_args()
    try:
        write_json(args.output, convert(read_json(args.export), read_json(args.mapping)))
    except (InputError, OSError) as exc:
        print(f"import failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
