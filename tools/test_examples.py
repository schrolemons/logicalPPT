"""Replay the published case studies and remove one bridge witness at a time."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"ppt-prestep/scripts"))
from pptlogic import compile_program, evaluate
from review_alignment import align
from transition_screen import digest, read, screens


class PublishedCases(unittest.TestCase):
    def test_paper_claims_and_mutations(self):
        cases = {
            "jump-hash": [
                ("p06","本文另加一项存储设定","条件来自独立设定"),
                ("p06","给定键落到哪一桶仍需要映射规则","候选集合与选择规则"),
                ("p11","这个例子只说明如何辨认b和j","算例定位符号，尾概率支撑一般结论"),
                ("p19","未单列这些读操作的扣时方式","竞争负载的计时边界")],
            "flash-attention": [
                ("p16","比较标准实现与FlashAttention的运算量","密集分支的同任务对照"),
                ("p18","块稀疏FlashAttention为0.89毫秒","稀疏分支的变体对照"),
                ("p14","反向的同阶结论由附录C定理5另证","前反向的证据分别定位")],
            "seam-carving": [
                ("p15","若各像素能量固定","能量均值推断的前提"),
                ("p16","论文未给全局法横坐标的换算细节","不规则结果的比较坐标"),
                ("p17","每步增加上一步宽度的50%","分步扩展的分母")]}
        for name, mutations in cases.items():
            plan = read(ROOT/"examples"/name/"talk.json")
            program = compile_program(plan)
            evidence_dir = ROOT / "evaluation" / name
            frozen = evidence_dir / "screen.json"
            original = read(frozen)
            checked = evaluate(program,screens(original["pages"]),screen_doc=original)
            self.assertTrue(checked["passed"],name)
            self.assertEqual(checked["evidence_scope"]["review_count"],0)
            receipt = {**checked, "format":"pptlogic-receipt/1", "scope":"all",
                       "input_kind":"screen", "input_sha256":digest(frozen)}
            self.assertEqual(align(original,receipt,read(evidence_dir/"reader.json"),digest(frozen))["status"],
                             "reader_clear")
            for page,witness,rule in mutations:
                with self.subTest(paper=name,page=page,rule=rule):
                    changed = deepcopy(original)
                    target = next(p for p in changed["pages"] if p["id"]==page)
                    for block in target["blocks"]:
                        block["anchor"] = block["anchor"].replace(witness,"…")
                    failed = evaluate(program,screens(changed["pages"]),screen_doc=changed)
                    self.assertFalse(failed["passed"])
                    self.assertIn(rule,[r.get("name") for r in failed["content_logic"]["statements"]
                                        if r["status"]=="failed"])


if __name__=="__main__":
    unittest.main(verbosity=2)
