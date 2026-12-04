import unittest
from term_highlight import Vocabulary
from discourse_labels import echo_goal
from meeting_patterns import allowed,check_instance,experiment_evidence
from tree_catalog import PATTERNS

def group(*items):
    return [{"node":str(i),"role":r} for i,r in enumerate(items)]

class MeetingLogic(unittest.TestCase):
    def test_layers_and_optional_foundation(self):
        self.assertNotIn("研究切入",allowed("paragraph"))
        self.assertNotIn("导航",PATTERNS["paragraph"])
        roles=group("定义","使用方式")
        check_instance("deck","知识基础",roles,[("0","1")])
        roles=group("定义","使用方式","方法对比","具体例子")
        for edges in [[("1","2"),("2","3")],[("1","3"),("3","2")],[("1","2"),("1","3")]]:
            check_instance("deck","知识基础",roles,[("0","1"),*edges])
        with self.assertRaises(ValueError):
            check_instance("deck","知识基础",roles,[("0","1"),("2","3"),("3","2")])
        with self.assertRaises(ValueError):
            check_instance("paragraph","知识基础",roles,[])

    def test_experiment_dependencies_and_compatible_measures(self):
        roles=group("数据","描述","解读")
        check_instance("page","实验解释",roles,[("0","1"),("1","2")])
        with self.assertRaisesRegex(ValueError,"缺边"):
            check_instance("page","实验解释",roles,[("0","2")])
        with self.assertRaisesRegex(ValueError,"数量"):
            check_instance("page","实验解释",roles[:2],[])
        nodes={"0":{"text":"图","figures":["f"]},"1":{"text":"用时47秒"},"2":{"text":"规划耗时较短"}}
        experiment_evidence(roles,nodes,lambda n:n["text"])
        nodes["2"]["text"]="成功率较高"
        with self.assertRaisesRegex(ValueError,"指标"):
            experiment_evidence(roles,nodes,lambda n:n["text"])

    def test_vocabulary_paints_only_registered_terms(self):
        lex={"nouns":{"n1":{"word":"预测误差"},"n2":{"word":"CEM"}},"verbs":{"v1":{"word":"预测"}}}
        text="用CEM预测位置，检验预测误差；CEMX及预测器。"
        parts=Vocabulary(lex).highlight(text)
        self.assertEqual("".join(p["text"] for p in parts),text)
        self.assertEqual([p["text"] for p in parts if "id" in p],["CEM","预测","预测误差"])
        self.assertTrue(echo_goal("回答“怎么部署？”",[]))
        self.assertTrue(echo_goal("怎么部署。",["怎样训练？；怎么部署？"]))
        self.assertFalse(echo_goal("部署时由策略直接选动作。",["怎么部署？"]))

    def test_method_leads_to_conclusion(self):
        roles=group("主题","方法","结论")
        check_instance("paragraph","方法与结论",roles,[("0","1"),("1","2")])
        with self.assertRaisesRegex(ValueError,"缺边"):
            check_instance("paragraph","方法与结论",roles,[("0","1"),("0","2")])
if __name__=="__main__":unittest.main()
