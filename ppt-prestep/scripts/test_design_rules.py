import unittest
import argparse
from design_rules import parse_duration, with_duration
from copy import deepcopy
from content_graph import compile_graph,graph_screen,read_graph
from test_content_graph import tiny
from design_rules import load_design,resolve_rules,design_brief
from transition_screen import InputError
from logic_core import run

class DesignTests(unittest.TestCase):
    def test_duration_revisions(self):
        original = {"requirements":[{"id":"navigation.agendas","value":False,"request":"共用目录"}]}
        first = with_duration(original, parse_duration("8.5"))
        self.assertEqual(load_design(first)["talk.seconds"]["value"], 510)
        second = with_duration(first, parse_duration("1:05"))
        self.assertEqual(load_design(second)["talk.seconds"]["value"], 65)
        self.assertEqual(second["requirements"][0], original["requirements"][0])
        self.assertEqual(len(second["requirements"]), 2)
        for bad in ("-1", "0", "1:60", "0.001", "nan"):
            with self.assertRaises(argparse.ArgumentTypeError):
                parse_duration(bad)

    def test_user_suppresses_default_agenda_with_auditable_decision(self):
        plan=tiny()
        plan["pages"]=[p for p in plan["pages"] if p["id"]!="a"]
        del plan["content_graph"]["pages"]["a"]
        plan["content_graph"]["sections"]=[{"id":"obs","title":"测量"}]
        with self.assertRaises(InputError):compile_graph(plan)
        plan["design"]={"requirements":[{"id":"navigation.agendas","request":"本次共用总目录","value":False}]}
        graph=compile_graph(plan)
        d=resolve_rules(plan["design"],graph)
        self.assertEqual(d["decisions"]["navigation.agendas"]["replaces"]["value"],True)
        self.assertEqual(d["decisions"]["navigation.overview"]["value"],True)
        _,err=read_graph(graph,screen_json=graph_screen(plan,graph))
        self.assertEqual(err,[])

    def test_replace_logical_template_and_keep_core_observations(self):
        graph=compile_graph(tiny())
        d={"requirements":[{"id":"argument.four_frames","request":"此测试专门查双证据","source":[
            '(assert "双证据" (and (edge "m" "b1" "b3") (edge "m" "b2" "b3")))']}]}
        src="\n".join(resolve_rules(d,graph)["source_lines"])
        self.assertNotIn("四问覆盖",src)
        facts,_=read_graph(graph,screen_json=graph_screen(tiny(),graph))
        self.assertEqual(run(src,facts)["status"],"passed")
        facts["edge"].pop()
        self.assertNotEqual(run(src,facts)["status"],"passed")
        self.assertIn("此测试专门查双证据",design_brief(d))
    def test_conflicting_unknown_ill_typed_defaults(self):
        entry={"id":"talk.seconds","request":"八分钟","value":480}
        for entries in ([entry,entry],[dict(entry,id="typo")],[dict(entry,value=True)]):
            with self.assertRaises(InputError):load_design({"requirements":entries})
    def test_requested_method_is_a_checkable_screen_obligation(self):
        plan=tiny()
        graph=compile_graph(plan)
        d={"methods":[{"name":"看样本","purpose":"在结论前识别样本","page":"m","anchor":"样本A"}]}
        logic=resolve_rules(d,graph)
        self.assertEqual(logic["decisions"]["methods"]["bindings"][0]["verification"],"screen_witness")
        ok,_=read_graph(graph,screen_json=graph_screen(plan,graph))
        self.assertEqual(run(logic["source_lines"][-1],ok)["status"],"passed")
        d["methods"][0]["anchor"]="一个未显示的标签"
        self.assertEqual(run(resolve_rules(d,graph)["source_lines"][-1],ok)["status"],"failed")

if __name__=="__main__":unittest.main()
