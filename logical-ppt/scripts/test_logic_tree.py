import copy
import tempfile
import unittest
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

    def test_llm_tasks_and_digest_gate(self):
        kinds=Counter()
        def accepted(payload):
            if any(t["kind"]=="前缀提问" for t in payload["checks"]):
                self.assertEqual(len(payload["checks"]),1)
                self.assertFalse(payload["sources"])
                self.assertEqual(set(payload["checks"][0]),{"id","kind","prefix","open"})
            kinds.update(t["kind"] for t in payload["checks"])
            return {"findings":[{"id":t["id"],"status":"成立","reason":"模拟通过，仅验证回执协议。"} for t in payload["checks"]]}
        for page,kind in zip(self.plan["deck"]["pages"],["cover","agenda","conclusion"]):
            page["pageType"]=kind
        r=validate(self.plan,self.path,with_llm=True,provider=accepted)
        self.assertEqual(set(kinds),{"问答","逻辑边","前缀提问","分句","菱形范式"})
        self.assertEqual(r["semantics"]["status"],"通过")
        self.assertIn("排版环节可自由安排页码、角标、来源行与阅读导航",handoff(self.plan,self.path,r))
        self.plan["deck"]["pages"][0]["goal"]+="另作比较。"
        with self.assertRaisesRegex(ValueError,"不对应"):
            handoff(self.plan,self.path,r)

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
