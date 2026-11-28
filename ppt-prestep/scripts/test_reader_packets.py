from argparse import Namespace
import json
from pathlib import Path
import tempfile
import unittest

from reader_packets import prepare, score, visible
from transition_screen import read, save

class ReaderTests(unittest.TestCase):
    def test_private_fields_do_not_reach_reader(self):
        page = {"title":"题","script":"私有", "why":"私有", "layout":"私有", "blocks":[
            {"anchor":"屏上文字","why":"私有","labels":[{"private":"私有"}]}]}
        self.assertEqual(visible(page),{"title":"题","blocks":[{"anchor":"屏上文字"}]})
        diagram={"title":"图","blocks":[{"anchor":"甲"},{"anchor":"乙"}],
                 "content":{"nodes":[{"id":"a","block":0},{"id":"b","block":1}],
                            "edges":[{"from":"a","to":"b","relation":"审核私有理由"}]}}
        public=visible(diagram)
        self.assertEqual(public["图示连线"],["组件1 → 组件2"])
        self.assertNotIn("私有",str(public))
        page={"title":"题","blocks":[{"anchor":"出处：第13页，图7｜03"},{"anchor":"量表范围｜03"}]}
        self.assertEqual([b["anchor"] for b in visible(page,3)["blocks"]],["出处：第13页，图7","量表范围｜03"])
        page["blocks"]=[{"anchor":"出处｜原文图2.3 · 3/21"},{"anchor":"准确率 · 3/21"}]
        self.assertEqual([b["anchor"] for b in visible(page,3)["blocks"]],["出处｜原文图2.3","准确率 · 3/21"])

    def test_roundtrip_rejects_wrong_side_and_changed_packet(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            screen=root/"screen.json"
            save(screen,{"pages":[{"title":f"第{i}项","blocks":[{"anchor":"一个动作"}]} for i in range(5)]})
            prepare(Namespace(screen=screen,out=root,seed=91))
            outputs=[root/"a.json",root/"b.json"]
            for name,output in zip(("A","B"),outputs):
                packet=read(root/"packets"/f"{name}.json")
                save(output,[{"item":p["item"],"score":2,"prior":p["前页"]["title"],
                     "next":p["后页"]["title"],"why":"题名变化"} for p in packet])
            args=Namespace(out=root,a=outputs[0],b=outputs[1])
            score(args)
            result=read(root/"comparison.json")
            self.assertEqual(result["counts"],{"0":0,"1":0,"2":4})
            self.assertEqual(len(result["controls"]),3)
            data=read(outputs[0])
            data[0]["prior"]=data[0]["next"]
            save(outputs[0],data)
            with self.assertRaisesRegex(ValueError,"not an excerpt"):score(args)
            save(root/"packets/A.json",[])
            with self.assertRaisesRegex(ValueError,"changed"):score(args)

if __name__=="__main__":
    unittest.main()
