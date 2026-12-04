import hashlib
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from pptx import Presentation
from pptx.util import Inches
from logic_tree import validate
from tree_check import Check
from tree_demo import pdf_bytes, sample
from tree_projection import verify
from tree_visual import pictures

class VisualMembers(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base=Path(temp.name)
        (self.base/"paper.pdf").write_bytes(pdf_bytes())
        self.path=self.base/"plan.json"
        self.plan=sample("paper.pdf")
        self.page=self.plan["deck"]["pages"][2]
        self.comp=self.page["components"][0]
        self.pic=self.base/"figure.png"
        Image.new("RGB",(90,50),"white").save(self.pic)
        self.fig={"file":"figure.png","sha256":hashlib.sha256(self.pic.read_bytes()).hexdigest(),
                  "locator":"图1","purpose":"解释两条传递路线","parts":{
                    "upper":{"label":"上支","box":[0,0,1,.5]},"lower":{"label":"下支","box":[0,.5,1,.5]}}}
        self.plan["lexicon"]["figures"]["fig"]=self.fig
        self.comp["ui"].update(figure="fig",labels=["执行端读取任务队列","上支一次写入","下支两次写入"],
             bindings=[{"figure":"fig","part":p,"component":"c1","quote":q} for p,q in
                             (("upper","上支一次写入"),("lower","下支两次写入"))])
    def errors(self):
        report=validate(self.plan,self.path)
        return "\n".join(e["message"] for e in report["structure"]["errors"])
    def test_figures_checked_under_any_layout(self):
        self.assertFalse(self.errors())
        seen=[]
        def accept(x):
            seen.extend(t for t in x["checks"] if t["kind"]=="图文对应")
            return {"findings":[{"id":t["id"],"status":"成立","reason":"仅测试协议"} for t in x["checks"]]}
        validate(self.plan,self.path,with_llm=True,provider=accept)
        self.assertEqual(len(seen),1)
        self.assertEqual(Path(seen[0]["_image"]),self.pic)
        self.comp["ui"]["bindings"].pop()
        self.assertIn("缺少相邻",self.errors())
    def test_notes_and_wrong_crop_do_not_count(self):
        self.comp["ui"]["bindings"][0]["quote"]="只在讲稿里出现"
        self.page["speech"]="只在讲稿里出现"
        self.fig["parts"]["upper"]["box"]=[.9,0,.8,1]
        self.pic.write_bytes(b"changed")
        error=self.errors()
        for msg in ("屏显","定位框","SHA-256"):self.assertIn(msg,error)
    def test_caption_in_other_component_uses_explicit_region_link(self):
        from copy import deepcopy
        extra=deepcopy(self.comp);extra["id"]="cap";extra["ui"]={"kind":"正文","labels":["下支两次写入"]}
        self.page["components"].append(extra)
        self.comp["ui"]["bindings"][1]["component"]="cap"
        check=Check(self.plan,self.base);pictures(self.page,"test",check)
        self.assertFalse(check.issues,check.issues)
        self.comp["ui"]["panel"]=extra["ui"]["panel"]="两条路线"
        check=Check(self.plan,self.base);pictures(self.page,"test",check);self.assertFalse(check.issues)
    def test_table_and_bullets_have_same_logic(self):
        self.comp["parallel"]={"axis":"写入次数","columns":["写入次数"],"members":[
            {"id":"a","label":"中转","values":{"写入次数":"两次"},"figure":"fig"},
            {"id":"b","label":"直传","values":{"写入次数":"一次"}}]}
        self.comp["ui"].pop("figure")
        for kind in ("表格","要点","逻辑图"):
            self.comp["ui"]["kind"]=kind
            self.assertFalse(self.errors())
        self.comp["parallel"]["members"][0]["values"]={}
        self.assertIn("相同的列",self.errors())
    def test_peer_set_needs_no_causal_arrows(self):
        import copy
        self.page["components"].append(copy.deepcopy(self.comp))
        self.page["components"][1]["id"]="c2";self.page["components"][1]["ui"]={"kind":"要点","labels":["第二种执行方式"]}
        for c in self.page["components"]:c["position"]={"parallel":"组件"}
        self.page["headings"].append("执行方式")
        self.page["diamonds"]=[{"id":"parallel","pattern":"并列","axis":"执行方式","members":["c1","c2"],"edges":[]}]
        self.assertFalse(self.errors())
    def test_projected_neighbourhood(self):
        deck=Presentation(); layout=deck.slide_layouts[6]
        for _ in range(3):slide=deck.slides.add_slide(layout)
        slide.shapes.add_picture(str(self.pic),Inches(.3),Inches(1),Inches(2),Inches(1))
        note=slide.shapes.add_textbox(Inches(2.4),Inches(1),Inches(2),Inches(1))
        note.text="上支一次写入\n下支两次写入"
        dest=self.base/"projection.pptx";deck.save(dest)
        self.assertTrue(verify(self.plan,dest)["ok"])
        slide.shapes.add_picture(str(self.pic),Inches(6),Inches(2),Inches(2),Inches(1))
        deck.save(dest); self.assertFalse(verify(self.plan,dest)["ok"])
        pic2=slide.shapes[-1]._element;pic2.getparent().remove(pic2)
        note.left=Inches(7);deck.save(dest)
        self.assertFalse(verify(self.plan,dest)["ok"])
        note.left=Inches(2.4);note.text="上支一次写入";deck.save(dest)
        self.assertTrue(any("下支两次写入" in s for s in verify(self.plan,dest)["errors"]))

if __name__=="__main__":
    unittest.main()
