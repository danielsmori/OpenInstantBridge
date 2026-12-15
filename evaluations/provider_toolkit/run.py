"""Run the offline evaluation over three versioned JSON inputs."""
import argparse
import sys
from pathlib import Path

from model import InputError, read_json, write_json
from scorer import score


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    parser.add_argument("expectations", type=Path)
    parser.add_argument("alerts", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        result = score(read_json(args.observations), read_json(args.expectations),
                       read_json(args.alerts))
    except (InputError, OSError) as exc:
        print(f"evaluation failed: {exc}", file=sys.stderr)
        return 1
    write_json(args.output, result)
    metrics = result["metrics"]["all"]
    print(f"{result['dataset_id']}: TP={metrics['TP']} FN={metrics['FN']} "
          f"FP={metrics['FP']} TN={metrics['TN']} excluded={metrics['excluded']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
