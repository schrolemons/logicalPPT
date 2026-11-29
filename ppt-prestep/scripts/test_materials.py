import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from export_materials import ROOT,export
from verify_run import check_handoff
from transition_screen import digest, read, save

class DistributionTests(unittest.TestCase):
    def test_bundle_runs_when_moved_and_checks_real_screen(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            talk=read(ROOT/"examples/transition-minimal.json")
            for page in talk["pages"]:
                page["script"]=page["claim"]
            original=root/"plan.json"
            save(original,talk)
            export(original,root/"bundle")
            root2=root/"moved"
            shutil.move(root/"bundle",root2)
            self.assertEqual(check_handoff(root2, original), [])
            speech = root2 / "逐页口播.md"
            speech.rename(root2 / "错名.md")
            self.assertIn("逐页口播", check_handoff(root2, original)[0])
            (root2 / "错名.md").rename(speech)
            manifest=read(root2/"manifest.json")
            for name,expected in manifest["files"].items():
                self.assertEqual(digest(root2/name),expected)
            self.assertEqual((root2/"逐页口播.md").read_text(encoding="utf8").count("\n## "),len(talk["pages"]))
            prompts=(root2/"逐页制作提示.md").read_text(encoding="utf8")
            self.assertTrue(all(b["anchor"] in prompts for p in talk["pages"] for b in p["blocks"]))
            cmd=[sys.executable,"-B","-X","utf8","pptlogic.pyz","check","talk.pptlogic",
                 "--screen","screen.json","--receipt","复验.json"]
            subprocess.run(cmd,cwd=root2,check=True,capture_output=True)
            screen=read(root2/"screen.json")
            screen["pages"][1]["blocks"]=[{"anchor":"去掉了原来的读数"}]
            save(root2/"screen.json",screen)
            bad=subprocess.run(cmd,cwd=root2,capture_output=True)
            self.assertNotEqual(bad.returncode,0)

if __name__=="__main__":
    unittest.main()
