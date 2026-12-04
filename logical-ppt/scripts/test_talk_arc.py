import unittest
from copy import deepcopy
from talk_arc import BACKGROUNDS, check


class BackgroundQuestion(unittest.TestCase):
    def setUp(self):
        self.p={"content_graph":{"mode":"full"},"pages":[{"id":"a","source":"§1"},{"id":"b","source":"§2"}],
                "background_question":{BACKGROUNDS[0]:{"回答":"远程编辑者在等待网络恢复时无法协作。","依据":"引言"},
                                       BACKGROUNDS[1]:["a","并发写入会丢失一方修改。"]}}
        self.screen={"b":[],"a":["并发写入会丢失一方修改。"]}

    def test_no_layout_requirement(self):
        self.assertEqual([],check(self.p,self.screen))
        self.p["background_question"][BACKGROUNDS[1]]={"回答":"并发写入会丢失一次修改。","依据":"相关工作"}
        self.assertEqual([],check(self.p,{}))
        self.p["talk_arc"]={"个人思考":"ignored"}
        self.assertEqual([],check(self.p,{}))

    def test_missing_repeated_unseen_unsourced(self):
        for v,code in [(None,"BACKGROUND_ANSWER"),({"回答":"判断","依据":""},"BACKGROUND_ANSWER"),
                       (["z","缺图"],"BACKGROUND_ANCHOR"),(self.p["background_question"][BACKGROUNDS[0]],"BACKGROUND_LEVELS")]:
            p=deepcopy(self.p);p["background_question"][BACKGROUNDS[1]]=v
            self.assertIn(code," ".join(check(p,self.screen)))

    def test_legacy_reads_only_the_two_backgrounds(self):
        self.p["talk_arc"]=self.p.pop("background_question")
        self.assertEqual([],check(self.p,self.screen))


if __name__=="__main__":unittest.main()
