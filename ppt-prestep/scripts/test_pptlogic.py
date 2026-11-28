"""Independent controls for the portable language. Run with python -B scripts/test_pptlogic.py."""
from copy import deepcopy
from argparse import Namespace
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from pptlogic import Interpreter, build_bundle, compile_program, content_result, range_result
from transition_screen import InputError, read, save, screens


def paper():
    """A synthetic strip-length measurement, independent of the shipped paper programs."""
    a, b = "calibrate", "measure"
    marks = "每个刻度指纸带上的一个标记。"
    length = "两个刻度的间距称为纸带长度。"
    method = "在同一条纸带上，用纸带长度表示两刻度间距。"
    result = "同一条纸带的纸带长度为4格。"
    source = "合成纸带，标记位置2格、6格"
    return {
        "content_graph": {"mode": "excerpt", "pages": {a: {
            "nodes": [{"id": "b1", "block": 0, "label": "刻度"}, {"id": "b2", "block": 1, "label": "纸带长度"},
                      {"id": "b3", "block": 2, "label": "同一条纸带"}],
            "edges": [{"from": "b1", "to": "b2", "relation": "推进", "witness": length}]}}},
        "answers": {
            "Q1": {"领域问题": "怎样测量距离？", "本文问题": "两刻度相距多少？", "重要性": "读数取决于起点。"},
            "Q2": {"实现": "直接读末端。", "效果": "得到末端刻度。", "局限": "起点非零。", "改进": "相减。"},
            "Q3": {"广泛思路": "读两个端点。", "技术挑战": "约定单位。", "方法总览": "同尺相减。", "关键模块": "对齐刻度。"},
            "Q4": {"评估条件": "同一条纸带。", "基线实现": "直接读数。", "证据": "末端6格减起点2格得4格。"},
        },
        "terms": {
            "tick": {"name": "刻度", "aliases": ["刻线"], "definition": "等距标记。", "layer": "基础", "source": source},
            "length": {"name": "纸带长度", "requires": ["tick"], "definition": "两个读数之差。", "layer": "量", "source": source},
        },
        "issues": {"i": "两刻度相距多少？"},
        "claims": {"m": {"issue": "i", "question": "Q3", "method_page": a, "method_anchor": method, "statement": method}},
        "pages": [
            {"id": a, "title": "怎样读两个刻度", "claim": method, "source": source, "questions": ["Q1", "Q2", "Q3"],
             "seconds": 15, "relation": "推进",
             "blocks": [{"anchor": marks, "defines": ["tick"]},
                        {"anchor": length, "defines": ["length"], "uses": ["tick"]},
                        {"anchor": method, "uses": ["length"]}],
             "component_edges": [{"from": 0, "to": 1, "type": "推进", "reason": "先识别刻度，才可比较间距。"}]},
            {"id": b, "title": "两刻度相距多少", "claim": result, "source": source, "questions": ["Q4"],
             "seconds": 15, "relation": "推进", "blocks": [{"anchor": result, "uses": ["length"]}],
             "incoming": {"from": a, "type": "推进", "reason": "在这条纸带上读出间距。"},
             "handoffs": [{"from": a, "term": "length"}]},
        ],
        "evidence": [{"claim": "m", "page": b, "motivated_on": a, "reason_anchor": method, "why": "同尺同单位。",
                      "criterion": "纸带长度", "conditions": "同一条纸带", "result": result, "source": source,
                      "limit": "仅为这一对刻度。"}],
        "transition_contract": {"version": 1,
            "contexts": {p: {"role": role, "object": "同一条纸带", "metric": "纸带长度", "denominator": None, "stage": None}
                         for p, role in ((a, "method"), (b, "result"))},
            "edges": [{"from": a, "to": b, "kind": "sequence", "before": method, "after": result,
                       "link": {"product": "纸带长度", "action": method, "use": result},
                       "timeline": {"mode": "direct", "measure": "纸带长度", "result": result}}]},
    }


