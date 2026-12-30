"""Optional real-browser smoke test using an installed Chromium binary."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from demo import render


class Demo(unittest.TestCase):
    def test_static_copy(self):
        self.assertEqual(Path(__file__).with_name("demo.html").read_text(), render())

    @unittest.skipUnless(os.environ.get("UK_CHROME"), "set UK_CHROME for browser test")
    def test_browser(self):
        script = """<script>
        const assert = x => {if (!x) throw Error("unexpected view")};
        assert(picker.value==="UK16" && document.querySelectorAll(".bad").length===2);
        assert(el("net").textContent==="£0.00");
        el("back").click();assert(el("clock").textContent==="11s / 20s");
        el("next").click();assert(el("verdict").textContent==="allocation mismatch");
        for(const id of Object.keys(data)){
          picker.value=id;picker.dispatchEvent(new Event("change"));
          assert(el("heading").textContent===data[id][0]);
          if(id==="UK18")assert(el("notes").textContent.includes("Inferred"));
          if(id==="UK22")assert(el("verdict").textContent.includes("unlinked"));
          tick.value=0;tick.dispatchEvent(new Event("input"));assert(el("back").disabled);
        }
        document.title="PASS";
        </script>"""
        root = Path(__file__).parent / "target"
        root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            file = Path(tmp).resolve() / "check.html"
            file.write_text(render().replace("</html>", script+"</html>"))
            result = subprocess.run([os.environ["UK_CHROME"], "--headless", "--disable-background-networking",
                                     "--user-data-dir="+str(file.parent/"profile"), "--dump-dom", file.as_uri()],
                                    capture_output=True, text=True, timeout=30, check=True)
            self.assertIn("<title>PASS</title>", result.stdout[:1000])
