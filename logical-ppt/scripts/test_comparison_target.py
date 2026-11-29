"""Synthetic controls for declared and undeclared comparison targets."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from checks.comparison_target import audit, check_display, errors


ROOT=Path(__file__).resolve().parents[1]
R,A,B="总体估计","甲组估计","乙组估计"
BEFORE="总体估计为8毫米。"
CLAIM="为核对总体估计，分别考察两组量具。"
AB="甲组估计与乙组估计的区间相互重叠。"
AR="甲组估计与总体估计相差0.2毫米。"


def case(claim=CLAIM,ops=None,intent="reference",targets=None,extras=(),before=BEFORE):
    ops=ops if ops is not None else [(A,B,AB)]
    targets=targets if targets is not None else [R]
    p={"pages":[{"id":"p","title":before},{"id":"q","title":claim,
        "blocks":[{"anchor":s} for s in [*(v[2] for v in ops),*extras]]}]}
    p["comparison_links"]=[{"from":"p","to":"q","intent":intent,"targets":targets,"before":before,"claim":claim,
                            "comparisons":[dict(left=a,right=b,result=s) for a,b,s in ops]}]
    return p


class ComparisonTests(unittest.TestCase):
    def test_direct_reference_and_peer_only_mismatch(self):
        r=audit(case())[0]
        self.assertEqual((r["status"],r["targets"],r["actual_operands"]),("contradiction",[R],[[A,B]]))
        self.assertTrue(errors([r])[0].startswith("COMPARISON_TARGET:"))
        actual=audit(case(ops=[(A,B,AB),(A,R,AR)]))[0]
        self.assertEqual(actual["status"],"verified")
        self.assertEqual(actual["actual_operands"],[[A,B],[A,R]])

    def test_affirmed_agreement_vs_named_reference(self):
        p=case(claim="比较甲组估计与乙组估计是否一致。",intent="agreement",targets=[A,B])
        self.assertEqual(audit(p)[0]["status"],"verified")
        # A comparison can answer an agreement question by observing disagreement.
        p=case(claim="比较甲组估计与乙组估计是否一致。",ops=[(A,B,"甲组估计与乙组估计并不一致。")],
               intent="agreement",targets=[A,B])
        self.assertEqual(audit(p)[0]["status"],"verified")
        partial=case(claim="比较甲组估计与乙组估计是否一致。",ops=[(A,R,AR)],intent="agreement",targets=[A,B])
        self.assertEqual(audit(partial)[0]["status"],"contradiction")

    def test_background_target_and_question_do_not_count_as_operands(self):
        p=case(ops=[(A,B,"总体估计仅供背景，甲组估计与乙组估计相容。")])
        self.assertEqual(audit(p)[0]["status"],"contradiction")
        p=case(ops=[(A,B,"甲组估计与乙组估计是否相容？")])
        r=audit(p)[0]
        self.assertEqual((r["status"],r["actual_operands"]),("needs_review",[]))
        p=case(ops=[(A,B,"甲组估计与乙组估计的相容性尚不清楚。")])
        self.assertEqual(audit(p)[0]["status"],"needs_review")

    def test_an_undeclared_direct_result_prevents_hard_failure(self):
        r=audit(case(extras=[AR]))[0]
        self.assertEqual((r["status"],r["additional_evidence"]),("needs_review",AR))
        r=audit(case(extras=["总体估计与另一个校准值相差0.1毫米。"]))[0]
        self.assertEqual(r["status"],"needs_review")

    def test_misdeclared_or_uncertain_excerpts(self):
        p=case()
        p["comparison_links"][0]["comparisons"][0]["result"]="备注才有的对照"
        r=audit(p)[0]
        self.assertEqual((r["status"],r["from"],r["link_index"]),("invalid_link","p",0))
        p=case(ops=[(A,B,"屏幕列出甲组估计与乙组估计的原始记录。")])
        self.assertEqual(audit(p)[0]["status"],"needs_review")
        p=case()
        p["comparison_links"][0]["targets"]=["未提到的参照"]
        self.assertEqual(audit(p)[0]["status"],"invalid_link")

    def test_unlabeled_screen_only_warns_about_named_full_fit_claim(self):
        prior="完整测量曲线拟合给出长度和误差。"
        aim="为独立核对完整测量曲线拟合的长度，先回到早段，再读晚段。"
        observation="两个片段分别独立得到的长度在不确定度内相容。"
        p=case(claim=aim,ops=[(A,B,observation)],before=prior)
        del p["comparison_links"]
        r=audit(p)[0]
        self.assertEqual((r["origin"],r["status"]),("screen_lexical","needs_review"))
        self.assertEqual(errors([r]),[])
        self.assertEqual(r["actual_operands"],[])
        p["pages"][1]["title"]="完整拟合给出长度。为核对前后两个片段是否相容，再分别计算。"
        self.assertEqual(audit(p),[])
        p["pages"][1]["title"]="本页展示下一台设备。"
        self.assertEqual(audit(p),[])

    def test_different_named_standards_and_overlapping_names(self):
        calibrated=case(claim="为核对校准尺标称宽度，比较两种读数。",before="校准尺标称宽度为20毫米。",
                        targets=["校准尺标称宽度"],ops=[("尺甲读数","尺乙读数","尺甲读数与尺乙读数相差0.3毫米。")])
        self.assertEqual(audit(calibrated)[0]["status"],"contradiction")
        # '甲' inside '样件甲' cannot stand in for the distinct registered operand '甲'.
        p=case(claim="为核对甲，读出样件甲和乙的估计。",before="甲的参照值为3。",targets=["甲"],
               ops=[("样件甲","乙","样件甲与乙一致。")])
        self.assertEqual(audit(p)[0]["status"],"contradiction")

    def test_generic_full_record_expression_and_corrected_question(self):
        p=case(before="把整段纸带花纹换算成长度。",claim="为核对完整纸带花纹拟合的长度，分开看前后阶段。",
               ops=[(A,B,"早晚独立推断的长度在不确定度内相容。")])
        del p["comparison_links"]
        self.assertEqual(audit(p)[0]["status"],"needs_review")
        p["pages"][1]["title"]="完整纸带花纹拟合给出长度。为核对两种推断是否相容，分开看前后阶段。"
        self.assertEqual(audit(p),[])

    def test_numeric_reference_may_be_an_alias(self):
        p=case(ops=[(A,"8毫米","甲组估计与8毫米相差0.2毫米。")])
        self.assertEqual(audit(p)[0]["status"],"needs_review")

    def test_normal_entry_points_and_screen_witnesses(self):
        p=case()
        self.assertTrue(any(s.startswith("COMPARISON_VISIBLE:") for s in check_display(p,[BEFORE,CLAIM])))
        seed=json.loads((ROOT/"examples/transition-minimal.json").read_text(encoding="utf8"))
        for s,lines in zip(seed["pages"],[[BEFORE],[CLAIM,AB]]):
            s["blocks"].extend({"anchor":v,"uses":[],"defines":[]} for v in lines)
        link=deepcopy(p["comparison_links"][0])
        link.update({"from":seed["pages"][0]["id"],"to":seed["pages"][1]["id"]})
        seed["comparison_links"]=[link]
        with TemporaryDirectory() as d:
            tmp=Path(d); plan=tmp/"talk.json"; report=tmp/"receipt.json"
            plan.write_text(json.dumps(seed),encoding="utf8")
            for script,args in [("check_plan.py",[]),("verify_run.py",["--receipt",str(report)])]:
                proc=subprocess.run([sys.executable,"-B",str(ROOT/"scripts"/script),str(plan),*args],capture_output=True)
                self.assertEqual(proc.returncode,1)
                self.assertIn(b"COMPARISON_TARGET:",proc.stdout)
            r=json.loads(report.read_text(encoding="utf8"))
            self.assertFalse(r["passed"])
            cli=subprocess.run([sys.executable,"-B",str(ROOT/"scripts/checks/comparison_target.py"),
                                str(plan),"--report",str(report)],capture_output=True)
            self.assertEqual(cli.returncode,1)
            self.assertEqual(json.loads(report.read_text(encoding="utf8"))["checks"][0]["actual_operands"],[[A,B]])


if __name__=="__main__":
    unittest.main(verbosity=2)
