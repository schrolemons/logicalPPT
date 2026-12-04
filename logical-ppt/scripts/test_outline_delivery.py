import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from copy import deepcopy
from figure_assets import page_assets
from outline_delivery import full_issues,manifest
from canvas_model import compile_model,text_of
from tree_demo import sample
from tree_check import Check
from tree_visual import pictures
import hashlib,base64

class Outline(unittest.TestCase):
    def test_full_and_selected_relations(self):
        plan=sample("demo.pdf")
        self.assertTrue(full_issues(plan,delivery=True))
        plan["documentScope"]="full"
        self.assertEqual(len(full_issues(plan)),3)
        for page,t in zip(plan["deck"]["pages"],["cover","agenda","conclusion"]):page["pageType"]=t
        self.assertEqual(full_issues(plan),[])
        p=plan["deck"]["pages"][1]
        p["components"][0]["diamonds"][0]["draw"]=True
        m=manifest(plan)
        self.assertEqual([r["id"] for r in m["pages"]],[r["id"] for r in plan["deck"]["pages"]])
        self.assertEqual(len(m["drawRelations"]),1)
        self.assertEqual(m["pages"][1]["speakerNotes"],p["speech"])
        self.assertEqual(len(m["pages"][1]["components"]),len(p["components"]))

    def test_added_asset_links_to_two_components_without_a_shared_panel(self):
        plan=sample("demo.pdf")
        page=plan["deck"]["pages"][1]
        comps=page["components"];fid="fig";first=comps[0];second=deepcopy(first);second["id"]="caption";second["ui"]["labels"]=["另一项读数"];comps.append(second)
        png=base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+tmX8AAAAASUVORK5CYII=")
        plan["lexicon"]["figures"][fid]={"file":"test.png","locator":"图1","sha256":hashlib.sha256(png).hexdigest(),"purpose":"对照","parts":{"r":{"label":"读数","box":[0,0,1,1]}}}
        usage={"figure":fid,"bindings":[{"component":c["id"],"part":"r","quote":c["ui"]["labels"][0]} for c in [first,second]]}
        page["figureAssets"]=[usage]
        model=compile_model(plan)
        assets=model["figureAssets"][page["id"]]
        self.assertEqual(len(assets),1)
        self.assertEqual(assets[0]["file"],"test.png")
        self.assertEqual(assets[0]["sha256"],plan["lexicon"]["figures"][fid]["sha256"])
        self.assertEqual([t["component"] for t in assets[0]["regions"][0]["targets"]],[first["id"],second["id"]])
        self.assertFalse(any(n.get("figure") for layer in model["levels"].values() for n in layer["nodes"]))
        with TemporaryDirectory() as tmp:
            root=Path(tmp);(root/"test.png").write_bytes(png)
            check=Check(plan,root);pictures(page,"p",check);self.assertFalse(check.issues,check.issues)
            usage["bindings"][0]["quote"]="未曾显示的文字"
            check=Check(plan,root);pictures(page,"p",check);self.assertTrue(check.issues)

    def test_rendered_slide_accepts_text_reflow_and_rejects_added_or_missing_content(self):
        from pptx import Presentation
        from pptx.util import Inches
        from tree_projection import verify
        plan=sample("demo.pdf")
        plan["documentScope"]="full"
        page={"title":"阶段总览","headings":["两条路径"],"components":[{"ui":{"labels":["按键分组","传输结果"]}}]}
        plan["deck"]["pages"]=[page]
        with TemporaryDirectory() as temp:
            target=Path(temp)/"check.pptx"
            deck=Presentation()
            slide=deck.slides.add_slide(deck.slide_layouts[6])
            def add(body,y):
                box=slide.shapes.add_textbox(Inches(1), Inches(y), Inches(5), Inches(.4))
                box.text=body
                return box
            add("两条路径",1)
            body=add("按键分组\n传输结果",2)
            add("阶段",3)
            add("总览",4)
            deck.save(target)
            self.assertTrue(verify(plan,target)["ok"])
            body.text="按键分组"
            add("另加结论",5)
            add("按键分组",6)
            deck.save(target)
            result=verify(plan,target)
            self.assertFalse(result["ok"])
            for issue in ["缺少已登记文字「传输结果」","多出或改写了屏显文字「另加结论」","多出或改写了屏显文字「按键分组」"]:
                self.assertIn(issue," ".join(result["errors"]))

if __name__=="__main__":unittest.main()
