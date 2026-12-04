import unittest
from clause_structure import structure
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

    def test_source_clause_grammar_and_units(self):
        lex={"nouns":{"n1":{"word":"模型"},"n2":{"word":"状态"}},"verbs":{"v1":{"word":"预测","type":"精确"}}}
        clause={"id":"s","text":"模型预测状态。","tokens":[{"n":"n1"},{"v":"v1"},{"n":"n2"},"。"]}
        s=structure(clause,lex)
        self.assertEqual([a["role"] for a in s["constituents"]],["主语","谓语","宾语"])
        self.assertEqual(s["tokens"][1]["class"],"精确")
        with self.assertRaisesRegex(ValueError,"定位"):
            structure(clause,lex,[("对象","动作")])
        t=structure({"id":"x","text":"0.98","tokens":["0.98"],"cell":{"row":"模型","column":"用时"}},lex)
        self.assertEqual(t["form"],"表格单元")
        self.assertEqual(t["constituents"],[])
if __name__=="__main__":unittest.main()