def write_pptx(path, lines):
    # Real presentation relationships and shown-slide paragraphs. No Office installation needed.
    p = "http://schemas.openxmlformats.org/presentationml/2006/main"
    r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    a = "http://schemas.openxmlformats.org/drawingml/2006/main"
    with ZipFile(path, "w") as z:
        root = ET.Element(f"{{{p}}}presentation")
        ids = ET.SubElement(root, f"{{{p}}}sldIdLst")
        rels = ET.Element("Relationships")
        for n, paragraphs in enumerate(lines, 1):
            key = f"rId{n}"
            ET.SubElement(ids, f"{{{p}}}sldId", {f"{{{r}}}id": key})
            ET.SubElement(rels, "Relationship", {"Id": key, "Target": f"slides/slide{n}.xml"})
            slide = ET.Element(f"{{{p}}}sld")
            tree = ET.SubElement(ET.SubElement(slide, f"{{{p}}}cSld"), f"{{{p}}}spTree")
            for line in paragraphs:
                tb = ET.SubElement(ET.SubElement(tree, f"{{{p}}}sp"), f"{{{p}}}txBody")
                par = ET.SubElement(tb, f"{{{a}}}p")
                ET.SubElement(ET.SubElement(par, f"{{{a}}}r"), f"{{{a}}}t").text = line
            z.writestr(f"ppt/slides/slide{n}.xml", ET.tostring(slide))
        z.writestr("ppt/presentation.xml", ET.tostring(root))
        z.writestr("ppt/_rels/presentation.xml.rels", ET.tostring(rels))


