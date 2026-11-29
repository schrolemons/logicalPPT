from copy import deepcopy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from content_graph import compile_graph,graph_screen,read_graph,_native_edges
from transition_screen import InputError

def tiny():
    texts=[("s","说明",["观测课"]),("o","总目录",["测量"]),
           ("a","测量",["样本单位"]),("m","样本单位",["样本A","样本B","共同判断"]),("c","结论",["汇总"])]
    pages=[dict(id=pid,title=t,blocks=[{"anchor":a} for a in blocks],questions=["Q1"]) for pid,t,blocks in texts]
    native={"mode":"full","overview":"o","sections":[{"id":"obs","title":"测量","agenda":"a","items":[{"label":"样本单位","page":"m"}]}],
        "pages":{"s":{"role":"cover"},"o":{"role":"overview"},"a":{"role":"agenda","section":"obs","subtitle":"测量"},
            "m":{"role":"content","section":"obs","subtitle":"样本单位","edges":[
            {"from":"b1","to":"b3","relation":"支持"},{"from":"b2","to":"b3","relation":"支持"}]},"c":{"role":"conclusion"}}}
    return dict(pages=pages,content_graph=native)

class GraphTests(unittest.TestCase):
    def test_native_two_inputs_one_result(self):
        plan=tiny()
        graph=compile_graph(plan)
        screen=graph_screen(plan,graph)
        facts,err=read_graph(graph,screen_json=screen)
        self.assertEqual(err,[])
        self.assertCountEqual(facts["edge"],[("m","b1","b3"),("m","b2","b3")])
        self.assertIn(("obs","a"),facts["member"])
        mutated=deepcopy(screen)
        link=mutated["pages"][3]["content"]["edges"][1]
        link["from"],link["to"]=link["to"],link["from"]
        actual,err=read_graph(graph,screen_json=mutated)
        self.assertTrue(any(x["code"]=="EDGE" and x["status"]=="failed" for x in err))
        self.assertIn(("m","b3","b2"),actual["edge"])
        self.assertNotIn(("m","b2","b3"),actual["edge"])
    def test_unobserved_edge_and_silent_renaming(self):
        plan=tiny()
        graph=compile_graph(plan)
        screen=graph_screen(plan,graph)
        del screen["pages"][3]["content"]
        screen["pages"][1]["blocks"][0]["anchor"]="不同章名"
        _,err=read_graph(graph,screen_json=screen)
        self.assertIn(("EDGE","inconclusive"),[(x["code"],x["status"]) for x in err])
        self.assertIn(("OVERVIEW","failed"),[(x["code"],x["status"]) for x in err])

    def test_relocated_block_on_json_screen(self):
        talk=tiny()
        graph=compile_graph(talk)
        screen=graph_screen(talk,graph)
        blocks=screen["pages"][3]["blocks"]
        blocks[0],blocks[1]=blocks[1],blocks[0]
        facts,issues=read_graph(graph,screen_json=screen)
        self.assertEqual({x["path"] for x in issues if x["code"]=="NODE"},{"m.b1","m.b2"})
        self.assertNotIn(("m","b1","b3"),facts["edge"])

    def test_native_named_shapes_bind_their_own_labels(self):
        talk={"pages":[tiny()["pages"][3]],"content_graph":{"mode":"excerpt"}}
        graph=compile_graph(talk)
        def shape(index,name,label):
            return (f'<sp><nvSpPr><cNvPr id="{index}" name="{name}"/></nvSpPr>'
                    f'<txBody><p><r><t>{label}</t></r></p></txBody></sp>')
        with TemporaryDirectory() as tmp:
            for labels,bad in [(["样本A","样本B","共同判断"],set()),
                               (["样本B","样本A","共同判断"],{"m.b1","m.b2"})]:
                boxes=[shape(1,"title","样本单位")]
                boxes.extend(shape(i+2,f"pptlogic.node.b{i+1}",label) for i,label in enumerate(labels))
                out=Path(tmp)/"display.pptx"
                with ZipFile(out,"w") as z:
                    z.writestr("ppt/presentation.xml",'<presentation xmlns:r="r"><sldIdLst><sldId r:id="r1"/></sldIdLst></presentation>')
                    z.writestr("ppt/_rels/presentation.xml.rels",'<Relationships><Relationship Id="r1" Target="slides/slide1.xml"/></Relationships>')
                    z.writestr("ppt/slides/slide1.xml",'<sld><cSld><spTree>'+"".join(boxes)+'</spTree></cSld></sld>')
                _,issues=read_graph(graph,pptx=out)
                self.assertEqual({x["path"] for x in issues if x["code"]=="NODE"},bad)
    def test_misordered_chapter_and_dangling_target(self):
        plan=tiny()
        plan["content_graph"]["sections"][0]["agenda"]="c"
        with self.assertRaises(InputError):compile_graph(plan)
        plan=tiny()
        plan["content_graph"]["pages"]["m"]["edges"][0]["to"]="absent"
        with self.assertRaises(InputError):compile_graph(plan)

    def test_powerpoint_arrow_depends_on_displayed_tip_and_direction(self):
        nodes="".join(f'<sp><nvSpPr><cNvPr id="{i}" name="pptlogic.node.{n}"/></nvSpPr></sp>' for i,n in enumerate(("a","c"),1))
        def extract(tip):
            connector=f'<cxnSp><nvCxnSpPr><cNvPr id="3" name="pptlogic.edge.支持"/><cNvCxnSpPr><stCxn id="1"/><endCxn id="2"/></cNvCxnSpPr></nvCxnSpPr><spPr><ln>{tip}</ln></spPr></cxnSp>'
            with TemporaryDirectory() as tmp:
                out=Path(tmp)/"fixture.pptx"
                with ZipFile(out,"w") as z:
                    z.writestr("ppt/presentation.xml",'<presentation xmlns:r="r"><sldIdLst><sldId r:id="r1"/></sldIdLst></presentation>')
                    z.writestr("ppt/_rels/presentation.xml.rels",'<Relationships><Relationship Id="r1" Target="slides/slide1.xml"/></Relationships>')
                    z.writestr("ppt/slides/slide1.xml",f'<sld><cSld><spTree>{nodes}{connector}</spTree></cSld></sld>')
                return _native_edges(out,["p"])["p"][1]
        self.assertEqual(extract('<tailEnd type="triangle"/>'),{("a","c","支持")})
        self.assertEqual(extract('<headEnd type="triangle"/>'),{("c","a","支持")})
        self.assertEqual(extract('<tailEnd type="none"/>'),set())
        self.assertEqual(extract('<noFill/><tailEnd type="triangle"/>'),set())

if __name__=="__main__":unittest.main()
