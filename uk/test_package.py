from pathlib import Path
import tempfile
import unittest
import zipfile

from package import NAME, ROOT, build, checksum


class Package(unittest.TestCase):
    def test_rebuild(self):
        target = ROOT / "uk" / "target"
        target.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=target) as tmp:
            archive = build(Path(tmp))
            first = archive.read_bytes()
            self.assertEqual(first, build(Path(tmp)).read_bytes())
            with zipfile.ZipFile(archive) as z:
                manifest = z.read(NAME + "/SHA256SUMS").decode()
                self.assertEqual(manifest, "".join(
                    checksum(path.split("/", 1)[1], z.read(path))
                    for path in z.namelist() if not path.endswith("/SHA256SUMS")))
                self.assertFalse(any("/target/" in path for path in z.namelist()))
