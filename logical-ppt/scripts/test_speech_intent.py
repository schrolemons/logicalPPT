"""Frozen speaker note and independent, constructed build-system counterexamples."""
import unittest
from copy import deepcopy

from speech_coverage import identity, verify
from speech_intent import freeze, inspect, unpack
from transition_screen import InputError


OLD = ("预先推演让机器人在行动前比较几套动作的后果，省去反复试错和复位的成本。"
       "语言推演难以独立完成这种评估，因为语言模型按上下文生成文字，描述的轨迹是否符合物理规律还得用实际观测核验，候选越多也越占用上下文。"
       "因此可以引入专门的预测模块，根据同一起点和不同动作估计后续状态，再用真实操作记录检验预测误差，供决策器按目标比较。")
NEXT = "可以从各自的适用范围比较三类控制方法。"
P04 = {"id":"p04","source":"组会原备注第04页；判别条件取自讲者对此页的逐句批注。","steps":[
    {"aim":"说明推演能节省哪种试错成本","entry":["总起","行动前比较"],"next":"语言模型能否可靠地完成这种评估？","rules":[],
     "support":[["依据","反复试错和复位","行动前比较"]]},
    {"aim":"解释仅凭文字推演不足以判断实际运动","entry":["回应","难以独立完成这种评估"],"next":"什么样的推演过程可以直接检验？",
     "support":[["依据","按上下文生成文字","难以独立完成这种评估"]],"rules":[
        ["difference","实际观测核验",["按词元概率续写","估计下一词元"],"生成过程没有显式的状态转移约束"],
        ["cost","占用上下文","同一预算下能比较的候选动作更少"]]},
    {"aim":"从可核验的预测说明引入模块的理由","entry":["回应","预测模块"],"next":"实际控制任务都需要推演整条轨迹吗？","rules":[
        ["difference","同一起点","按一致规则估计动作后果","可用执行结果核验"],
        ["use",["各条预测轨迹","候选动作的预期回报"],"按目标比较","预测误差"]]}]}


def page(rules,entry="构建器",next_question=None):
    return {"id":"p01","source":"受控构建示例。测试前约定内容摘要、变更清单和验证阶段的用途。",
            "steps":[{"aim":"解释构建器怎样处理变更","entry":["总起",entry],"next":next_question,"rules":rules}]}


DIFFERENCE = ["difference","最终都要运行测试",["按文件字节计算摘要","按字节计算文件摘要"],"时间未变也能识别内容变化"]
COST = ["cost","占用内存","同一预算能保留的目标文件更少"]
USE = ["use","变更依赖清单","选择重编译目标","测试通过率"]


def codes(issues):
    return [issue.split(":")[0] for issue in issues]


