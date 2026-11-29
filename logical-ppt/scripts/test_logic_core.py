"""Executable controls for the rule language, using only synthetic classroom examples."""
import unittest

from logic_core import LIMITS, analyze, catalog, run


class CoreTests(unittest.TestCase):
    def test_counter_program_and_addition_homomorphism(self):
        # State 0 checks whether any counters remain in box A; state 1 moves one to B.
        source = """
(func move ((pc int) (a int) (b int)) int
  (if (zero pc)
      (if (zero a) b (move 1 (dec a) b))
      (move 0 a (inc b))))
(func add ((a int) (b int)) int (move 0 a b))
(func double ((a int)) int (if (zero a) 0 (inc (inc (double (dec a))))))
(assert "三颗和四颗" (eq (move 0 3 4) 7))
(assert "加倍与合并次序可交换" (eq (double (add 2 3)) (add (double 2) (double 3))))
"""
        result = run(source,{})
        self.assertEqual(result["status"],"passed",result["diagnostics"])
        self.assertEqual([r["status"] for r in result["statements"]],["defined"]*3+["passed"]*2)
        self.assertEqual(result["symbols"][0]["params"][1]["type"],"int")

    def test_graph_many_to_one_and_adjacent_pages(self):
        facts = {"frame":[("Q1",)],"node":[("p1","a"),("p1","b"),("p1","C")],
                 "edge":[("p1","a","C"),("p1","b","C")],"next":[("p1","p2")],
                 "shown":[("p2","积木合计7块。")],"role":[("p2","result")],
                 "section":[("p2","清点")],"subtitle":[("p2","还有多少积木")],"member":[("清点","目录")]}
        src = """
(func joins ((p str) (a str) (b str) (goal str)) bool
  (and (edge p a goal) (edge p b goal)))
(assert "两路进入同一结点" (joins "p1" "a" "b" "C"))
(assert (and (next "p1" "p2") (shown "p2" "合计7块")))
(assert (and (frame "Q1") (node "p1" "C")))
(assert (and (section "p2" "清点") (member "清点" "目录")))
(assert (and (subtitle "p2" "还有多少积木") (role "p2" "result")))
"""
        self.assertTrue(run(src,facts)["passed"])
        facts["edge"].pop()
        res = run(src,facts)
        self.assertEqual(res["status"],"failed")
        self.assertEqual(res["statements"][1]["status"],"failed")
        self.assertEqual(res["statements"][2]["status"],"passed")

    def test_recursive_depth_is_independent_of_host_stack(self):
        src = "(func walk ((n int)) bool (if (zero n) true (walk (dec n))))\n(assert (walk 1400))"
        self.assertTrue(run(src,{},fuel=16000)["passed"])

    def test_divergence_is_inconclusive_and_does_not_starve_next(self):
        src = '(func loop ((n int)) bool (loop n))\n(assert "循环" (loop 0))\n(assert true)'
        r = run(src,{},fuel=15)
        self.assertEqual(r["status"],"inconclusive")
        diagnostic = r["errors"][0]
        self.assertEqual((diagnostic["code"],diagnostic["line"],diagnostic["statement_line"]),("CORE_FUEL",1,2))
        self.assertEqual([x["status"] for x in r["statements"]],["defined","inconclusive","passed"])
        self.assertFalse(run("(func f () bool true)",{})["passed"])
        self.assertTrue(analyze("(func f () bool true)")["passed"])

    def test_unknown_absent_fact_false_and_unknown_page(self):
        src = '(assert (edge "p" "a" "b"))'
        self.assertEqual(run(src, {})["status"],"inconclusive")
        self.assertEqual(run(src, {"edge":[]})["status"],"failed")
        self.assertEqual(run(src, {"edge":[],"partial":["edge"]})["status"],"inconclusive")
        self.assertEqual(run(src, {"edge":[["p","a","b"]],"partial":["edge"]})["status"],"passed")
        self.assertEqual(run('(assert (shown "p" "x"))',{"shown":[("q","x")]})["status"],"inconclusive")
        self.assertEqual(run('(assert (shown "p" "x"))',{"shown":[("p","")]})["status"],"failed")

    def test_lazy_boolean_branches(self):
        src = '(assert (or true (node "missing" "z")))\n(assert (if false (edge "x" "y" "z") true))'
        self.assertTrue(run(src,{})["passed"])
        self.assertEqual(run('(assert (and false (node "p" "x")))',{})["status"],"failed")

    def test_forward_arity_type_ide_diagnostics(self):
        src = '(assert (future))\n(func future () bool true)\n(assert (inc true 2))\n(assert (fram "Q1"))'
        r = analyze(src)
        self.assertEqual(r["status"],"invalid")
        self.assertEqual({e["code"] for e in r["errors"]},{"CORE_SYMBOL_UNDEFINED","CORE_TYPE","CORE_ARITY"})
        unknown = next(e for e in r["errors"] if e.get("actual")=="fram")
        self.assertEqual((unknown["line"],unknown["column"],unknown["end_column"]),(4,10,14))
        self.assertEqual(unknown["replacement"],"frame")
        self.assertIn("hint",unknown)
        self.assertEqual(r["symbols"][0]["name"],"future")

    def test_source_locations_and_parse_recovery(self):
        src = '(assert (eq "猫" "猫"))\n)\n(assert (zero #))\n(assert true)'
        r = analyze(src)
        self.assertEqual([d["line"] for d in r["errors"]],[2,3])
        self.assertEqual(r["statements"][1]["status"],"invalid")
        self.assertEqual(r["statements"][2]["status"],"checked")
        d = analyze('(assert (eq "abc\n true))')
        self.assertTrue(any(x["code"]=="CORE_SYNTAX_STRING" for x in d["errors"]))
        self.assertTrue(any(x["code"]=="CORE_SYNTAX_OPEN" for x in analyze("(assert true")["errors"]))

    def test_bounds_and_external_facts_schema(self):
        for src, code in [
            ("("*100+"true"+")"*100,"CORE_LIMIT_DEPTH"),
            ("(assert (zero "+"9"*90+"))","CORE_LIMIT_INTEGER"),
            ('(assert (eq "'+'x'*(LIMITS["string"]+1)+'" ""))',"CORE_LIMIT_STRING"),
            (" "*(LIMITS["source"]+1),"CORE_LIMIT_SOURCE"),
            ("(assert true)"*(LIMITS["assertions"]+1),"CORE_LIMIT_STATEMENTS")]:
            with self.subTest(code=code):
                self.assertIn(code,[d["code"] for d in run(src,{})["diagnostics"]])
        for facts in [{"edge":[("a","b")]},{"shown":[("a",42)]},{"wrong":[]},{"partial":["who"]}]:
            res=run("(assert true)",facts)
            self.assertEqual(res["status"],"invalid")
            self.assertIsNone(res["errors"][0]["line"])
            self.assertIn("path",res["errors"][0])
        self.assertEqual(run("(assert true)",{},fuel=True)["status"],"invalid")

    def test_runtime_integer_overflow_and_false_have_independent_status(self):
        src = '(assert (zero (inc '+'9'*LIMITS["integer_digits"]+')))\n(assert false)'
        r = run(src,{})
        self.assertEqual(r["status"],"failed")
        self.assertEqual([d["code"] for d in r["errors"]],["CORE_LIMIT_INTEGER","CORE_ASSERT_FALSE"])
        self.assertEqual([s["status"] for s in r["statements"]],["inconclusive","failed"])

    def test_no_host_execution_or_unbound_names(self):
        for src in ['(assert (eval "1"))','(assert (import "os"))','(assert (open "data"))',
                    '(assert (next.__globals__ "x"))','(func f ((x int) (x int)) bool true)',
                    '(func f () int "text")','(func f () bool true) (func f () bool true)',
                    '(assert (eq 1 true))']:
            with self.subTest(src=src):
                self.assertEqual(run(src,{})["status"],"invalid")
        spec=catalog()
        self.assertEqual(spec["relations"]["edge"]["args"],["str"]*3)
        self.assertEqual(spec["operations"]["inc"]["returns"],"int")

    def test_comments_strings_and_no_cross_block_quote(self):
        prog='; 温和的例子\n(assert "引号\\"和;符号" (shown "p" "合 计７块"))'
        self.assertTrue(run(prog,{"shown":[("p","合计7块。")]})["passed"])
        self.assertFalse(run(prog,{"shown":[("p","合计"),("p","7块。")]})["passed"])


if __name__=="__main__":
    unittest.main(verbosity=2)
