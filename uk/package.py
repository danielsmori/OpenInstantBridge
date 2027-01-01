"""Build a byte-reproducible offline source archive using an explicit allowlist."""
import hashlib
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
NAME = "uk-fps-1.4.1"
FILES = ["LICENSE", "NOTICE", ".github/ISSUE_TEMPLATE/independent-evaluation.yml",
         "evaluations/cross_channel_recovery/evaluate.py",
         "evaluations/cross_channel_recovery/recovery_rules.py"]
FILES += ["uk/" + name for name in """
README.md REVIEWER_GUIDE.md ARCHITECTURE.md STUDY.md CHANGELOG.md RELEASE.md
adapter.py compare.py fps.py reconcile.py simulate.py trials.py package.py
demo.py demo.html demo.template.html report.json trials.json truth.json
test_demo.py test_formats.py test_fps.py test_review.py test_trials.py test_package.py
""".split()]


def checksum(name, data):
    return f"{hashlib.sha256(data).hexdigest()}  {name}\n"


def build(target):
    target.mkdir(parents=True, exist_ok=True)
    archive = target / (NAME + ".zip")
    files = {name: (ROOT / name).read_bytes() for name in sorted(FILES)}
    files["SHA256SUMS"] = "".join(checksum(k, v) for k, v in files.items()).encode()
    with zipfile.ZipFile(archive, "w") as z:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo(NAME + "/" + name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, data)
    archive.with_suffix(".zip.sha256").write_bytes(checksum(archive.name, archive.read_bytes()).encode())
    return archive


if __name__ == "__main__":
    print(build(ROOT / "uk" / "target"))