class LanguageTests(unittest.TestCase):
    def setUp(self):
        self.talk = paper()
        self.p = compile_program(self.talk)
        self.screen = screens(self.talk["pages"])

    def failures(self):
        return [r for r in Interpreter(self.p).run(self.screen, titled=True) if not r["passed"]]

    def test_controls(self):
        self.assertEqual(self.p["atoms"]["tick"]["layer"], self.talk["terms"]["tick"]["layer"])
        del self.p["atoms"]["tick"]["layer"]  # Earlier portable programs did not preserve this annotation.
        self.assertFalse(self.failures())

    def test_component_order_and_term_precedence_are_observed(self):
        lines = self.screen["calibrate"]
        lines[1], lines[2] = lines[2], lines[1]
        self.assertTrue({"before", "requires"} <= {r["op"] for r in self.failures()})

    def test_page_id_order_and_count(self):
        for screen in (dict(reversed(self.screen.items())), {"calibrate": self.screen["calibrate"]}):
            with self.assertRaisesRegex(InputError, "order/count"):
                Interpreter(self.p).run(screen, titled=True)

    def test_changed_slide_even_with_ids_and_claimed_pass(self):
        self.p["passed"] = True
        self.screen["calibrate"] = self.screen["measure"][:]
        self.assertIn("calibrate.title", [r["path"] for r in self.failures()])

    def test_dangling_references_and_unknown_nested_op(self):
        cond = {"op": "shows", "page": "measure", "text": "从未出现"}
        for expr in ({"op": "never"}, {"op": "shows", "page": "wrong", "text": "填充"},
                     {"op": "before", "left": ["measure", -1], "right": ["measure", 0]}):
            p = deepcopy(self.p)
            p["clauses"].append({"op": "if", "when": cond, "then": expr})
            with self.assertRaisesRegex(InputError, "clauses"):
                Interpreter(p)
        self.p["atoms"]["length"]["requires"] = ["missing"]
        with self.assertRaisesRegex(InputError, "unknown|invalid"):
            Interpreter(self.p)

    def test_empty_context_unknown_scope_and_switched_objects(self):
        for page in self.p["pages"]:
            page["context"].update(role="other", object=None, metric=None)
        with self.assertRaisesRegex(InputError, "empty"):
            Interpreter(self.p)
        self.p = compile_program(self.talk)
        self.p["pages"][-1]["context"]["object"] = "另一个对象"
        self.assertTrue(any("另一个对象" in r["detail"] for r in self.failures()))

    def test_framework_and_claim_evidence_bindings(self):
        del self.p["framework"]["Q2"]["answer"]["局限"]
        with self.assertRaisesRegex(InputError, "Q2"):
            Interpreter(self.p)
        self.p = compile_program(self.talk)
        self.p["framework"]["Q4"]["pages"] = ["calibrate", "measure"]
        self.p["framework"]["Q3"]["pages"] = ["measure"]
        with self.assertRaisesRegex(InputError, "method page"):
            Interpreter(self.p)

    def test_evidence_no_fallback_to_incoming_bridge(self):
        self.talk["evidence"][0]["result"] = "纸带长度为20格。"
        with self.assertRaisesRegex(InputError, "screen_anchor"):
            compile_program(self.talk)
        evidence = next(c for c in self.p["clauses"] if c["op"] == "evidence")
        evidence["result"] = "纸带长度为20格。"
        with self.assertRaisesRegex(InputError, "literal result"):
            Interpreter(self.p)
        self.talk["evidence"][0]["result"] = "实际量得两刻度相隔四格。"
        self.talk["evidence"][0]["screen_anchor"] = "纸带长度为4格"
        proof = compile_program(self.talk)
        excerpt = next(c for c in proof["clauses"] if c["op"] == "evidence")
        self.assertEqual(excerpt["witness_mode"], "excerpt")

    def test_condition_observation_uses_the_same_paragraph(self):
        self.p["clauses"].append({
            "op": "if", "when": {"op": "shows", "page": "measure", "text": "复测"},
            "then": {"op": "all", "args": [
                {"op": "together", "page": "measure", "texts": ["复测", "3格"]},
                {"op": "any", "args": [{"op": "shows", "page": "measure", "text": "单位为格"},
                                       {"op": "shows", "page": "measure", "text": "4格"}]}]}})
        self.assertFalse(self.failures())  # Guard false; receipt retains this fact.
        self.screen["measure"] += ["复测", "结果3格"]
        self.assertEqual([r["op"] for r in self.failures()], ["if"])
        self.screen["measure"] += ["复测相距3格"]
        self.assertFalse(self.failures())

    def test_aliases_need_declared_component_and_keyword_forms(self):
        block = self.p["pages"][0]["blocks"][0]
        alt = "纸带上的标记叫作刻线。"
        block["alternatives"] = [alt]
        self.screen["calibrate"][1] = alt
        self.assertFalse(self.failures())
        self.p["atoms"]["tick"]["aliases"] = []
        self.assertTrue(any(r["op"] == "define" for r in self.failures()))

    def test_atom_predicate_requires_the_specified_directed_relation(self):
        rule = {"op": "if", "when": {"op": "mentions", "page": "measure", "atom": "length"},
                "then": {"op": "relates", "page": "measure", "subject": "tick",
                         "verb": "的间距称为", "object": "length"}}
        self.talk["logic_clauses"] = [rule]
        self.p = compile_program(self.talk)
        self.screen["measure"].extend(["纸带长度的间距称为刻度。", "刻度的间距并不称为纸带长度。"])
        self.assertEqual([r["op"] for r in self.failures()], ["if"])
        self.screen["measure"].append("两条刻线的间距称为纸带长度。")
        self.assertFalse(self.failures())

    def test_directed_join_missing_observation_and_counterexample(self):
        from content_graph import graph_screen
        edges = [{"from": n, "to": "b3", "relation": "推进"} for n in ("b1", "b2")]
        self.talk["content_graph"]["pages"]["calibrate"]["edges"] = edges
        self.talk["source_lines"] = [
            "(func 分别指向 ((页 str) (甲 str) (乙 str) (丙 str)) bool",
            "  (and (edge 页 甲 丙) (edge 页 乙 丙)))",
            '(assert "两种输入进入结果" (分别指向 "calibrate" "b1" "b2" "b3"))',
        ]
        p = compile_program(self.talk)
        actual = graph_screen(self.talk, p["content_graph"])
        args = Namespace(source=None, fuel=10000, pptx=None)
        self.assertEqual(content_result(p, args, actual)["status"], "passed")
        actual["pages"][0]["content"]["edges"][1].update({"from": "b3", "to": "b2"})
        failed = content_result(p, args, actual)
        self.assertEqual(failed["status"], "failed")
        self.assertEqual(failed["statements"][-1]["status"], "failed")
        del actual["pages"][0]["content"]["edges"]
        self.assertEqual(content_result(p, args, actual)["status"], "inconclusive")

    def test_absence_of_an_unobserved_relation_is_not_evidence(self):
        from content_graph import graph_screen
        self.talk["content_graph"]["pages"]["calibrate"]["edges"] = []
        self.talk["source_lines"] = ['(assert "两节点没有直接连线" (not (edge "calibrate" "b1" "b3")))']
        p = compile_program(self.talk)
        actual = graph_screen(self.talk, p["content_graph"])
        args = Namespace(source=None, fuel=10000, pptx=None)
        self.assertEqual(content_result(p, args, actual)["status"], "passed")  # Explicit edge inventory.
        del actual["pages"][0]["content"]["edges"]
        self.assertEqual(content_result(p, args, actual)["status"], "inconclusive")

    def test_bundled_cli_from_an_independent_directory(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            bundle = folder / "engine.pyz"
            build_bundle(bundle)
            again = folder / "again.pyz"
            build_bundle(again)
            self.assertEqual(bundle.read_bytes(), again.read_bytes())
            save(folder / "talk.pptlogic", self.p)
            rows = [{"id": pid, "title": lines[0], "blocks": [{"anchor": s} for s in lines[1:]]}
                    for pid, lines in self.screen.items()]
            save(folder / "screen.json", {"pages": rows})
            def run(flag, filename):
                return subprocess.run([sys.executable, "-B", "-X", "utf8", str(bundle), "check", "talk.pptlogic",
                                       flag, filename, "--receipt", "receipt.json"], cwd=folder,
                                      capture_output=True, encoding="utf8")
            res = run("--screen", "screen.json")
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertTrue(read(folder / "receipt.json")["passed"])
            lines = list(self.screen.values())
            write_pptx(folder / "deck.pptx", lines)
            self.assertEqual(run("--pptx", "deck.pptx").returncode, 0)
            write_pptx(folder / "deck.pptx", list(reversed(lines)))
            self.assertEqual(run("--pptx", "deck.pptx").returncode, 1)
            receipt = read(folder / "receipt.json")
            self.assertFalse(receipt["passed"])
            self.assertTrue(any(r["op"] == "page" and not r["passed"] for r in receipt["checks"]))
            del self.p["framework"]["Q3"]
            save(folder / "talk.pptlogic", self.p)
            self.assertEqual(run("--screen", "screen.json").returncode, 2)
            self.assertIn("framework", read(folder / "receipt.json")["error"])

    def test_source_export_fuel_unknown_and_collisions(self):
        from content_graph import graph_screen
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            src = Path(__file__).with_name("pptlogic.py").resolve()
            def cli(*args):
                return subprocess.run([sys.executable, "-B", "-X", "utf8", str(src), *args], cwd=folder,
                                      capture_output=True, encoding="utf8")
            save(folder / "original.json", self.talk)
            original = (folder / "original.json").read_bytes()
            self.assertEqual(cli("compile", "original.json", "-o", "original.json").returncode, 2)
            self.assertEqual((folder / "original.json").read_bytes(), original)
            ok = cli("compile", "original.json", "-o", "paper.pptlogic", "--emit-source", "rules.pptl")
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            self.assertEqual(cli("source", "paper.pptlogic", "-o", "again.pptl").returncode, 0)
            self.assertEqual((folder / "rules.pptl").read_bytes(), (folder / "again.pptl").read_bytes())
            save(folder / "screen.json", graph_screen(self.talk, self.p["content_graph"]))
            check = ("check", "paper.pptlogic", "--screen", "screen.json", "--scope", "content")
            program = (folder / "paper.pptlogic").read_bytes()
            self.assertEqual(cli(*check, "--receipt", "paper.pptlogic").returncode, 2)
            self.assertEqual((folder / "paper.pptlogic").read_bytes(), program)
            pdf = folder / "paper.pdf"
            pdf.write_bytes(b"source")
            self.assertEqual(cli(*check, "--receipt", "paper.pdf").returncode, 2)
            self.assertEqual(pdf.read_bytes(), b"source")
            self.assertEqual(cli("bundle", "-o", "paper.pdf").returncode, 2)
            self.assertEqual(pdf.read_bytes(), b"source")
            rules = folder / "custom.pptl"
            def content(source, code, *opts):
                rules.write_text(source, encoding="utf8")
                run = cli(*check, "--source", "custom.pptl", "--receipt", "r.json", *opts)
                self.assertEqual(run.returncode, code, run.stdout + run.stderr)
                return read(folder / "r.json")["content_logic"]
            self.assertEqual(content('(assert "测量组件" (node "measure" "b1"))', 0)["status"], "passed")
            self.assertEqual(content('(assert "缺失组件" (node "measure" "missing"))', 1)["status"], "failed")
            bad = content('(assert "拼写错误" (typo "x"))', 2)
            self.assertTrue(all(k in bad["errors"][0] for k in ("code", "line", "column", "hint")))
            exhausted = content('(func again ((n int)) bool (again n))\n(assert "预算测试" (again 0))',
                                3, "--fuel", "15")
            self.assertFalse(exhausted["passed"])
            self.assertFalse(content("", 3)["passed"])

    def test_range_links_survive_compilation_and_a_missing_quote_is_located(self):
        old = "转盘频率估计范围为10至20 Hz。"
        new = "转盘频率扫描范围为12至18 Hz，仍在上述转盘频率范围内。"
        self.talk["pages"][0]["blocks"].append({"anchor": old})
        self.talk["pages"][1]["blocks"].append({"anchor": new})
        self.talk["content_graph"]["pages"]["calibrate"]["nodes"].append({"id": "b4", "block": 3})
        self.talk["range_links"] = [{"from": "calibrate", "to": "measure", "object": "转盘频率", "unit": "Hz",
                                    "relation": "within", "before": old, "after": new,
                                    "claim": "仍在上述转盘频率范围内"}]
        program = compile_program(self.talk)
        self.assertEqual(program["range_links"], self.talk["range_links"])
        display = screens(self.talk["pages"])
        checked = range_result(program, display)
        self.assertEqual(checked["checks"][0]["origin"], "explicit_range_link")
        self.assertEqual(checked["status"], "verified")
        display["measure"].remove(new)
        missing = range_result(program, display)
        self.assertEqual(missing["contradiction_count"], 0)
        unlocated = next(r for r in missing["checks"] if r.get("detection") == "unlocated_link")
        self.assertEqual((unlocated["from"], unlocated["to"], unlocated["link_index"]), ("calibrate", "measure", 0))

    def test_portable_range_audit_uses_new_screen_values_and_pptx_paragraphs(self):
        from content_graph import graph_screen
        with TemporaryDirectory() as temp:
            root = Path(temp)
            build_bundle(root / "run.pyz")
            save(root / "paper.pptlogic", self.p)
            screen = graph_screen(self.talk, self.p["content_graph"])
            def check(kind, code, scope="all"):
                if kind == "screen":
                    save(root / "screen.json", screen)
                    target = "screen.json"
                else:
                    write_pptx(root / "deck.pptx", list(screens(screen["pages"]).values()))
                    target = "deck.pptx"
                result = subprocess.run([sys.executable, "-B", "-X", "utf8", "run.pyz", "check", "paper.pptlogic",
                                         "--" + kind, target, "--scope", scope, "--receipt", "receipt.json"],
                                        cwd=root, capture_output=True, encoding="utf8")
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                return read(root / "receipt.json")
            self.assertEqual(check("screen", 0)["numeric_ranges"]["unobserved_pairs"], 1)
            # These sentences are absent from the author program.
            screen["pages"][0]["blocks"].append({"anchor": "转盘频率估计范围为10至20 Hz。"})
            screen["pages"][1]["blocks"].append({"anchor": "转盘频率扫描范围为12至18 Hz，仍在上述转盘频率范围内。"})
            supported = check("screen", 0)["numeric_ranges"]
            self.assertEqual(supported["verified_count"], 1)
            self.assertEqual(supported["checks"][0]["after"]["role"], "scan")
            screen["pages"][1]["blocks"][-1]["anchor"] = "转盘频率扫描范围为8至24 Hz，仍在上述转盘频率范围内。"
            for kind in ("screen", "pptx"):
                rec = check(kind, 1, "content")
                self.assertEqual(rec["failure_count"], 1)
                result = rec["numeric_ranges"]["checks"][0]
                self.assertEqual((result["after"]["lo"], result["after"]["hi"]), ("8", "24"))
                self.assertEqual(result["status"], "contradiction")
            screen["pages"][1]["blocks"][-1]["anchor"] = "转盘频率扫描范围为8至24 kHz，仍在上述转盘频率范围内。"
            rec = check("screen", 0)
            self.assertTrue(rec["passed"])
            self.assertEqual(rec["failure_count"], 0)
            self.assertGreater(rec["range_warning_count"], 0)
            self.assertEqual(rec["numeric_ranges"]["status"], "needs_review")

    def test_portable_comparison_distinguishes_agreement_from_a_reference(self):
        from content_graph import graph_screen
        reference = "校准尺标称宽度"
        before = "校准尺标称宽度为20毫米。"
        aim = "为核对校准尺标称宽度，比较两种读数。"
        def prepare(right):
            talk = paper()
            result = f"尺甲读数与{right}相差0.3毫米。"
            talk["pages"][0]["blocks"].append({"anchor": before})
            talk["content_graph"]["pages"]["calibrate"]["nodes"].append({"id": "ref", "block": 3})
            talk["pages"][1]["blocks"].extend([{"anchor": aim}, {"anchor": result}])
            link = {"from": "calibrate", "to": "measure", "intent": "reference", "targets": [reference],
                    "before": before, "claim": aim,
                    "comparisons": [{"left": "尺甲读数", "right": right, "result": result}]}
            return talk, link
        with TemporaryDirectory() as t:
            root = Path(t)
            build_bundle(root / "check.pyz")
            def portable(program, talk, expected, *, pptx=False):
                save(root / "program.pptlogic", program)
                actual = graph_screen(talk, program["content_graph"])
                if pptx:
                    write_pptx(root / "slides.pptx", list(screens(actual["pages"]).values()))
                    input_args = ["--pptx", "slides.pptx"]
                else:
                    save(root / "shown.json", actual)
                    input_args = ["--screen", "shown.json"]
                p = subprocess.run([sys.executable, "-B", "-X", "utf8", "check.pyz", "check", "program.pptlogic",
                                    *input_args, "--receipt", "receipt.json"], cwd=root, capture_output=True, encoding="utf8")
                self.assertEqual(p.returncode, expected, p.stdout + p.stderr)
                return read(root / "receipt.json")
            ok_talk, ok_link = prepare(reference)
            ok_talk["comparison_links"] = [ok_link]
            good = compile_program(ok_talk)
            self.assertEqual(good["comparison_links"], [ok_link])
            self.assertEqual(portable(good, ok_talk, 0)["comparison_targets"]["verified_count"], 1)
            censored = deepcopy(ok_talk)
            # Relabel this real component; its original comparison is no longer observable.
            censored["pages"][1]["blocks"][-1]["anchor"] = "此次读数另见手写记录。"
            uncertain = portable(good, censored, 1)
            self.assertEqual(uncertain["comparison_targets"]["contradiction_count"], 0)
            self.assertGreater(uncertain["comparison_warning_count"], 0)

            other_talk, wrong_link = prepare("尺乙读数")
            submitted = compile_program(other_talk)
            submitted.pop("comparison_links")  # Earlier v1 programs have no explicit operand bindings.
            self.assertTrue(portable(submitted, other_talk, 0)["passed"])
            # A reader can add the real operands to an existing program and check it independently.
            submitted["comparison_links"] = [wrong_link]
            for pptx in (False, True):
                report = portable(submitted, other_talk, 1, pptx=pptx)
                self.assertEqual(report["failure_count"], 1)
                self.assertEqual(report["comparison_targets"]["contradiction_count"], 1)
                row = report["comparison_targets"]["checks"][0]
                self.assertEqual(row["targets"], [reference])
                self.assertEqual(row["actual_operands"], [["尺甲读数", "尺乙读数"]])
            other_talk["comparison_links"] = [wrong_link]
            with self.assertRaisesRegex(InputError, "COMPAR"):
                compile_program(other_talk)

if __name__ == "__main__":
    unittest.main(verbosity=2)
