from copy import deepcopy
from unittest import TestCase, main

from review_alignment import align
from transition_screen import InputError


class AlignmentTests(TestCase):
    def setUp(self):
        self.screen = {"pages": [{"id": p,"title": title,"blocks": [{"anchor": txt}]}
                       for p,title,txt in [("x","单次调用","记录单次访存量"),("y","训练","报告训练总耗时")]]}
        self.receipt = {"format":"pptlogic-receipt/1", "scope":"all", "input_kind":"screen",
                        "input_sha256":"fp","status":"passed",
                        "checks":[{"op":"transition","passed":True,"proof":{"from":"x","to":"y"}}],
                        "numeric_ranges":{"checks":[]},"comparison_targets":{"checks":[]}}
        self.row = {"from":"x","to":"y","score":1,"prior":"单次访存量","next":"训练总耗时",
                    "why":"缺少从一次调用开销转到完整训练的解释。"}

    def test_identifies_undetected_gap_and_distinguishes_existing_warning(self):
        reader={"scores":[self.row],"screen_sha256":"fp"}
        result=align(self.screen,self.receipt,reader,"fp")
        self.assertEqual(result["passed_transition_without_warning"][0]["from"],"x")
        self.receipt["comparison_targets"]["checks"]=[{"status":"needs_review","from":"x","to":"y","reason":"复核参照对象"}]
        self.assertEqual(align(self.screen,self.receipt,reader,"fp")["passed_transition_without_warning"],[])

    def test_requires_identical_input_and_two_real_excerpts(self):
        for fields,fp in [({},"other"),({"next":"备注才有的材料"},"fp"),({"to":"x"},"fp"),({"score":True},"fp")]:
            with self.subTest(fields=fields,fp=fp), self.assertRaises(InputError):
                align(self.screen,self.receipt,{"scores":[{**self.row,**fields}],"screen_sha256":fp},"fp")

    def test_reader_packet_scores_recomputed(self):
        b={**deepcopy(self.row),"score":2}
        result=align(self.screen,self.receipt,{"real":[{"from":1,"to":2,"min":2,"readers":{"A":self.row,"B":b}}],
                                              "screen_sha256":"fp"},"fp")
        self.assertEqual(result["reader_attention"][0]["lowest_reader_score"],1)

    def test_open_intrapage_issue_survives_perfect_transitions(self):
        reader={"scores":[{**self.row,"score":2}],"screen_sha256":"fp",
                "page_findings":[{"page":"x","quote":"单次访存量","why":"分母有歧义","status":"open"}]}
        result=align(self.screen,self.receipt,reader,"fp")
        self.assertEqual(result["status"],"needs_reader_review")
        self.assertEqual(result["reader_attention"],[])
        reader["page_findings"][0]["quote"]="不在屏幕上的数量"
        with self.assertRaises(InputError):align(self.screen,self.receipt,reader,"fp")


if __name__=="__main__":
    main()
