"""Check local review-document links and two existing evidence checksum examples."""

import hashlib
import re
from pathlib import Path
from urllib.parse import unquote


ROOT = Path(__file__).resolve().parents[1]
DOCS = (
    "README.md",
    "GOVERNANCE.md",
    "CONTRIBUTING.md",
    ".github/pull_request_template.md",
    "docs/reliability/RELEASE-CHECKLIST.md",
)
MANIFESTS = (
    "docs/reliability/evidence/s02-comparison-2026-11-10/SHA256SUMS",
    "evaluations/provider_toolkit/dist/provider-evaluation-kit-v1.1.1.zip.sha256",
)


def main() -> None:
    errors = []
    checked_links = 0
    for name in DOCS:
        source = ROOT / name
        for target in re.findall(r"(?<!!)\[[^\]]+\]\(([^)]+)\)", source.read_text()):
            target = unquote(target.split("#", 1)[0])
            if not target or "://" in target or target.startswith("mailto:"):
                continue
            checked_links += 1
            if not (source.parent / target).exists():
                errors.append(f"{name}: missing link {target}")
    checked_hashes = 0
    for name in MANIFESTS:
        for line in (ROOT / name).read_text().splitlines():
            digest, path = line.split(maxsplit=1)
            candidate = ROOT / path.lstrip("*")
            checked_hashes += 1
            if not candidate.is_file() or hashlib.sha256(candidate.read_bytes()).hexdigest() != digest:
                errors.append(f"{name}: missing or mismatched {path}")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"Checked {checked_links} local links and {checked_hashes} evidence hashes")


if __name__ == "__main__":
    main()
