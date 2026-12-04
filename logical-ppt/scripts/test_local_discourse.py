import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from pptx import Presentation
from pptx.util import Inches

from canvas_patterns import typed_graph
from discourse_units import phrase_grammars, source_units
from meeting_patterns import check_instance
from pptx_view import extract, split_lines
from tree_catalog import GRAMMAR


def bindings(*roles):
    return [{"node":str(i),"role":role} for i,role in enumerate(roles)]


class LocalDiscourse(unittest.TestCase):
    def test_punctuation_and_structural_rows(self):
        self.assertEqual(split_lines("均值为0.98秒，\n样本共享同一配置；换条件后重新测量。"),["均值为0.98秒，样本共享同一配置；","换条件后重新测量。"])
        self.assertEqual(len(source_units("为何收窄？因为时间有限，搜索昂贵。")),1)
        self.assertEqual(split_lines("Use Fig. 2. Compare cost."),["Use Fig. 2.","Compare cost."])
        self.assertEqual([k for _,_,k in source_units("观测 → 表示\n动作 → 结果")],["图式","图式"])
        self.assertTrue(phrase_grammars([{"n":"a"},{"v":"b"},"，",{"n":"a"},{"v":"c"},"。"],
             [{"grammar":"状态","end":3},{"grammar":"状态","end":6}],GRAMMAR))

    def test_shape_import_preserves_whole_claim(self):
        with TemporaryDirectory() as temp:
            pptx=Path(temp)/"source.pptx"
            deck=Presentation();slide=deck.slides.add_slide(deck.slide_layouts[6])
            box=slide.shapes.add_textbox(Inches(1),Inches(1),Inches(7),Inches(3))
            box.text="若样本不足，\n读数会波动；结论仍需复验。"
            deck.save(pptx)
            clauses=extract(pptx,{})["deck"]["pages"][0]["components"][0]["clauses"]
            self.assertEqual([s["text"] for s in clauses],["若样本不足，读数会波动；","结论仍需复验。"])

    def test_siblings_cannot_include_a_preliminary_step_on_any_level(self):
        nodes=[{"id":str(i)} for i in range(4)]
        edges=[{"id":"e"+str(i),"from":a,"to":b,"type":"展开"} for i,(a,b) in enumerate([("0","1"),("1","2"),("1","3")])]
        notes={"patterns":{"k":[{"type":"总分","bindings":bindings("类别总起","分项","分项","分项")}]}}
        for depth in ("页内","分句","页间"):
            with self.assertRaisesRegex(ValueError,"同级并列"):
                typed_graph({},depth,"k",nodes,edges,[],notes,True)

    def test_processing_branches_join_and_list_items_keep_their_details(self):
        groups=bindings("流程总览","处理要点","处理要点","流程输出")
        check_instance("page","并行处理流程",groups,[("0","1"),("0","2"),("1","3"),("2","3")])
        with self.assertRaisesRegex(ValueError,"缺边"):
            check_instance("page","并行处理流程",groups,[("0","1"),("1","2"),("2","3")])
        rows=bindings("清单主题","要点名","释义","要点名","释义")
        edges=[("0","1"),("1","2"),("0","3"),("3","4")]
        check_instance("paragraph","要点清单",rows,edges)
        with self.assertRaisesRegex(ValueError,"只能归属"):
            check_instance("paragraph","要点清单",rows,edges+[("1","4")])
        check_instance("paragraph","要点清单",bindings("要点名","要点名"),[])

if __name__=="__main__":unittest.main()
