"""Regression tests for evidence in actual OOXML parts, including misleading lookalikes."""
import base64
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from xml.sax.saxutils import escape
from zipfile import ZipFile
import zlib

import figure_evidence
from figure_evidence import verify


P = "http://schemas.openxmlformats.org/presentationml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS = f'xmlns:p="{P}" xmlns:a="{A}" xmlns:r="{R}"'


def relationships(*rows):
    return '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(
        f'<Relationship Id="{rid}" Type="{R}/{kind}" Target="{target}"/>' for rid,kind,target in rows) + "</Relationships>"


def xf(x,y,w,h,extra="",group=False):
    child = '<a:chOff x="0" y="0"/><a:chExt cx="1000" cy="1000"/>' if group else ""
    return f'<a:xfrm {extra}><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/>{child}</a:xfrm>'


def textbox(i,text,x,y,w,h,*,extra="",props="",placeholder="",omit_xf=False):
    location = "" if omit_xf else xf(x,y,w,h)
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{i}" name="Box {i}" {extra}/><p:cNvSpPr/><p:nvPr>{placeholder}</p:nvPr>'
            f'</p:nvSpPr><p:spPr>{location}<a:prstGeom prst="rect"/>{props}</p:spPr>'
            f'<p:txBody><a:p><a:r><a:t>{escape(text)}</a:t></a:r></a:p></p:txBody></p:sp>')


def group(contents,hidden=False):
    mark = 'hidden="1"' if hidden else ""
    return (f'<p:grpSp><p:nvGrpSpPr><p:cNvPr id="30" name="Stage group" {mark}/></p:nvGrpSpPr>'
            f'<p:grpSpPr>{xf(600,0,400,200,group=True)}</p:grpSpPr>{contents}</p:grpSp>')


def line(x,y,w,h,heads='<a:tailEnd type="triangle"/>',extra=""):
    return (f'<p:cxnSp><p:nvCxnSpPr><p:cNvPr id="15" name="Message"/><p:cNvCxnSpPr/></p:nvCxnSpPr>'
            f'<p:spPr>{xf(x,y,w,h,extra)}<a:prstGeom prst="line"/><a:ln>{heads}</a:ln></p:spPr></p:cxnSp>')


def picture(x=110,y=570,w=700,h=330,crop=""):
    return (f'<p:pic><p:nvPicPr><p:cNvPr id="5" name="Paper panel"/></p:nvPicPr>'
            f'<p:blipFill><a:blip r:embed="rPic"/>{crop}</p:blipFill><p:spPr>{xf(x,y,w,h)}</p:spPr></p:pic>')


def png():
    def chunk(name,data):
        return struct.pack(">I",len(data))+name+data+struct.pack(">I",zlib.crc32(name+data))
    header = struct.pack(">IIBBBBB",128,96,8,0,0,0,0)
    pixels = b"".join(b"\0"+bytes((x+y)%256 for x in range(128)) for y in range(96))
    return base64.b64decode("iVBORw0KGgo=")+chunk(b"IHDR",header)+chunk(b"IDAT",zlib.compress(pixels))+chunk(b"IEND",b"")


