"""Create project-trace and differently shaped mock-provider samples of the same case."""
from pathlib import Path
from historical import convert_dataset
from import_generic import CASE, EVENT, OPTIONAL
from model import write_json

PREFIX = "sample_"


def make(folder):
    folder = Path(folder)
    observations, expectations, alerts, _ = convert_dataset("before")
    case = next(c for c in observations["cases"] if "capped-offline_unknown-1" in c["case_id"])
    observations["cases"] = [case]
    expectations["units"] = [u for u in expectations["units"] if u["case_id"] == case["case_id"]]
    alerts["feeds"] = [f for f in alerts["feeds"] if f["case_id"] == case["case_id"]]
    observations["dataset_id"] = expectations["dataset_id"] = alerts["dataset_id"] = "portable-sample"
    mapping = {key: PREFIX + key for key in CASE + EVENT + OPTIONAL}
    rows = []
    for event in case["events"]:
        values = {key: case[key] for key in CASE}
        values.update({key: event.get(key) for key in EVENT if key not in ("time_basis", "time_value")})
        values["time_basis"] = event["time"]["basis"]
        values["time_value"] = event["time"]["value"]
        values.update({key: event.get(key) for key in OPTIONAL})
        rows.append({mapping[key]: value for key, value in values.items() if value is not None})
    export = {"schema": "generic-export-v1", "dataset_id": "portable-sample",
              "source_revision": observations["source_revision"], "records": rows}
    for filename, value in (("project-observations", observations),
                            ("sample-expectations", expectations), ("sample-alerts", alerts),
                            ("mock-provider-export", export),
                            ("mock-provider-mapping", {"schema": "generic-mapping-v1", "fields": mapping})):
        write_json(folder / f"{filename}.json", value)
    partial = {**export, "records": [row for row in rows if row[mapping["source"]] != "core"
                                       or row[mapping["event_type"]] != "balance"]}
    write_json(folder / "partial-provider-export.json", partial)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir")
    make(parser.parse_args().output_dir)
