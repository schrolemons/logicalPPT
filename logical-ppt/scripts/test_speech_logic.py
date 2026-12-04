import unittest
from speech_coverage import verify, identity
from speech_logic import sentences,visible_pairs,pending_claim_errors
from transition_screen import InputError


class SpokenLogicTest(unittest.TestCase):
    def setUp(self):
        self.screen=["读取记录","读取输入流以还原完整记录。","合并记录","合并同一批次的重复记录。"]
        self.script="读取记录时，解析输入流中的记录。随后合并记录，将重复记录归为一条。"
        self.page={"id":"p01","type":"method-recap","complex":False,
                   "screen_sha256":identity(self.screen),
                   "opening":"读取记录时，解析输入流中的记录。",
                   "points":[[1,"解析输入流中的记录"],[3,"将重复记录归为一条"]],
                   "links":[["步骤","解析输入流中的记录","随后合并记录，将重复记录归为一条"]],
                   "units":[{"id":"read","label":"读取","screen":[1,2],"say":["解析输入流中的记录"]},
                            {"id":"merge","label":"合并","screen":[3,4],"say":["将重复记录归为一条"]}]}

    def check(self,script=None):
        return verify({"version":2,"pages":[self.page]},[self.screen],[script or self.script],require_logic=True)

    def test_pairs_and_names(self):
        self.assertEqual(visible_pairs(self.screen),[1,3])
        self.assertTrue(self.check()["passed"])
        for text in ["读取记录时，解析输入流中的记录。随后将重复记录归为一条。",
                     "读取记录时，解析输入流中的记录。随后将重复记录归为一条，这称为合并记录。",
                     "先读取记录、合并记录。解析输入流中的记录。随后将重复记录归为一条。",
                     "合并记录，将重复记录归为一条。读取记录时，解析输入流中的记录。"]:
            self.assertTrue(any("SPEECH_POINT_NAME_ORDER" in e for e in self.check(text)["errors"]))

    def test_sentence_purpose_and_page_handoff(self):
        from speech_logic import purpose_errors
        parts=sentences(self.script)
        page=dict(self.page,moves=[
            ["说明怎样还原记录","同批重复记录怎样处理？","将重复记录归为一条"],
            ["说明怎样合并重复记录","聚合完的记录交给谁？","下游任务读取结果"]])
        following="下游任务读取结果，随后核对批次。"
        self.assertEqual(purpose_errors(page,parts,following),[])
        for i in (0,1):
            page["moves"][i][2]="下下句才会回答"
            self.assertTrue(any("SPEECH_HANDOFF" in e for e in purpose_errors(page,parts,following)))
        page["moves"]=[]
        self.assertTrue(any("PURPOSE_COUNT" in e for e in purpose_errors(page,parts,following)))

    def test_compact_explanation_needs_no_extra_sentence(self):
        from speech_logic import purpose_errors
        statement="内存不足时，全量排序须写入磁盘，因此交互查询的等待时间会变长。"
        unit={"id":"sort","say":["须写入磁盘","交互查询的等待时间会变长"]}
        trade={"unit":"sort","fact":"须写入磁盘","decision":"交互查询的等待时间会变长"}
        page=dict(self.page,type="method-comparison",units=[unit],tradeoffs=[trade],axis="内存不足时",
                  moves=[["说明全量排序的等待成本",None,None]],
                  explanations=[["内存不足时","须写入磁盘","交互查询的等待时间会变长"]])
        self.assertEqual(purpose_errors(page,[statement],""),[])
        page["explanations"][0].reverse()
        trade["decision"]=trade["fact"]
        page["axis"]="数据库的事务隔离级别"
        issues=purpose_errors(page,[statement],"")
        for code in ("SPEECH_EXPLANATION","SPEECH_DECISION","SPEECH_AXIS"):
            self.assertTrue(any(code in e for e in issues))

    def test_unregistered_and_reversed_screen_points(self):
        for rest in [self.page["points"][:1],list(reversed(self.page["points"])),[]]:
            self.page["points"]=rest
            self.assertTrue(any("SPEECH_POINT_ROSTER" in e for e in self.check()["errors"]))

    def test_shared_subject_does_not_need_signal_word(self):
        self.page["links"]=[["步骤","输入流中的记录","合并记录，将重复记录归为一条","记录"]]
        self.assertTrue(self.check(self.script.replace("随后",""))["passed"])
        self.page["links"][0][-1]="对象"
        self.assertTrue(any("SPEECH_LINK_BRIDGE" in e for e in self.check()["errors"]))

    def test_detached_sentence_and_wrong_relation(self):
        self.assertTrue(any("LINK_COUNT" in e for e in self.check(self.script+"实验采用单张显卡。")["errors"]))
        self.page["links"][0][0]="限定"
        self.assertTrue(any("LINK_BRIDGE" in e for e in self.check()["errors"]))
        self.page["links"][0][1]="一项无关实验"
        self.assertTrue(any("LINK_SPAN" in e for e in self.check()["errors"]))

    def test_unsupported_claim_and_missing_fields(self):
        self.page["type"]="conclusion"
        self.script="总体来说，"+self.script.replace("随后合并记录","主要贡献在于合并记录")
        self.page["opening"]=sentences(self.script)[0]
        self.page["links"][0]=["归纳","解析输入流中的记录","主要贡献在于合并记录，将重复记录归为一条"]
        self.assertTrue(any("SPEECH_CONCLUSION" in e for e in self.check()["errors"]))
        for u in self.page["units"]:u["role"]="synthesis"
        self.assertTrue(any("SPEECH_CLOSING" in e for e in self.check()["errors"]))
        self.page["units"][0]["role"]="answer"
        self.assertTrue(any("SPEECH_CLOSING" in e for e in self.check()["errors"]))
        self.page["units"][-1]["role"]="answer"
        self.assertTrue(self.check()["passed"])
        del self.page["points"]
        self.assertTrue(any("POINT_SCHEMA" in e for e in self.check()["errors"]))

    def test_closing_prefix_is_literal_and_does_not_count_as_the_contribution(self):
        answer="节点失效时仍能完成整批计算"
        for lead in ["主要贡献在于","因此，主要贡献在于","本文的主要贡献在于","主要 贡献在于"]:
            opening="总体来说，系统支持节点失效时的整批计算。"
            script=opening+lead+answer+"。"
            self.page.update(type="conclusion",opening=opening,complex=False,order=[],points=[],
                             links=[["归纳","节点失效时的整批计算",answer,"整批计算"]],
                             units=[{"id":"answer","label":"主要贡献","screen":[1],"role":"answer","say":[answer]}],
                             screen_sha256=identity([answer]))
            receipt=verify({"version":2,"pages":[self.page]},[[answer]],[script])
            self.assertEqual(receipt["passed"],lead=="主要贡献在于",receipt["errors"])
        self.page["units"][0]["say"]=["主要贡献在于"]
        self.page["opening"]="主要贡献在于使用四个线程。"
        receipt=verify({"version":2,"pages":[self.page]},[[answer]],[self.page["opening"]])
        self.assertTrue(any(e.startswith("SPEECH_CLOSING:") for e in receipt["errors"]))

    def test_summary_lead_belongs_to_the_last_spoken_paragraph(self):
        from speech_logic import logic_errors
        page=dict(self.page,type="conclusion",points=[],links=[],
                  units=[{"role":"answer","screen":[1],"say":["失效后仍能恢复计算"]},
                         {"role":"limitation","screen":[2],"say":["只测试了单机"]},
                         {"role":"future","screen":[3],"say":["作者提出测试多机"]}])
        for start,expected in [("总体来说，",True),("总的来看，",True),("综合来看，",True),
                               ("论文还提到，",False),("",False)]:
            script="总体来说，论文验证了故障恢复。\n"+start+"目前只测试了单机，作者提出测试多机。主要贡献在于失效后仍能恢复计算。"
            issues=logic_errors(page,["回答","限制","未来"],script)
            self.assertEqual(not any(e.startswith("SPEECH_CLOSING_LEAD:") for e in issues),expected)
            self.assertFalse(any(e.startswith("SPEECH_CONCLUSION:") for e in issues))

    def test_single_sentence_and_decimal(self):
        self.assertEqual(len(sentences("耗时0.98秒。为什么？另有两个条件；分别核对。")),4)
        self.assertEqual(len(sentences("The measurement was 0.98 seconds. A second trial followed.")),2)
        self.page.update(type="cover",points=[],links=[],opening="介绍模型的用途。",
                         units=[{"id":"u","label":"标题","screen":[1],"say":["介绍模型的用途"]}],
                         screen_sha256=identity(["用途"]))
        self.assertTrue(verify({"version":2,"pages":[self.page]},[["用途"]],["介绍模型的用途。"])["passed"])

    def test_editorial_repetition_preserves_new_conditions(self):
        from speech_coverage import repeated_judgments
        self.assertTrue(list(repeated_judgments("全量排序增加等待时间。因此，全量排序增加等待时间。")))
        self.assertFalse(list(repeated_judgments("全量排序增加等待时间。因此，内存不足时全量排序增加等待时间。")))

    def test_new_delivery_requires_purposes_but_frozen_maps_still_open(self):
        with self.assertRaisesRegex(InputError,"version 3"):
            verify({"version":2,"pages":[self.page]},[self.screen],[self.script],require_purposes=True)
        self.assertTrue(self.check()["passed"])
        result=verify({"version":3,"pages":[self.page]},[self.screen],[self.script])
        self.assertTrue(any("SPEECH_PURPOSE_COUNT" in e for e in result["errors"]))

    def test_previous_version_is_not_delivery_approval(self):
        with self.assertRaisesRegex(InputError,"version 2"):
            verify({"version":1,"pages":[self.page]},[self.screen],[self.script],require_logic=True)
        self.assertTrue(verify({"version":1,"pages":[self.page]},[self.screen],[self.script])["passed"])

    def test_isolated_promise_and_specific_followup(self):
        self.assertTrue(pending_claim_errors(self.page,["保留了哪些信息可以用实验检查。"],""))
        self.assertTrue(pending_claim_errors(self.page,["这一现象有待进一步讨论。"],""))
        parts=["重传次数可以通过测试验证。"]
        following="统计重传次数时，按包序号匹配两次发送记录。"
        self.page["followups"]=[[1,"重传次数","按包序号匹配两次发送记录"]]
        self.assertEqual(pending_claim_errors(self.page,parts,following),[])
        self.assertTrue(pending_claim_errors(self.page,parts,"实验结果良好。"))
        self.assertEqual(pending_claim_errors({"id":"p01"},["实验记录了每秒实际发送的数据包数。"],""),[])

    def test_context_only_does_not_exempt_a_core_point(self):
        self.page["optional"]=[{"role":"screen-context","purpose":"阶段提示","reason":"交接由下一页说明","screen":[5]}]
        self.screen.append("本阶段结束后切换工作进程。")
        self.page["screen_sha256"]=identity(self.screen)
        self.assertTrue(self.check()["passed"])
        self.page["points"].pop()
        self.page["units"].pop()
        self.page["optional"][0]["screen"].extend([3,4])
        self.assertTrue(any("POINT_ROSTER" in e for e in self.check()["errors"]))


if __name__=="__main__":
    unittest.main()