class VisualEvidence(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.manifest = self.folder/"visual.json"
        self.deck = self.folder/"talk.pptx"
        self.crop = png()
        self.pdf = b"%PDF-1.4\n% fixture; no PDF rendering is asserted\n"
        (self.folder/"figure.png").write_bytes(self.crop)
        (self.folder/"paper.pdf").write_bytes(self.pdf)
        self.figure = dict(kind="original",pdf="paper.pdf",pdf_sha256=hashlib.sha256(self.pdf).hexdigest(),
                           page=3,reference="Fig. 2",crop="figure.png",crop_sha256=hashlib.sha256(self.crop).hexdigest())
        self.diagram = {"kind":"flow","entities":["Mapper","Reducer"],
                        "edges":[{"from":"Mapper","to":"Reducer","label":"shuffle partition"}]}
        self.row = {"slide":2,"title":"Read a partition","stage":{"text":"Delivery","position":"top_right"},
                    "diagrams":[self.diagram],"figures":[self.figure]}
        self.title = textbox(2,self.row["title"],40,10,500,70,placeholder='<p:ph type="title"/>')
        self.stage = group(textbox(3,"Delivery",410,40,410,250))
        self.caption = textbox(6,"Source: Figure 2",70,925,300,45)
        self.nodes = textbox(10,"Mapper",60,360,190,100) + textbox(11,"Reducer",745,360,190,100)
        self.label = textbox(12,"shuffle partition",385,332,230,46)
        self.edge = line(250,410,495,0)

    def audit(self, *, stage=None, edge=None, pic=None, label=None, nodes=None,
              title=None, caption=None, hidden=False, media=None):
        if nodes is None:
            nodes = self.nodes
        if title is None:
            title = self.title
        if caption is None:
            caption = self.caption
        slide = "".join((title,self.stage if stage is None else stage,nodes,
                         self.edge if edge is None else edge,self.label if label is None else label,
                         picture() if pic is None else pic,caption))
        with ZipFile(self.deck,"w") as z:
            z.writestr("_rels/.rels",relationships(("doc","officeDocument","ppt/presentation.xml")))
            z.writestr("ppt/presentation.xml",
                       f'<p:presentation {NS}><p:sldIdLst><p:sldId id="660" r:id="r9"/>'
                       f'<p:sldId id="830" r:id="r4"/></p:sldIdLst><p:sldSz cx="1000" cy="1000"/></p:presentation>')
            z.writestr("ppt/_rels/presentation.xml.rels",relationships(("r4","slide","/ppt/slides/slide10.xml"),("r9","slide","slides/slide4.xml")))
            z.writestr("ppt/slides/slide4.xml",f'<p:sld {NS} show="0"><p:cSld><p:spTree/></p:cSld></p:sld>')
            show = "0" if hidden else "1"
            z.writestr("ppt/slides/slide10.xml",f'<p:sld {NS} show="{show}"><p:cSld><p:spTree>{slide}</p:spTree></p:cSld></p:sld>')
            z.writestr("ppt/slides/_rels/slide10.xml.rels",relationships(("rPic","image","../media/image7.png"),("rLayout","slideLayout","../slideLayouts/slideLayout3.xml")))
            template = textbox(42,"",40,10,500,70,placeholder='<p:ph type="title"/>')
            z.writestr("ppt/slideLayouts/slideLayout3.xml",f'<p:sldLayout {NS}><p:cSld><p:spTree>{template}</p:spTree></p:cSld></p:sldLayout>')
            z.writestr("ppt/media/image7.png",self.crop if media is None else media)
            z.writestr("ppt/notesSlides/notesSlide10.xml",f'<p:notes {NS}><a:t>Delivery</a:t></p:notes>')
        self.manifest.write_text(json.dumps({"pages":[self.row]}),encoding="utf8")
        return verify(self.manifest,self.deck)

    def test_visible_matrix_requires_matching_geometry(self):
        self.row["comparisons"]=[{"rows":[["A1","B1"],["A2","B2"]]}]
        def cells(xs):
            return self.nodes+"".join(textbox(101+i,t,x,y,120,40) for i,(t,x,y) in enumerate(
                zip(("A1","B1","A2","B2"),xs,(200,200,260,260))))
        self.assertTrue(self.audit(nodes=cells([50,350,50,350]))["passed"])
        self.assertFalse(self.audit(nodes=cells([50,350,350,50]))["passed"])

    def test_native_chart_checks_category_value_pairs(self):
        from xml.etree import ElementTree as ET
        spec={"series":"latency","points":[["A","4"],["B","8"]]}
        node=ET.fromstring(f'<p:graphicFrame {NS}><a:graphic><a:graphicData><c:chart xmlns:c="chart" r:id="rChart"/></a:graphicData></a:graphic></p:graphicFrame>')
        shape=figure_evidence.Shape(node,"1","Latency",(1,0,0,1,0,0),(0,0,.4,.5),[])
        with ZipFile(self.deck,"w") as z:
            z.writestr("ppt/slides/_rels/slide1.xml.rels",relationships(("rChart","chart","../charts/chart1.xml")))
            def seq(a,b):
                return f'<cache><pt idx="0"><v>{a}</v></pt><pt idx="1"><v>{b}</v></pt></cache>'
            z.writestr("ppt/charts/chart1.xml",f'<chart><ser><tx><v>latency</v></tx><cat>{seq("A","B")}</cat><val>{seq(4,8)}</val></ser></chart>')
        with ZipFile(self.deck) as z:
            self.assertTrue(figure_evidence.chart_series(spec,[shape],z,"ppt/slides/slide1.xml")[0])
            spec["points"].reverse()
            spec["points"][0][1]="4"
            self.assertFalse(figure_evidence.chart_series(spec,[shape],z,"ppt/slides/slide1.xml")[0])

    def test_real_geometry_and_slide_order(self):
        result = self.audit()
        self.assertTrue(result["passed"],result["errors"])
        self.assertEqual(result["checks"][-1]["detail"]["visible_area_fraction"],.231)
        self.assertEqual(result["checks"][-1]["detail"]["media"],"ppt/media/image7.png")
        self.assertEqual(self.audit(hidden=True)["status"],"failed")

    def test_inherits_title_and_ignores_body_title_impostor(self):
        inherited = textbox(2,self.row["title"],0,0,0,0,placeholder='<p:ph type="title"/>',omit_xf=True)
        self.assertTrue(self.audit(title=inherited)["passed"])
        false_title = self.title.replace(self.row["title"],"Different title")+textbox(19,self.row["title"],50,250,500,50)
        self.assertIn("'Read a partition' absent",str(self.audit(title=false_title)["errors"]))

    def test_stage_position_only_on_request_and_hidden_objects(self):
        bottom = textbox(3,"Delivery",20,850,150,60)
        self.assertIn("stage.top_right",str(self.audit(stage=bottom)["errors"]))
        del self.row["stage"]["position"]
        self.assertTrue(self.audit(stage=bottom)["passed"])
        hidden = group(textbox(3,"Delivery",410,40,410,250),hidden=True)
        self.assertIn("Delivery",str(self.audit(stage=hidden)["errors"]))
        covered = bottom + textbox(22,"",10,830,200,100,props='<a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill>')
        self.assertIn("Delivery",str(self.audit(stage=covered)["errors"]))

    def test_source_integrity_size_and_visibility(self):
        fill = '<a:blipFill><a:blip r:embed="rPic"/><a:stretch><a:fillRect/></a:stretch></a:blipFill>'
        self.assertTrue(self.audit(pic=textbox(5,"",110,570,700,330,props=fill))["passed"])
        for case,expected in [
            ({"media":b"different content"},"no displayed picture matches"),
            ({"pic":picture(110,570,30,30)},"projected area"),
            ({"pic":picture(crop='<a:srcRect l="8000"/>')},"crops the verified image"),
            ({"pic":picture(-290,570,700,330)},"partly off slide"),
            ({"caption":self.caption.replace("Figure 2","Figure 21")},"citation was not located"),
        ]:
            with self.subTest(expected=expected):
                self.assertIn(expected,str(self.audit(**case)["errors"]))
        self.figure["min_area_fraction"] = .3
        self.assertIn("required 30.0%",str(self.audit()["errors"]))
        self.figure["min_area_fraction"] = .22
        self.assertTrue(self.audit()["passed"])
        (self.folder/"paper.pdf").write_bytes(self.pdf+b"updated")
        self.assertIn("PDF SHA256 differs",str(self.audit()["errors"]))

    def test_distinguishes_arrows_from_lines_and_mentions(self):
        for case in [
            {"edge":""}, {"edge":line(250,410,495,0,'<a:headEnd type="triangle"/>')},
            {"edge":line(250,410,495,0,'<a:noFill/><a:tailEnd type="triangle"/>')},
            {"edge":line(250,410,495,0,"")}, {"edge":line(260,700,495,0)},
            {"label":textbox(12,"shuffle partition",385,840,230,50)},
            {"nodes":textbox(10,"Mapper",60,360,190,100)+textbox(11,"Reducer",745,360,190,100,extra='hidden="1"')},
        ]:
            with self.subTest(case=case):
                self.assertFalse(self.audit(**case)["passed"])
        self.diagram["kind"] = "graph"
        self.assertTrue(self.audit(edge=line(250,410,495,0,""))["passed"])

    def test_sequence_lane_and_source_grounded_redraw(self):
        self.diagram["kind"] = "sequence"
        self.row["figures"] = [dict(kind="redraw",pdf="paper.pdf",pdf_sha256=self.figure["pdf_sha256"],page=3,
                                    reference="Section 2",reason="The algorithm is specified in prose.")]
        cases = dict(nodes=textbox(10,"Mapper",60,170,160,60)+textbox(11,"Reducer",760,170,160,60),
                     edge=line(140,410,700,0),pic="",caption=textbox(6,"Redrawn from Section 2",50,920,600,50))
        result = self.audit(**cases)
        self.assertTrue(result["passed"],result["errors"])
        self.row["diagrams"] = []
        self.assertIn("needs a verified editable diagram",str(self.audit(**cases)["errors"]))

    def test_empty_or_missing_sources_are_unassessed(self):
        (self.folder/"figure.png").unlink()
        result = self.audit()
        self.assertEqual(result["status"],"unassessed")
        self.assertIn("reviewed crop unavailable",str(result["errors"]))
        self.manifest.write_text('{"pages":[]}',encoding="utf8")
        self.assertEqual(verify(self.manifest,self.deck)["status"],"unassessed")

    def test_single_arrow_cannot_cover_two_different_messages(self):
        edge = self.diagram["edges"][0]
        self.diagram["edges"].append({**edge,"label":"partition address"})
        label = self.label + textbox(19,"partition address",385,425,230,46)
        self.assertIn("partition address",str(self.audit(label=label)["errors"]))

    def test_cli_returns_distinct_statuses_and_preserves_evidence(self):
        receipt = self.folder/"receipt.json"
        command = [sys.executable,"-B",figure_evidence.__file__,"--manifest",str(self.manifest),
                   "--pptx",str(self.deck),"--receipt",str(receipt)]
        for code,params in [(0,{}),(1,{"edge":""})]:
            self.audit(**params)
            self.assertEqual(subprocess.run(command,capture_output=True).returncode,code)
            self.assertEqual(json.loads(receipt.read_text(encoding="utf8"))["passed"],code==0)
        original = self.manifest.read_bytes()
        self.assertEqual(subprocess.run(command[:-1]+[str(self.manifest)],capture_output=True).returncode,2)
        self.assertEqual(self.manifest.read_bytes(),original)
        self.manifest.write_text('{"pages":[]}',encoding="utf8")
        self.assertEqual(subprocess.run(command,capture_output=True).returncode,2)


if __name__ == "__main__":
    unittest.main()
