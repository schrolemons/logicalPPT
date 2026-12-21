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
        self.plan["answers"]["q03"]["研究点关键词"]["clauses"]=[{"text":"待填。"}]
        self.assertTrue({"answerObjects.baselines.staged.routes","q03.研究点关键词"} <= self.locations())
        self.assertFalse(meaningful("___。"))

    def test_scene_keywords_and_idea_length(self):
        self.plan["answers"]["q03"]["研究点关键词"]["clauses"] = [{"text": "入口应直接写入。"}]
        self.plan["answers"]["q04"]["一句话宏观思路"]["clauses"] += [{"text": "再讲一个例子。"}]
        self.assertTrue({"q03.研究点关键词", "q04.一句话宏观思路"} <= self.locations())

    def test_review_receives_the_part_and_verifiable_clause_addresses(self):
        task = next(t for t in self.check().tasks if t["id"] == "q03.场景的固有特征")
        self.assertEqual(task["otherParts"], ["研究点关键词"])
        self.assertIn("所需的场景特征", task["criterion"])
        self.assertEqual(task["answerUnits"][0]["id"], "q03.场景的固有特征.clauses[1]")
        inspiration = next(t for t in self.check().tasks if t["id"].startswith("q05."))
        self.assertIn("观察", inspiration["criterion"])

    def test_only_one_core_innovation_can_be_selected(self):
        items = self.plan["answerObjects"]["components"]["items"]
        items["second"] = {**items["gateway"], "name":"另一项实现"}
        expand(self.plan, self.questions)
        issue = next(e for e in self.check().issues if e["at"] == "answerObjects.components")
        self.assertIn("最多展开1项", issue["message"])

    def test_answer_points_keep_bold_labels_and_skip_inline_emphasis(self):
        from reading_audit import audit_markdown
        q = self.questions[2]
        sheet = (
            f"### {q['question']}\n"
            "| **研究点关键词** | 任务调度、队列 | 摘要 |\n"
            "- **场景的固有特征。** 固定条件下有**同一队列**。**补充观察。** 入口提交任务。\n"
        )
        report = audit_markdown(sheet, [q])
        self.assertTrue(report["ok"])
        self.assertFalse(report["unverifiedFormats"])
        self.assertEqual(report["checks"][0]["answerPoints"], [
            {"line": 2, "point": "研究点关键词"},
            {"line": 3, "point": "场景的固有特征"},
            {"line": 3, "point": "补充观察"},
        ])

    def test_markdown_audit_reports_missing_duplicate_empty_and_bad_formats(self):
        from reading_audit import audit_markdown
        markdown = "\n".join(
            f"### {q['question']}\n\n普通答案。"
            for q in self.questions
        ) + "\n### 补充问题？\n\n补充答案。"
        self.assertTrue(audit_markdown(markdown, self.questions)["ok"])
        keywords = self.questions[2]["question"]
        markdown = markdown.replace(f"{keywords}\n\n普通答案。",
            f"{keywords}\n\n- **研究点关键词。** 这是一整句解释。\n\n### {keywords}")
        markdown = markdown.replace(self.questions[4]["question"], "【动机/启发】换成了别的问题？")
        markdown = markdown.replace("补充答案。", "待填。")
        result = audit_markdown(markdown, self.questions)
        self.assertEqual(result["missing"], [self.questions[4]["question"]])
        self.assertEqual(result["supplemental"], 1)
        messages = [row["message"] for row in result["issues"]]
        for detail in ("关键词", "重复", "题干", "缺少实际回答"):
            self.assertTrue(any(detail in message for message in messages))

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
        tasks={t["id"]:t for t in self.check().tasks}
        self.assertEqual({t["id"] for t in tasks["q18.支持的判断.count"]["context"]},
                         {"q17.逐实验所检验主张.count","q18.实验结果.count"})
        self.assertEqual({t["id"] for t in tasks["q18.理论解释.count"]["context"]},
                         {"q18.实验结果.count"})

    def test_results_require_axes_and_theory_and_close_in_four_parts(self):
        by_id={q["id"]:q for q in self.questions}
        self.assertNotIn("成立条件",by_id["q18"]["fields"])
        self.assertEqual(list(by_id["q19"]["fields"]),
            ["宏观方法与目标重述","具体方法简要讲述","实验结果简要讲述","最终结论"])
        self.assertEqual(list(by_id["q21"]["fields"]),["优点","缺点","领域前景与本文价值"])
        self.plan["answers"]["q17"]["横轴设定"]["rows"]["count"]["clauses"]=[]
        self.plan["answers"]["q18"]["理论解释"]["rows"]["count"]["clauses"]=[]
        self.assertTrue({"q17.横轴设定.count","q18.理论解释.count"}<=self.locations())

    def test_dependency_lines_follow_sections_even_when_parents_are_reordered(self):
        import re
        questions=copy.deepcopy(self.questions)
        for q in questions:
            q["parents"].reverse()
        sections={q["key"]:q["section"] for q in questions}
        edges=re.findall(r"^  (\w+) (-->|-\.->)\|[^|]*\| (\w+)$",render(questions,".md"),re.M)
        self.assertEqual(len(edges),sum(len(q["parents"]) for q in questions))
        for source,arrow,target in edges:
            self.assertEqual(arrow=="-->",sections[source]==sections[target])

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
