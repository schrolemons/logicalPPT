import copy
import unittest
from pathlib import Path
from question_logic import SCHEMA, expand, meaningful, validate_schema
from question_order import chapters, review_order
from question_view import render
from tree_check import Check, questionnaire
from tree_demo import sample


class QuestionContracts(unittest.TestCase):
    def setUp(self):
        self.questions = questionnaire()[1]
        self.plan = sample("tutorial.pdf")

    def check(self):
        check = Check(self.plan,Path("."))
        check.answers()
        return check

    def locations(self):
        return {e["at"] for e in self.check().issues}

    def test_equal_counts_do_not_hide_a_missing_route(self):
        rows=self.plan["answers"]["q10"]["逐路线做法"]["rows"]
        rows["unknown"]=rows.pop("relay")
        self.assertTrue({"q10.逐路线做法.relay","q10.逐路线做法.unknown"}<=self.locations())

    def test_one_change_can_address_two_selected_limits(self):
        registry=self.plan["answerObjects"]
        registry["limits"]["items"]["recovery"]["selected"]=True
        self.assertIn("answerObjects.limits.recovery",self.locations())
        registry["changes"]["items"]["bypass"]["links"]["limits"].append("recovery")
        self.assertFalse(self.locations())
        registry["limits"]["items"]["recovery"]["selected"]=False
        self.assertIn("answerObjects.changes",self.locations())

    def test_optional_absence_and_required_research_question(self):
        group=self.plan["answerObjects"]["paperLimits"]
        group["items"]={}
        for field in self.plan["answers"]["q20"].values():
            field["rows"]={}
        self.assertIn("answerObjects.paperLimits",self.locations())
        group["absence"]={"reason":"本示例结论段未列作者自述局限。","evidence":["s4"]}
        self.assertFalse(self.locations())
        group["coverageEvidence"]=[]
        self.assertIn("answerObjects.paperLimits.coverageEvidence",self.locations())
        self.plan["answerObjects"]["goals"]["items"]={}
        self.assertIn("answerObjects.goals",self.locations())

    def test_empty_cell_and_dangling_dependency(self):
        self.plan["answerObjects"]["baselines"]["items"]["staged"]["links"]["routes"]=["missing"]
        self.plan["answers"]["q03"]["必要性"]["clauses"]=[{"text":"待填。"}]
        self.assertTrue({"answerObjects.baselines.staged.routes","q03.必要性"} <= self.locations())
        self.assertFalse(meaningful("___。"))

    def test_expand_is_idempotent_and_preserves_completed_answers(self):
        old=copy.deepcopy(self.plan["answers"])
        self.plan["answerObjects"]["routes"]["items"]["third"]={"name":"第三条路线","evidence":["s2"]}
        expand(self.plan,self.questions)
        for q in self.questions:
            for field,g in q["fields"].items():
                updated=self.plan["answers"][q["id"]][field]
                if g=="routes":
                    self.assertEqual(updated["rows"]["third"],{"clauses":[],"evidence":[]})
                    self.assertEqual(updated["rows"]["relay"],old[q["id"]][field]["rows"]["relay"])
                else:
                    self.assertEqual(updated,old[q["id"]][field])
        saved=copy.deepcopy(self.plan)
        expand(self.plan,self.questions)
        self.assertEqual(self.plan,saved)

    def test_illegal_schema_edge_and_cycle(self):
        schema=copy.deepcopy(SCHEMA)
        schema["questions"][1]["parents"][0]["upstream"]="错误字段"
        with self.assertRaisesRegex(ValueError,"必答项"):
            validate_schema(schema)
        schema=copy.deepcopy(SCHEMA)
        schema["questions"][0]["parents"]=[{"source":"resources","upstream":"最小词库","downstream":"必备概念","relation":"反向"}]
        with self.assertRaisesRegex(ValueError,"回路"):
            validate_schema(schema)

    def test_interpretation_receives_its_own_experiment_result(self):
        inventory=self.plan["answerObjects"]["experiments"]["items"]
        inventory["other"]=copy.deepcopy(inventory["count"])
        inventory["other"]["name"]="另一实验"
        expand(self.plan,self.questions)
        for q in self.questions:
            for field,group in q["fields"].items():
                if group=="experiments":
                    self.plan["answers"][q["id"]][field]["rows"]["other"]={
                        "clauses":[{"text":"另一实验的合成结果。"}],"evidence":["s3"]}
        task=next(t for t in self.check().tasks if t["id"]=="q18.支持的判断.count")
        self.assertEqual({t["id"] for t in task["context"]},
                         {"q17.逐实验所检验主张.count","q18.实验结果.count"})

    def test_html_and_markdown_share_the_schema(self):
        from html.parser import HTMLParser
        class Links(HTMLParser):
            def handle_starttag(parser,tag,attrs):
                values=dict(attrs)
                if tag=="article": nodes.add(values["id"])
                if tag=="a": links.add(values["href"].removeprefix("#"))
        nodes,links=set(),set()
        Links().feed(render(self.questions,".html"))
        self.assertEqual(nodes,{q["id"] for q in self.questions})
        self.assertEqual(links,nodes)
        path=Path(__file__).resolve().parents[1]/"references/问卷逻辑树.md"
        self.assertEqual(path.read_text("utf8"),render(self.questions,".md"))

    def test_dependencies_never_reorder_slides_or_license_cross_chapter_exposition(self):
        pages=[{"id":str(i),"section":name,"components":[{"id":"c","presents":[keys[0]],"ui":{"labels":["正文"]}}]}
               for i,(name,keys) in enumerate(chapters(self.questions).items())]
        plan={"deck":{"pages":pages}}
        pages[3]["components"][0]["uses"]=["results","changes"]
        tasks=[]
        self.assertFalse(review_order(plan,self.questions,{},tasks))
        self.assertEqual(len(tasks),len(pages))
        pages[3]["components"][0]["presents"].append("results")
        self.assertTrue(any("主讲" in e for e in review_order(plan,self.questions,{})))
        pages[3]["components"][0]["presents"].pop()
        pages[3],pages[4]=pages[4],pages[3]
        self.assertTrue(any("倒置" in e for e in review_order(plan,self.questions,{})))
        del pages[0]
        self.assertTrue(any("缺少本章" in e for e in review_order(plan,self.questions,{})))


if __name__=="__main__":
    unittest.main()
