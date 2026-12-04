from copy import deepcopy
import unittest

from speech_coverage import identity, verify
from transition_screen import InputError


class SpeechCoverageTest(unittest.TestCase):
    def setUp(self):
        self.lines = ["按方程推演", "评分只给回报", "来源"]
        self.page = {
            "id":"p01", "type":"method-comparison", "screen_sha256":identity(self.lines),
            "complex":True, "order":["model", "score"],
            "units":[
                {"id":"model", "label":"人工模型", "screen":[1], "say":["用接触方程预测"]},
                {"id":"score", "label":"评分器", "screen":[2],
                 "say":["给候选序列一个分数", "无法定位碰撞步骤"]},
            ],
            "tradeoffs":[{"unit":"score", "fact":"给候选序列一个分数", "impact":"无法定位碰撞步骤"}],
            "optional":[{"screen":[3], "role":"attachment", "reason":"出处"}],
        }
        self.script = "人工模型用接触方程预测。评分器给候选序列一个分数，单凭分数无法定位碰撞步骤。"

    def check(self, script=None):
        return verify({"version":1, "pages":[self.page]}, [self.lines],
                      [self.script if script is None else script])

    def test_paraphrase_and_optional_source(self):
        self.assertTrue(self.check()["passed"])

    def test_detached_qualifier_is_review_only(self):
        result = self.check(self.script + "回报分数没有这个用途。")
        self.assertTrue(result["passed"])
        self.assertEqual(result["score"], 100)
        self.assertIn("SPEECH_SIDENOTE", result["review"][0])
        result = self.check(self.script + "相同浮点运算量下，规划成功率更高。")
        self.assertEqual(result["review"], [])

    def test_opening_must_be_the_first_sentence(self):
        self.page["opening"] = "人工模型用接触方程预测。"
        self.assertTrue(self.check()["passed"])
        self.assertIn("SPEECH_OPENING", self.check("这里先交代背景。" + self.script)["errors"][0])
        self.page["opening"] = self.script
        self.assertIn("SPEECH_OPENING", self.check()["errors"][0])

    def test_opening_required_on_all_pages_of_an_annotated_contract(self):
        other = deepcopy(self.page)
        other["id"] = "p02"
        self.page["opening"] = "人工模型用接触方程预测。"
        result = verify({"version":1, "pages":[self.page, other]}, [self.lines, self.lines],
                        [self.script, self.script])
        self.assertTrue(result["pages"][0]["errors"] == [])
        self.assertIn("SPEECH_OPENING: p02", result["errors"][0])

    def test_omission_and_off_topic(self):
        result = self.check(self.script.replace("单凭分数无法定位碰撞步骤", "用分数挑选候选"))
        self.assertIn("SPEECH_OMISSION", result["errors"][0])
        self.assertFalse(self.check("在本实验中模型训练五小时。")["passed"])

    def test_unmapped_component(self):
        self.page["optional"] = []
        self.assertIn("SPEECH_UNMAPPED", self.check()["errors"][0])

    def test_agenda_preview_only_requires_the_signpost(self):
        self.page.update(type="agenda", complex=False, order=[])
        self.page["optional"].append({"screen":[2], "role":"agenda-preview", "reason":"下文正文展开"})
        self.page["units"].pop()
        self.assertTrue(self.check("用接触方程预测。")["passed"])
        self.assertFalse(self.check("直接展开评估。")["passed"])
        self.page["type"] = "process"
        with self.assertRaisesRegex(InputError, "agenda-preview仅用于目录页"):
            self.check("用接触方程预测。")

    def test_changed_screen(self):
        self.lines[1] = "评分提供状态"
        self.assertIn("SPEECH_SCREEN_CHANGED", self.check()["errors"][0])

    def test_complex_page_order(self):
        result = self.check("评分器给候选序列一个分数，单凭分数无法定位碰撞步骤。人工模型用接触方程预测。")
        self.assertIn("SPEECH_ORDER", result["errors"][0])

    def test_tradeoff_order(self):
        result = self.check("人工模型用接触方程预测。评分器无法定位碰撞步骤，它给候选序列一个分数。")
        self.assertIn("SPEECH_IMPACT_ORDER", result["errors"][0])

    def test_recitation_is_penalized(self):
        self.lines = ["编码器将当前相机画面编码成紧凑的状态表示",
                      "预测器根据该状态表示与候选动作预测下一状态"]
        self.page.update(type="process", complex=False, order=[], optional=[],
                         screen_sha256=identity(self.lines))
        for unit,line in zip(self.page["units"],self.lines):
            unit["say"] = [line]
        result = self.check("。".join(self.lines))
        self.assertEqual(result["score"],70)
        self.assertEqual(result["status"],"needs_review")


if __name__ == "__main__":
    unittest.main()
