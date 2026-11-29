"""Projection-level regressions for the four-question structure."""
from copy import deepcopy
import unittest

from argument_roles import check, entries, screen_mapping
from transition_screen import InputError


def specimen():
    # A synthetic external-sort talk. Slide count and order within each section can vary.
    text = {
        "Q1": {"领域问题":"如何给大于内存的文件排序？", "本文问题":"内存固定时如何减少磁盘访问？", "重要性":"每多一轮读写都要重读整个文件。"},
        "Q2": {"做法":"传统归并分别读取各段。", "成效":"可以排序超过内存的文件。", "局限成因":"缓冲区太小会增加整段读写。", "本文改进":"更改每轮参与归并的段数。"},
        "Q3": {"一般思路":"分段排好序再归并成一个文件。", "技术挑战":"缓冲不足会使段数超过可读上限。", "解决方法":"缓冲不足时限制同时打开的段。", "过程总览":"分段写出有序文件再分轮归并。", "关键模块":"按现有内存计算可打开的段数。"},
        "Q4": {"判据及理由":"统计读写次数以估算磁盘负担。","条件":"两种方案输入相同大小的文件。","基线做法":"固定使用两路归并作为对照。","结果":"构造样例中节约一次整文件读取。","结论边界":"该样例没有计入调度时间。"},
    }
    mapping, display, pages = {}, {}, {}
    for question, roles in text.items():
        page = question.lower()
        pages[page] = {"role":"content", "frames":[question]}
        display[page] = []
        mapping[question] = {}
        for role, quote in roles.items():
            display[page].append(role + "｜" + quote)
            item = [page, quote]
            if question == "Q2":
                item.append("传统归并")
            if role in ("技术挑战", "解决方法"):
                item.append("缓冲不足")
            mapping[question][role] = [item]
    return mapping, {"mode":"full", "pages":pages}, display


class VisibleArguments(unittest.TestCase):
    def setUp(self):
        self.mapping, self.graph, self.display = specimen()

    def issues(self):
        return "\n".join(check(self.mapping, self.graph, self.display))

    def test_complete_single_page_sections(self):
        self.assertEqual(self.issues(), "")

    def test_split_labels_and_two_page_section(self):
        self.display["q1"] = [x for line in self.display["q1"] for x in line.split("｜")]
        tail = self.display["q3"][2:]
        self.display["q3"] = self.display["q3"][:2]
        self.display = {key: value for pair in self.display.items()
                        for key, value in ([pair, ("mechanism", tail)] if pair[0] == "q3" else [pair])}
        self.graph["pages"]["mechanism"] = {"role":"content", "frames":["Q3"]}
        for role in ("解决方法", "过程总览", "关键模块"):
            self.mapping["Q3"][role][0][0] = "mechanism"
        self.assertEqual(self.issues(), "")

    def test_questions_cannot_only_live_in_notes_or_agenda(self):
        self.display["q1"][0] = "问题及其重要性"
        self.assertIn("ARG_VISIBLE: Q1.领域问题", self.issues())
        self.graph["pages"]["q3"]["role"] = "agenda"
        self.assertIn("ARG_BODY: Q3.一般思路", self.issues())

    def test_title_cannot_substitute_for_general_approach(self):
        quote = self.mapping["Q3"]["一般思路"][0][1]
        self.display["q3"][0] = "思路与技术挑战｜" + quote
        self.assertIn("ARG_CUE: Q3.一般思路", self.issues())
        self.display["q3"][0] = "思路与技术挑战｜基本思路｜" + quote
        self.assertEqual(self.issues(), "")

    def test_content_cannot_disappear_while_role_labels_remain(self):
        self.display["q1"][2] = "重要性"
        self.assertIn("ARG_VISIBLE: Q1.重要性", self.issues())
        self.display["q3"][1] = "技术挑战"
        self.assertIn("ARG_VISIBLE: Q3.技术挑战", self.issues())

    def test_method_before_challenge_and_wrong_branch(self):
        self.display["q3"][1:3] = reversed(self.display["q3"][1:3])
        self.assertIn("ARG_ORDER", self.issues())
        self.mapping["Q3"]["解决方法"][0][2] = "磁盘容量"
        self.assertIn("ARG_PAIR", self.issues())

    def test_framework_heading_and_short_schema_diagnostics(self):
        self.mapping["Q3"]["一般思路"][0][1] = "思路与技术挑战"
        with self.assertRaisesRegex(InputError, "ARG_EMPTY: Q3.一般思路"):
            list(entries(self.mapping))
        del self.mapping["Q1"]["本文问题"]
        with self.assertRaisesRegex(InputError, "ARG_ROLE: Q1缺少「本文问题」"):
            list(entries(self.mapping))

    def test_route_bindings_outcome_order_and_reused_quote(self):
        self.mapping["Q2"]["本文改进"][0][2] = "另一路线"
        self.assertIn("ARG_PAIR: Q2", self.issues())
        self.display["q4"].insert(0, self.display["q4"].pop(3))
        self.assertIn("ARG_ORDER: Q4", self.issues())
        self.mapping["Q4"]["结论边界"] = deepcopy(self.mapping["Q4"]["结果"])
        self.assertIn("ARG_DISTINCT: Q4", self.issues())

    def test_only_explicit_override_or_excerpt_may_omit_map(self):
        with self.assertRaisesRegex(InputError, "ARG_MAP"):
            screen_mapping({}, self.graph)
        self.assertIsNone(screen_mapping({"design":{"requirements":[{"id":"argument.visible_roles",
            "value":False, "request":"本次只做一场提案评议。"}]}}, self.graph))
        self.graph["mode"] = "excerpt"
        self.assertIsNone(screen_mapping({}, self.graph))


if __name__ == "__main__":
    unittest.main(verbosity=2)
