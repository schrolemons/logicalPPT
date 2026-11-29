"""Replay the published case studies and remove one bridge witness at a time."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"logical-ppt/scripts"))
from pptlogic import compile_program, evaluate
from content_graph import graph_screen
from review_alignment import align
from transition_screen import InputError, digest, read, screens


class PublishedCases(unittest.TestCase):
    def test_source_inventory_survives_dropped_or_swapped_branches(self):
        from branch_scope import audit, overview_labels
        from source_scope import verify_snapshot, quotes
        plan = read(ROOT/"examples/mapreduce/talk.json")
        snapshot = read(ROOT/"examples/mapreduce/source_scope.json")
        graph = compile_program(plan)["content_graph"]
        display = screens(plan["pages"])
        def replay(candidate):
            return audit(candidate["scope_inventory"],candidate["branch_groups"],candidate["argument_map"],graph,display,True)["errors"]
        self.assertEqual(replay(plan),[])
        axis = "执行条件与具体机制"
        damaged = deepcopy(plan)
        del damaged["branch_groups"][axis]["branches"]["末尾慢任务"]
        self.assertIn("SCOPE_COVERAGE",str(replay(damaged)))
        del damaged["scope_inventory"][axis]["末尾慢任务"]
        self.assertIn("SCOPE_FREEZE",str(verify_snapshot(damaged,snapshot,set())))
        damaged = deepcopy(plan)
        groups = damaged["branch_groups"][axis]["branches"]
        a,b = groups["工作进程失效"],groups["末尾慢任务"]
        a["challenge"],b["challenge"] = b["challenge"],a["challenge"]
        self.assertIn("BRANCH_DERIVATION",str(replay(damaged)))
        damaged = deepcopy(plan)
        branch = damaged["branch_groups"][axis]["branches"]["工作进程失效"]
        branch["trace"]["result"] = "先完成者提交结果"
        self.assertIn("BRANCH_TRACE",str(replay(damaged)))
        damaged = deepcopy(plan)
        damaged["branch_groups"][axis]["overview"] = ["p14",plan["pages"][13]["blocks"][3]["anchor"]]
        self.assertIn("BRANCH_ORDER",str(replay(damaged)))
        self.assertTrue(overview_labels(plan["pages"],{}))
        self.assertTrue(quotes(snapshot,["only an unrelated sentence"]))

    def test_all_selected_figures_and_promised_forms_survive(self):
        from visual_coverage import coverage
        from source_scope import verify_snapshot
        plan = read(ROOT/"examples/mapreduce/talk.json")
        rows = read(ROOT/"examples/mapreduce/visuals.json")["pages"]
        numbers = range(1,len(plan["pages"])+1)
        self.assertEqual(coverage(plan,rows,numbers),[])
        only_method = [r for r in rows if r["slide"]==11]
        errors = coverage(plan,only_method,numbers)
        self.assertTrue(all(any(e.startswith(k) for e in errors) for k in ("FIG_RESULT:","FIG_ORIGINAL:","FIG_FORM:")))
        damaged = deepcopy(rows)
        next(r for r in damaged if r["slide"]==13)["diagrams"][0]["kind"] = "graph"
        self.assertIn("FIG_FORM: p13",str(coverage(plan,damaged,numbers)))
        unbound = deepcopy(plan)
        unbound["source_figures"]["selected"] = [s for s in unbound["source_figures"]["selected"] if s["atom"]!="sort_failure"]
        self.assertIn("FIG_UNUSED: 原文的关键图sort_failure",str(coverage(unbound,rows,numbers)))
        del unbound["source_figures"]["atoms"]["sort_failure"]
        self.assertIn("FIG_FREEZE",str(verify_snapshot(unbound,read(ROOT/"examples/mapreduce/source_scope.json"),set(),check_figures=True)))

    def test_theory_case_keeps_the_reason_inside_each_proof(self):
        plan = read(ROOT / "examples/dijkstra/talk.json")
        program = compile_program(plan)
        clean = graph_screen(plan, program["content_graph"])
        self.assertTrue(evaluate(program, screens(clean["pages"]), screen_doc=clean)["passed"])
        for page, quote, name in (("p12", "已选边全在已定侧，跨界边f不可能已选", "交换不会撤回此前的选择"),
                                  ("p14", "跨向Y的边已参与更新", "首次离开已定区域给出下界")):
            damaged = deepcopy(clean)
            for node in next(p for p in damaged["pages"] if p["id"] == page)["blocks"]:
                node["anchor"] = node["anchor"].replace(quote, "……")
            result = evaluate(program, screens(damaged["pages"]), screen_doc=damaged)
            self.assertIn(name, [s["name"] for s in result["content_logic"]["statements"]
                                 if s["status"] == "failed"])

    def test_full_talk_and_missing_visible_argument(self):
        plan = read(ROOT / "examples/mapreduce/talk.json")
        program = compile_program(plan)
        screen = graph_screen(plan, program["content_graph"])
        checked = evaluate(program, screens(screen["pages"]), screen_doc=screen)
        self.assertTrue(checked["passed"], checked["status"])
        self.assertEqual(checked["argument_roles"]["status"], "passed")
        for question, roles in (("Q1", ("领域问题", "本文问题", "重要性")),
                                ("Q3", ("一般思路", "技术挑战", "解决方法"))):
            for role in roles:
                with self.subTest(question=question, role=role):
                    page, quote, *_ = plan["argument_map"][question][role][0]
                    damaged = deepcopy(screen)
                    body = next(slide["blocks"] for slide in damaged["pages"] if slide["id"] == page)
                    for block in body:
                        block["anchor"] = block["anchor"].replace(quote, "……")
                    result = evaluate(program, screens(damaged["pages"]), screen_doc=damaged)
                    self.assertFalse(result["passed"])
                    self.assertTrue(any(e.startswith(f"ARG_VISIBLE: {question}.{role}")
                                        for e in result["argument_roles"]["errors"]))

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
            evidence_dir = ROOT / "evaluation" / name
            with self.assertRaisesRegex(InputError, "ARG_MAP"):
                compile_program(plan)
            program = read(evidence_dir / "v1.0.pptlogic")
            frozen = evidence_dir / "screen.json"
            original = read(frozen)
            checked = evaluate(program,screens(original["pages"]),screen_doc=original)
            self.assertTrue(checked["passed"],name)
            self.assertEqual(checked["argument_roles"]["status"], "unassessed")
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
