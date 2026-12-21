import copy
import tempfile
import unittest
from unittest.mock import patch
from collections import Counter
from pathlib import Path

from logic_tree import handoff,validate
from tree_check import questionnaire
from tree_demo import pdf_bytes,sample
from tree_review import review


class LogicTreeTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base=Path(temp.name)
        (self.base/"sample.pdf").write_bytes(pdf_bytes())
        self.path=self.base/"sample.json"
        self.plan=copy.deepcopy(sample("sample.pdf"))

    def errors(self,stage="content"):
        return "\n".join(e["message"] for e in validate(self.plan,self.path,stage)["structure"]["errors"])

    def test_all_subquestions_are_checked_without_layout(self):
        self.assertEqual(len(questionnaire()[1]),21)
        self.plan["deck"]={"pages":[]}
        self.assertFalse(self.errors("answers"))
        self.plan["answers"]["q02"]["图库"]["clauses"]=[]
        self.assertIn("本子问缺少回答",self.errors("answers"))

    def test_form_reordering_keeps_each_questions_own_parts(self):
        import tree_check
        lines=tree_check.QUESTIONNAIRE.read_text(encoding="utf-8-sig").splitlines()
        a,b=[i for i,line in enumerate(lines) if line.startswith("- ")][:2]
        lines[a],lines[b]=lines[b],lines[a]
        form=self.base/"reordered.md"
        form.write_text("\n".join(lines),encoding="utf8")
        with patch.object(tree_check,"QUESTIONNAIRE",form):
            self.assertEqual(questionnaire()[1][0]["parts"],["最小词库","图库"])
            lines[a]=lines[b]
            form.write_text("\n".join(lines),encoding="utf8")
            with self.assertRaisesRegex(ValueError,"题干重复"):
                questionnaire()

    def test_revised_questions_reject_missing_answers_and_obsolete_revisions(self):
        _,questions=questionnaire()
        expected={"q04":"说明思路的形象例子","q05":"研究动机或启发来源",
                  "q06":"宏观问题或总体挑战","q08":"未解决小问题对实际任务的影响",
                  "q11":"具体改变及其作用","q13":"步骤输出",
                  "q15":"与已有路线的差异（如有）","q16":"实验开展方式","q19":"最终结论"}
        self.assertIn("【方法/主要贡献】",questions[10]["section"])
        for qid,part in expected.items():
            with self.subTest(part=part):
                answer=self.plan["answers"][qid].pop(part)
                errors=validate(self.plan,self.path,"answers")["structure"]["errors"]
                self.assertTrue(any(e["at"]==f"{qid}.{part}" for e in errors))
                self.plan["answers"][qid][part]=answer
        self.plan["questionnaire"]="older-form-with-the-same-question-count"
        self.assertIn("问卷版本变更",self.errors("answers"))

    def test_review_receives_relevant_answers_and_their_evidence(self):
        reviewed={}
        def accept(batch):
            for task in batch["checks"]:
                reviewed[task["part"]]=task
                for related in task.get("context",[]):
                    self.assertTrue(set(related["evidence"])<=set(batch["sources"]))
            return {"findings":[{"id":t["id"],"status":"成立","reason":"测试回执"} for t in batch["checks"]]}
        result=validate(self.plan,self.path,"answers",with_llm=True,provider=accept)
        self.assertEqual(result["semantics"]["status"],"通过")
        for part,required in [("最终结论","具体研究目标"),("处理步骤","改变对应的技术难点"),
                              ("与已有路线的差异（如有）","逐路线做法")]:
            context={x["part"]:x for x in reviewed[part]["context"]}
            self.assertTrue(context[required]["answer"])
        baseline=reviewed["与已有路线的差异（如有）"]
        self.assertEqual({x["subject"] for x in baseline["context"] if x["part"] in ("已有路线","逐路线做法")},{"中转入队"})

    def test_demo_structure(self):
        self.assertEqual(self.errors(),"")

    def test_source_text_does_not_require_a_pos_pattern(self):
        from tree_check import Check
        validator=Check(self.plan,self.base if hasattr(self,"base") else Path("."))
        sentence="依据当前观测，直接选择动作。"
        self.assertEqual(validator.clause({"text":sentence,"grammar":"旧字段"},"x"),sentence)
        self.assertFalse(validator.issues)
        validator.clause({"tokens":[{"n":"absent"}]},"x")
        self.assertTrue(any("不存在的词元" in e["message"] for e in validator.issues))

    def test_projection_additions_are_distinct_from_scientific_text(self):
        from reading_aids import is_aid,projected_aid
        from screen_inventory import compare_page
        page={"title":"实验", "components":[{"ui":{"labels":["11个样本"]}}]}
        self.assertTrue(is_aid("第11页"))
        self.assertFalse(is_aid("第11页报告了11个样本。"))
        self.assertTrue(projected_aid("11",11,(.9,.93,.97,.97)))
        self.assertFalse(projected_aid("11",11,(.4,.5,.6,.6)))
        self.assertEqual(compare_page(page,{},["实验","11个样本","11","来源：作者图2"],["11"]),[])
        self.assertTrue(compare_page(page,{},["实验","11"],["11"]))
        self.assertTrue(compare_page(page,{},["实验","11个样本","12"]))

    def test_missing_extra_reversed_edges(self):
        edges=self.plan["deck"]["pages"][0]["diamonds"][0]["edges"]
        edges[0].update({"from":"finding","to":"relay"})
        errors=self.errors()
        self.assertIn("缺边 relay → finding",errors)
        self.assertIn("多余或反向边 finding → relay",errors)

    def test_no_subpoint_title_and_no_actual_reply(self):
        self.plan["deck"]["pages"][2]["title"]="其他页"
        self.plan["deck"]["diamonds"][0]["edges"][1]["answer"]="没有显示的用语"
        errors=self.errors()
        self.assertIn("分要点名称必须直接出现在",errors)
        self.assertIn("回答短句没有出现在目标节点",errors)

    def test_acknowledged_both_comparisons(self):
        self.plan["deck"]["pages"][0]["components"][2]["takes"].pop()
        self.assertIn("未声明接住 direct.keep",self.errors())

    def test_fanout_three_children_does_not_require_sibling_edges(self):
        page=copy.deepcopy(self.plan["deck"]["pages"][2])
        page.update(id="p4",title="读取阶段复核",takes=["p1.verify"])
        page["position"]["whole"]["label"]="读取阶段复核"
        self.plan["deck"]["pages"][0]["opens"]["verify"]={"need":"怎样再核对取任务？","nouns":["n04"]}
        self.plan["deck"]["pages"].append(page)
        d=self.plan["deck"]["diamonds"][0]
        d["members"].append("p4")
        d["edges"].append({"from":"p1","to":"p4","type":"展开","point":"verify","answer":"执行端读取任务队列"})
        self.assertEqual(self.errors(),"")

    def test_reading_sheet_is_complete_without_slides(self):
        from reading_sheet import reading_sheet
        self.plan["deck"]={"pages":[]}
        sheet=reading_sheet(self.plan,self.path)
        self.assertEqual(sheet.count("\n### "),len(questionnaire()[1]))
        self.assertIn("短任务写入计数 · 理论解释",sheet)
        self.assertIn("纵轴设定",sheet)
        self.assertIn("示例材料第3行",sheet)
        del self.plan["answers"]["q18"]["理论解释"]["rows"]["count"]
        with self.assertRaisesRegex(ValueError,r"q18\.理论解释\.count"):
            reading_sheet(self.plan,self.path)

    def test_llm_tasks_and_digest_gate(self):
        kinds=Counter()
        readbacks=[]
        def accepted(payload):
            if any(t["kind"]=="屏显复读" for t in payload["checks"]):
                self.assertFalse(payload["sources"])
                for task in payload["checks"]:
                    self.assertEqual(task["kind"],"屏显复读")
                    self.assertEqual(set(task["screen"]),{"title","headings","components","tables"})
                    self.assertFalse({"speech","goal","evidence","answers"} & task.keys())
                    readbacks.append(task)
            else:
                self.assertFalse(readbacks)
            if any(t["kind"]=="前缀提问" for t in payload["checks"]):
                self.assertEqual(len(payload["checks"]),1)
                self.assertFalse(payload["sources"])
                self.assertEqual(set(payload["checks"][0]),{"id","kind","prefix","open"})
            kinds.update(t["kind"] for t in payload["checks"])
            return {"findings":[{"id":t["id"],"status":"成立","reason":"模拟通过，仅验证回执协议。"} for t in payload["checks"]]}
        # Complete presentation needs coverage of every major question in form order.
        from question_order import chapters
        qs=questionnaire()[1]
        self.plan["documentScope"]="full"
        pages=self.plan["deck"]["pages"]
        for page,kind in zip(pages,["cover","agenda","body"]):
            page["pageType"]=kind
        source=pages[-1]
        for i,(section,keys) in enumerate(chapters(qs).items()):
            page=source if i==0 else copy.deepcopy(source)
            if i:
                key=f"question{i}"
                page.update(id=f"extra{i}",takes=["p1."+key],opens={})
                pages[0]["opens"][key]={"need":"入队的任务由谁取走？","nouns":["n04"]}
                whole=self.plan["deck"]["diamonds"][0]
                whole["members"].append(page["id"])
                whole["edges"].append({"from":"p1","to":page["id"],"type":"展开","point":key,"answer":"执行端读取任务队列"})
                pages.append(page)
            page["section"]=section
            for comp in page["components"]:
                comp["presents"]=[keys[0]]
        pages[-1]["pageType"]="conclusion"
        pages[1].update(layout="两图同高紧邻",visual={"重点":"两阶段的交接位置"})
        r=validate(self.plan,self.path,with_llm=True,provider=accepted)
        self.assertTrue(r["structure"]["ok"],r["structure"]["errors"])
        self.assertTrue({"问答","逻辑边","前缀提问","分句","菱形范式","章节归属"} <= set(kinds))
        self.assertEqual(r["semantics"]["status"],"通过")
        self.assertEqual([x["number"] for x in readbacks],list(range(1,len(pages)+1)))
        self.assertIsNone(readbacks[0]["previous"])
        self.assertEqual(readbacks[1]["previous"],readbacks[0]["screen"])
        incomplete=copy.deepcopy(r)
        incomplete["semantics"]["findings"].pop()
        with self.assertRaisesRegex(ValueError,"缺少逐项"):
            handoff(self.plan,self.path,incomplete)
        for reason in ("   ",True):
            invalid=copy.deepcopy(r)
            invalid["semantics"]["findings"][0]["reason"]=reason
            with self.assertRaisesRegex(ValueError,"缺少逐项"):
                handoff(self.plan,self.path,invalid)
        brief=handoff(self.plan,self.path,r)
        from outline_delivery import manifest
        result=manifest(self.plan)
        self.assertTrue(result["production"]["requiresRenderedReview"])
        for key in ("layout","visual"):
            self.assertEqual(result["pages"][1][key],pages[1][key])
        self.assertIn("排版提示（不上屏）　两图同高紧邻",brief)
        self.assertIn("两阶段的交接位置",brief)
        self.assertIn("排版环节可自由安排页码、角标、来源行与阅读导航",brief)
        from reading_sheet import reading_sheet
        reason=self.plan["answers"]["q18"]["理论解释"]["rows"]["count"]["clauses"][0]["text"]
        self.assertIn(reason,reading_sheet(self.plan,self.path))
        self.assertNotIn(reason,brief)
        self.plan["deck"]["pages"][0]["goal"]+="另作比较。"
        with self.assertRaisesRegex(ValueError,"不对应"):
            handoff(self.plan,self.path,r)

    def test_readback_can_reject_an_otherwise_accepted_outline(self):
        def judge(payload):
            return {"findings":[{"id":t["id"],"status":"不成立" if t["id"]=="readback.2" else "成立",
                                 "reason":"仅测试协议"} for t in payload["checks"]]}
        result=validate(self.plan,self.path,with_llm=True,provider=judge)
        self.assertEqual(result["semantics"]["status"],"待修订")
        self.assertEqual([r["id"] for r in result["semantics"]["findings"] if r["status"]!="成立"],["readback.2"])

    def test_missing_review_fails_instead_of_auto_approving(self):
        tasks=[{"id":"a","kind":"分句","evidence":[]}]
        with self.assertRaisesRegex(ValueError,"遗漏"):
            review(tasks,{},lambda payload:{"findings":[]})

    def test_structural_errors_skip_the_model(self):
        self.plan["answers"]["q01"]={}
        def fail(payload):
            self.fail("结构失败后不应调用模型")
        receipt=validate(self.plan,self.path,with_llm=True,provider=fail)
        self.assertFalse(receipt["structure"]["ok"])
        self.assertEqual(receipt["semantics"]["status"],"未运行")

if __name__=="__main__":
    unittest.main()
