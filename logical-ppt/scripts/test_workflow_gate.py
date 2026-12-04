import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from publish_verified import publish
from transition_screen import digest
from workflow_gate import prior_storyboard


class WorkflowTest(unittest.TestCase):
    def test_missing_failed_stale_and_out_of_order(self):
        with TemporaryDirectory() as directory:
            base=Path(directory)
            note=base/"pre.json"
            plan,paper,scope,profile,deck=[base/name for name in ["plan","paper","scope","profile","deck"]]
            for p in [plan,paper,scope,profile,deck]:
                p.write_text("initial")
            paths=[plan,paper,scope,profile]
            def verify():
                return prior_storyboard(note,{str(p):digest(p) for p in paths},*paths,(deck,))
            self.assertIn("ORDER_PREFLIGHT",verify()[0])
            roles=["框架逐项核对","论证底稿","转场底稿屏显","内容规则与屏显复核"]
            rec={"mode":"storyboard","passed":False,"verified_at":"2020-02-01T00:00:00+00:00",
                 "stages":[dict(name=x,status="passed") for x in roles],
                 "storyboard_inputs":dict(zip(("plan","paper","scope","profile"),map(digest,paths)))}
            note.write_text(json.dumps(rec))
            self.assertIn("ORDER_PREFLIGHT",verify()[0])
            rec["passed"]=True
            note.write_text(json.dumps(rec))
            self.assertEqual(verify(),[])
            plan.write_text("changed")
            self.assertIn("ORDER_STALE",verify()[0])
            plan.write_text("initial")
            os.utime(deck,(1,1))
            self.assertIn("ORDER_RENDER",verify()[0])

    def test_only_verified_pair_is_published(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            receipt,ppt,doc,out=[root/n for n in ("receipt","x.pptx","x.docx","out")]
            ppt.write_bytes(b"projected");doc.write_bytes(b"notes")
            names=["底稿先行","框架逐项核对","转场成品屏显","双稿同步","口播结构","实际投影","内容规则与屏显复核"]
            rec=dict(mode="release",passed=True,delivery_status="needs_review",preflight_sha256="snapshot",
                     stages=[dict(name=n,status="passed") for n in names],artifacts=dict(pptx=digest(ppt),docx=digest(doc)))
            receipt.write_text(json.dumps(rec))
            with self.assertRaisesRegex(ValueError,"PUBLISH_BLOCKED"):publish(receipt,ppt,doc,out)
            rec["delivery_status"]="passed"
            receipt.write_text(json.dumps(rec))
            doc.write_bytes(b"not reviewed")
            with self.assertRaisesRegex(ValueError,"PUBLISH_STALE"):publish(receipt,ppt,doc,out)
            self.assertFalse(out.exists())
            doc.write_bytes(b"notes")
            publish(receipt,ppt,doc,out)
            self.assertEqual((out/ppt.name).read_bytes(),ppt.read_bytes())


if __name__=="__main__":
    unittest.main()
