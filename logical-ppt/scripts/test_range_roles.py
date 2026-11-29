"""Cross-domain closed-interval controls and the two ordinary skill entry points."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from checks.range_roles import audit, check_display, errors, intervals, signals


ROOT=Path(__file__).resolve().parents[1]


def plan(before, after):
    return {"pages":[{"id":pid,"title":"示意","blocks":[{"anchor":s} for s in lines]}
                     for pid,lines in (("p",before),("q",after))]}


class RangeRoles(unittest.TestCase):
    def test_purpose_with_no_operand_is_not_a_reported_result(self):
        old="响应延迟估计区间为3至8毫秒。"
        self.assertEqual(intervals("设备D4-12和E5-15"),[])
        for goal in ("要缩小范围，先测量缓存未命中的请求。","We aim to narrow the interval."):
            self.assertEqual(signals(goal),[])
        self.assertEqual(signals("随机算法放宽了确定性要求。"),[])
        mixed="为缩小测量误差，响应延迟扫描范围扩大至4至7毫秒。"
        self.assertEqual([r["status"] for r in audit(plan([old],[mixed]))],["contradiction"])
        explicit="计划把响应延迟扫描范围缩小至2至9毫秒。"
        self.assertTrue(signals(explicit))
        self.assertEqual(audit(plan([old],[explicit]))[0]["status"],"contradiction")

    def test_ordinary_narrow_and_within(self):
        prior="织物厚度估计区间为1.2至4.6毫米。"
        for text in ("在上述织物厚度范围内，织物厚度扫描区间为1.2–4.5毫米。",
                     "织物厚度扫描范围缩小至2.5–3.1毫米。"):
            rows=audit(plan([prior],[text]))
            self.assertEqual([r["status"] for r in rows],["verified"])
        same=audit(plan([prior],["织物厚度扫描范围缩小至1.2–4.6毫米。"]))
        self.assertEqual(same[0]["status"],"contradiction")

    def test_expanded_search_explained_or_false(self):
        old="路宽估计区间为2–5米。"
        new="为覆盖测绘误差，把路宽扫描范围扩大至1–6米。"
        row=audit(plan([old],[new]))[0]
        self.assertEqual((row["status"],row["before"]["role"],row["after"]["role"]),("verified","estimate","scan"))
        shifted=audit(plan([old],[new.replace("1–6","3–7")]))[0]
        self.assertEqual(shifted["status"],"contradiction")  # outside on one side but not a superset
        outside="路宽扫描区间为3–7米，超出原范围。"
        self.assertEqual(audit(plan([old],[outside]))[0]["status"],"verified")

    def test_negative_decimal_and_named_cue(self):
        p=plan(["斜率估计区间为−2.5到−0.3度。"],["在已知斜率范围内扫描−3.2至−0.5度。"])
        r=audit(p)[0]
        self.assertEqual((r["status"],r["object"],r["after"]["lo"]),("contradiction","斜率","-3.2"))
        self.assertIn("RANGE_CONTRADICTION:",errors([r])[0])

    def test_different_units_objects_and_context(self):
        for left,right in [
            ("路宽估计区间为1至3米。","在上述范围内，路宽扫描区间为30至500厘米。"),
            ("门宽估计区间为1至3米。","在上述范围内，路宽扫描区间为0.5至8米。"),
            ("门宽估计区间为1至3米。","在已知窗宽范围内，门宽扫描区间为0.5至8米。"),
            ("路宽估计区间为1至3m。","在已知路宽范围内，路宽扫描区间为0.5至8mV。")]:
            rows=audit(plan([left],[right]))
            self.assertEqual(rows[0]["status"],"needs_review")
            self.assertEqual(errors(rows),[])
        p=plan(["厚度估计区间为1–3毫米。"],["在已知厚度范围内，厚度扫描区间为0.5–7毫米。"])
        p["transition_contract"]={"contexts":{"p":{"object":"木板"},"q":{"object":"玻璃"}}}
        self.assertEqual(audit(p)[0]["status"],"needs_review")

    def test_age_with_independent_signed_sample_indices_and_separate_block(self):
        for unit in ("年","个月","周"):
            prefix=f"设备寿命的95%概率区间都落在7.5—12.5{unit}内。"
            q="在已知设备寿命范围内拟定候选值。"
            target=f"扫描6至13{unit}中的一个候选值。"
            p=plan([prefix,"校准标签从−3至+3。"],[q,target,"试次索引为－3到＋4。"])
            r=audit(p)[0]
            self.assertEqual((r["status"],r["object"],r["claim"]),("contradiction","设备寿命",q))
            self.assertEqual((r["before"]["unit"],r["after"]["quote"]),(unit,target))
            self.assertEqual(intervals("试次索引为－3到＋4。")[0]["lo"],"-3")

    def test_multirange_review_explicit_disambiguation(self):
        a="缆长估计区间为[2, 5]米。"
        b="缆长估计区间为[1, 7]米。"
        c="在上述缆长范围内，缆长扫描区间为[1.5, 6]米。"
        p=plan([a,b],[c])
        raw=audit(p)
        self.assertEqual([x["status"] for x in raw],["needs_review"])
        self.assertEqual(len(raw[0]["before_candidates"]),2)
        p["range_links"]=[{"from":"p","to":"q","object":"缆长","unit":"米","before":b,"after":c,"claim":c,"relation":"within"}]
        self.assertEqual(audit(p)[0]["status"],"verified")
        p["range_links"][0]["before"]=a
        self.assertEqual(audit(p)[0]["status"],"contradiction")
        p["range_links"][0]["before"]="备注才有的数字。"
        bad=audit(p)[0]
        self.assertEqual((bad["status"],bad["link_index"],bad["from"]),("invalid_link",0,"p"))
        self.assertTrue(errors([bad])[0].startswith("RANGE_LINK:"))

    def test_different_quantity_same_unit_select_only_named_one(self):
        p=plan(["门宽估计区间为2–5米。","门高估计区间为4–9米。"],
               ["在已知门宽范围内，门宽扫描区间为1–6米。","门高扫描区间为4–7米。"])
        r=audit(p)[0]
        self.assertEqual((r["status"],r["object"]),("contradiction","门宽"))

    def test_verb_binds_new_operand_when_estimate_is_reprinted(self):
        old="设备寿命的90%概率区间都落在7—12年内。"
        new="第一步设备寿命估计区间为7—12年。第二步把范围放宽到6—15年，检查仪器误差。"
        row=audit(plan([old],[new]))[0]
        self.assertEqual((row["status"],row["after"]["lo"],row["after"]["hi"]),("verified","6","15"))
        ambiguous=new.replace("6—15年","6—15年或5—17年")
        self.assertEqual(audit(plan([old],[ambiguous]))[0]["status"],"needs_review")
        wrong=new.replace("6—15年","8—11年")
        self.assertEqual(audit(plan([old],[wrong]))[0]["status"],"contradiction")

    def test_distributive_owner_and_named_prior_on_a_separate_block(self):
        old="三台设备各自的寿命的90%概率区间都落在7—12年内。"
        bad=["在已知寿命范围内拟定候选值。","第二步在6到15年中的某年设置观察点。","编号取-4至+3。"]
        self.assertEqual(audit(plan([old],bad))[0]["status"],"contradiction")
        fixed=["上一步的寿命范围用来决定测试。","7—12年是第一步的估计区间。第二步对三个设备分别试算，把范围放宽到6—15年。"]
        p=plan([old],fixed)
        row=audit(p)[0]
        self.assertEqual(row["status"],"verified")
        self.assertTrue(any(v["quote"]==fixed[0] for v in row["binding_witnesses"]))
        self.assertTrue(check_display(p,[old,fixed[1]]))
        self.assertEqual(audit(plan([old],[fixed[1]]))[0]["status"],"needs_review")
        self.assertEqual(audit(plan(["保修寿命估计区间为7至12年。"],bad))[0]["status"],"needs_review")

    def test_lexical_only_and_ambiguous_boundaries(self):
        a="推力估计区间为[1, 6]N。"
        p=plan([a],["推力扫描区间为[0.5, 7]N。"])
        self.assertEqual(audit(p)[0]["status"],"needs_review")
        q=plan([a],["在上述推力范围内，推力扫描区间为(1, 4)N。"])
        self.assertEqual(audit(q)[0]["status"],"needs_review")
        self.assertEqual(audit(plan(["本页说明范围。"],["在上述范围内列出材料。"])),[])
        self.assertEqual(audit(plan([a],["在上述范围内列出材料。"])),[])
        self.assertEqual(signals("是否仍在上述范围内？"),[])
        self.assertEqual(signals("并不在上述范围内。"),[])

    def test_public_commands_and_projected_quotes(self):
        seed=json.loads((ROOT/"examples/transition-minimal.json").read_text(encoding="utf8"))
        lines=["缆长估计区间为2至7米。","在已知缆长范围内，缆长扫描区间为1至9米。"]
        for page,line in zip(seed["pages"],lines):
            page["blocks"].append({"anchor":line,"uses":[],"defines":[]})
        self.assertTrue(any(e.startswith("RANGE_VISIBLE:") for e in check_display(seed,[lines[0],"讲稿有但投影没有"])))
        with TemporaryDirectory() as tmp:
            d=Path(tmp)
            path=d/"talk.json"; path.write_text(json.dumps(seed),encoding="utf8")
            receipt=d/"receipt.json"
            for script,args in [("check_plan.py",[]),("verify_run.py",["--receipt",str(receipt)])]:
                proc=subprocess.run([sys.executable,"-X","utf8","-B",str(ROOT/"scripts"/script),str(path),*args],capture_output=True)
                self.assertEqual(proc.returncode,1)
                self.assertIn(b"RANGE_CONTRADICTION:",proc.stdout)
            record=json.loads(receipt.read_text(encoding="utf8"))
            self.assertFalse(record["passed"])
            self.assertTrue(any("RANGE_CONTRADICTION:" in e for s in record["stages"] for e in s["errors"]))
            report=d/"range.json"
            p=subprocess.run([sys.executable,"-B",str(ROOT/"scripts/checks/range_roles.py"),str(path),"--report",str(report)])
            self.assertEqual(p.returncode,1)
            r=json.loads(report.read_text(encoding="utf8"))
            self.assertEqual((r["status"],r["checks"][0]["before"]["quote"]),("failed",lines[0]))


if __name__=="__main__":
    unittest.main(verbosity=2)