class SpeechIntentTest(unittest.TestCase):
    def test_frozen_original_four_faults(self):
        self.assertEqual(codes(inspect(P04,OLD,NEXT)),
                         ["SPEECH_DISTINCTION","SPEECH_COST_EFFECT","SPEECH_DISTINCTION","SPEECH_DATAFLOW"])

    def test_same_card_accepts_supported_relations_without_optional_cost(self):
        text=("预先推演便于在行动前比较候选动作。仅靠文字难以独立完成这种评估，因为语言模型估计下一词元，"
              "生成过程没有显式的状态转移约束。预测模块按一致规则估计动作后果，其预测可用执行结果核验，"
              "决策器依据{}按目标比较候选动作。")
        for output in ("各条预测轨迹","候选动作的预期回报"):
            with self.subTest(output=output):
                self.assertEqual(inspect(P04,text.format(output),NEXT),[])

    def test_common_condition_does_not_distinguish_methods(self):
        self.assertIn("SPEECH_DISTINCTION",codes(inspect(page([DIFFERENCE]),"构建器最终都要运行测试。")))

    def test_mechanism_without_impact(self):
        self.assertIn("SPEECH_MECHANISM_EFFECT",codes(inspect(page([DIFFERENCE]),"构建器按文件字节计算摘要。")))

    def test_distinctive_mechanism_with_an_alias(self):
        self.assertEqual(inspect(page([DIFFERENCE]),"构建器按字节计算文件摘要，因此时间未变也能识别内容变化。"),[])

    def test_reversed_causal_claim_uses_all_the_same_terms(self):
        card=page([DIFFERENCE])
        self.assertEqual(inspect(card,"构建器时间未变也能识别内容变化，是因为按文件字节计算摘要。"),[])
        for wrong in ["构建器因为时间未变也能识别内容变化，所以按文件字节计算摘要。",
                      "构建器按文件字节计算摘要的原因在于时间未变也能识别内容变化。"]:
            self.assertIn("SPEECH_MECHANISM_EFFECT",codes(inspect(card,wrong)))

    def test_optional_cost_must_lead_to_a_consequence_when_spoken(self):
        card=page([COST])
        self.assertIn("SPEECH_COST_EFFECT",codes(inspect(card,"构建器的缓存占用内存。")))
        self.assertEqual(inspect(card,"构建器的缓存占用内存，同一预算能保留的目标文件更少。"),[])
        self.assertEqual(inspect(card,"构建器重用已保存的目标文件。"),[])

    def test_other_subject_cannot_supply_consequence(self):
        self.assertIn("SPEECH_COST_EFFECT",codes(inspect(page([COST]),"构建器的缓存占用内存，另一方面同一预算能保留的目标文件更少。")))

    def test_local_reason_may_finish_in_next_sentence(self):
        card=page([COST],next_question="缓存减少后还能保存多少目标文件？")
        card["steps"].append({"aim":"指出预算限制","entry":["回应","目标文件更少"],"next":None,"rules":[]})
        self.assertEqual(inspect(card,"构建器的缓存占用内存。因此同一预算能保留的目标文件更少。"),[])

    def test_product_and_metric_both_present_but_wrong_operand(self):
        wrong="构建器生成变更依赖清单，再依据测试通过率选择重编译目标。"
        right="测试通过率用于发布前评估，构建器依据变更依赖清单选择重编译目标。"
        self.assertEqual(codes(inspect(page([USE]),wrong)),["SPEECH_DATAFLOW"])
        self.assertEqual(inspect(page([USE]),right),[])

    def test_metric_really_used_online_if_source_specifies_that_policy(self):
        rule=["use","测试通过率","选择重试批次","静态依赖清单"]
        self.assertEqual(inspect(page([rule]),"构建器依据测试通过率选择重试批次。"),[])

    def test_no_checkbox_escape_on_obvious_causal_or_budget_statement(self):
        for line in ["构建器因为缓存失效而重编译。","构建器会占用内存。","构建器因此改用另一种指纹。",
                     "构建器依据测试通过率选择重编译目标。"]:
            with self.subTest(line=line):
                self.assertIn("SPEECH_RULE_REQUIRED",codes(inspect(page([]),line)))
        self.assertEqual(inspect(page([]),"构建器不占用内存。"),[])
        unrelated=["cost","扫描文件","准备时间更长"]
        self.assertIn("SPEECH_RULE_REQUIRED",codes(inspect(page([unrelated]),"构建器会占用内存。")))

    def test_false_handoff_and_negative_mechanism(self):
        card=page([DIFFERENCE])
        self.assertIn("SPEECH_DISTINCTION",codes(inspect(card,"构建器并非按文件字节计算摘要，时间未变也能识别内容变化。")))
        card["steps"][0]["entry"][0]="回应"
        coverage={"moves":[[card["steps"][0]["aim"],None,None]]}
        issues=inspect(card,"构建器按文件字节计算摘要，时间未变也能识别内容变化。","",coverage,[["交代场景","如何构建？","时间未变"]])
        self.assertIn("SPEECH_INTENT_ANSWER",codes(issues))

    def test_natural_navigation_and_general_explanation(self):
        card=page([["explain","输入超出内存容量","必须分批读取"]])
        self.assertEqual(inspect(card,"构建器输入超出内存容量，因此必须分批读取。"),[])
        self.assertIn("SPEECH_EXPLANATION_LINK",codes(inspect(card,"构建器输入超出内存容量。")))
        self.assertEqual(inspect(page([]),"构建器是本节的研究对象。"),[])

    def test_true_but_unrelated_tail_is_rejected_even_when_all_keys_exist(self):
        text="构建器按文件字节计算摘要，时间未变也能识别内容变化，这个构建器的版本按月发布。"
        issues=inspect(page([DIFFERENCE]),text)
        self.assertEqual(codes(issues),["SPEECH_CLAUSE_PURPOSE"])
        self.assertIn("版本按月发布",issues[0])

    def test_subordinate_example_must_be_tied_to_its_declared_parent(self):
        card=page([DIFFERENCE])
        card["steps"][0]["support"]=[["条件","源文件是本地文件","按文件字节计算摘要"]]
        self.assertEqual(inspect(card,"假设源文件是本地文件，构建器按文件字节计算摘要，时间未变也能识别内容变化。"),[])
        card["steps"][0]["support"][0][2]="没有登记的论点"
        with self.assertRaisesRegex(InputError,"本句已登记"):freeze({"version":1,"pages":[card]})

    def test_changed_plan_malformed_card_and_wrong_sentence_count(self):
        plan={"version":1,"pages":[page([USE])]}
        self.assertEqual(unpack(freeze(plan)),plan["pages"])
        record=freeze(deepcopy(plan))
        record["plan"]["pages"][0]["source"]+="改动"
        with self.assertRaisesRegex(InputError,"CHANGED"):unpack(record)
        for rules in (None,[["unknown","词段"]],[["cost","同一词","同一词"]],[[]]):
            with self.assertRaisesRegex(InputError,"SCHEMA"):freeze({"version":1,"pages":[page(rules)]})
        self.assertIn("SPEECH_INTENT_COUNT",codes(inspect(plan["pages"][0],"构建器。另一句。")))

    def test_delivery_gate_rejects_missing_card_and_checks_actual_notes(self):
        card=page([USE])
        text="构建器生成变更依赖清单，再依据测试通过率选择重编译目标。"
        screen=["重编译"]
        mapped={"id":"p01","type":"background","screen_sha256":identity(screen),"complex":False,
                "opening":text,"points":[],"links":[],"moves":[[card["steps"][0]["aim"],None,None]],
                "units":[{"id":"build","label":"重编译","screen":[1],"say":["构建器生成变更依赖清单"]}]}
        mapping={"version":3,"pages":[mapped]}
        with self.assertRaisesRegex(InputError,"SPEECH_INTENT_MISSING"):
            verify(mapping,[screen],[text],require_intent=True)
        legacy=verify(mapping,[screen],[text])
        self.assertEqual(legacy["scope"],"coverage-only")
        self.assertTrue(legacy["passed"])
        result=verify(mapping,[screen],[text],intent=freeze({"version":1,"pages":[card]}),require_intent=True)
        self.assertEqual(result["scope"],"coverage-and-declared-relations")
        self.assertEqual(codes(result["errors"]),["SPEECH_DATAFLOW"])


if __name__=="__main__":
    unittest.main()
