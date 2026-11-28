"""Independent synthetic controls for authored bridges, projected witnesses and legacy review."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

from transition_contract import replay
from transition_screen import InputError, pptx_lines, read, screens
from test_release import packages
from verify_transitions import audit

ROOT = Path(__file__).resolve().parents[1]


def plan_for(lines, edge_records, *, contexts=None):
    ids = [f"p{i+1}" for i in range(len(lines))]
    pages = [{"id": key, "title": text[0], "blocks": [{"anchor": s} for s in text[1:]]}
             for key, text in zip(ids, lines)]
    rows = {key: dict(role="other", object=None, metric=None, denominator=None, stage=None) for key in ids}
    for pid, fields in (contexts or {}).items():
        rows[pid].update(fields)
    edges = [dict(edge, **{"from": a, "to": b}) for edge, a, b in zip(edge_records, ids, ids[1:])]
    return dict(pages=pages, transition_contract=dict(version=1, contexts=rows, edges=edges))


def failures(doc, projected=None):
    return [s for row in replay(doc, projected) for s in row["errors"]]


def edge(kind, before, after, **values):
    return dict(kind=kind, before=before, after=after, **values)


class NewWork(unittest.TestCase):
    def setUp(self):
        self.direct = read(ROOT/"examples/transition-minimal.json")
        self.compare = read(ROOT/"examples/same-stats.json")

    def test_inputs_and_controls(self):
        for name in ("transition-minimal", "same-stats", "primes"):
            self.assertEqual(failures(read(ROOT/"examples"/(name+".json"))), [])
        for key, value in (("version", True), ("edges", []), ("contexts", {})):
            d = deepcopy(self.direct)
            d["transition_contract"][key] = value
            with self.assertRaises(InputError):
                replay(d)
        d = deepcopy(self.direct)
        d["transition_contract"]["edges"] *= 2
        with self.assertRaises(InputError):
            replay(d)

    def test_constant_invented_scope_and_all_null(self):
        d = deepcopy(self.direct)
        for row in d["transition_contract"]["contexts"].values():
            row["object"] = "从未显示过的对象"
        with self.assertRaisesRegex(InputError, "not on screen"):
            replay(d)
        for row in self.direct["transition_contract"]["contexts"].values():
            row.update(role="other", object=None, metric=None, stage=None, denominator=None)
        with self.assertRaisesRegex(InputError, "study object"):
            replay(self.direct)
        d = read(ROOT/"examples/transition-minimal.json")
        d["transition_contract"]["contexts"]["b"].update(metric=None)
        with self.assertRaisesRegex(InputError, "result needs"):
            replay(d)

    def test_discrimination_needs_two_different_predictions(self):
        e = self.compare["transition_contract"]["edges"][-1]
        e["test"]["branches"][1] = e["test"]["branches"][0]
        self.assertTrue(any("DISCRIMINATION" in x for x in failures(self.compare)))

    def test_unrelated_but_individually_true_quotes(self):
        e = self.compare["transition_contract"]["edges"][-1]
        previous = self.compare["pages"][-2]
        previous["blocks"].append({"anchor": "排版所用纸张是白色。"})
        e["before"] = "排版所用纸张是白色。"
        self.assertTrue(any("BRIDGE_FOCUS" in x for x in failures(self.compare)))
        # A later slide may first articulate the actual question if it names the same pending object.
        e["before"] = "散点图"
        previous["blocks"] = [block for block in previous["blocks"] if block["anchor"] != e["gap"]]
        previous["blocks"].append({"anchor": "散点图已有了一个新形状。"})
        self.compare["pages"][-1]["blocks"].append({"anchor": e["gap"]})
        self.assertEqual(failures(self.compare), [])

    def test_decision_in_notes_or_spread_over_unrelated_columns(self):
        e = self.compare["transition_contract"]["edges"][-1]
        shown = screens(self.compare["pages"])
        line = e["test"]["branches"][0]["cue"]
        shown["p4"].remove(line)
        shown["p4"].extend([line[:4], line[4:]])
        self.assertTrue(any("BRIDGE_DECISION" in x for x in failures(self.compare, shown)))

    def test_focus_renaming_requires_an_on_screen_mapping(self):
        e = self.compare["transition_contract"]["edges"][-1]
        mapping = "这里把散点图简称为点云图。"
        e["focus"] = {"from":"散点图", "to":"点云图", "map":mapping}
        self.compare["pages"][-1]["blocks"].append({"anchor":"用统计精度与图形差异判读点云图。"})
        self.assertTrue(any("BRIDGE_FOCUS" in x for x in failures(self.compare)))
        self.compare["pages"][-1]["blocks"].append({"anchor":mapping})
        self.assertEqual(failures(self.compare), [])

    def test_release_fails_when_only_a_hidden_shape_contains_the_bridge(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            plan = read(ROOT/"examples/primes.json")
            for page in plan["pages"]:
                page["script"] = page["claim"]
            plan_path = folder/"talk.json"
            plan_path.write_text(json.dumps(plan), encoding="utf8")
            original, docx = packages(folder, plan)
            slide_path = "ppt/slides/slide4.xml"
            secret = plan["transition_contract"]["edges"][-1]["test"]["branches"][0]["cue"]
            masked = folder/"hidden.pptx"
            with ZipFile(original) as src, ZipFile(masked,"w") as dst:
                for part in src.namelist():
                    data = src.read(part)
                    if part == slide_path:
                        all_text = "".join(ET.fromstring(data).itertext())
                        data = ("<sld><cSld><spTree><sp><p><t>"+escape(all_text.replace(secret,""))+
                                "</t></p></sp><sp><nvSpPr><cNvPr hidden='1'/></nvSpPr><p><t>"+
                                escape(secret)+"</t></p></sp></spTree></cSld></sld>").encode()
                    dst.writestr(part, data)
            receipt = folder/"receipt.json"
            r = subprocess.run([sys.executable,"-B",str(ROOT/"scripts/verify_run.py"),str(plan_path),
                                "--pptx",str(masked),"--docx",str(docx),"--receipt",str(receipt)],capture_output=True)
            stages = {s["name"]:s for s in read(receipt)["stages"]}
            self.assertEqual(r.returncode,1)
            self.assertEqual(stages["转场底稿屏显"]["status"],"passed")
            self.assertEqual(stages["实际投影"]["status"],"failed")
            self.assertEqual(stages["双稿同步"]["status"],"passed")
            self.assertTrue(any("BRIDGE_DECISION" in x for x in stages["转场成品屏显"]["errors"]))

    def test_scope_change_and_why(self):
        for axis in ("object", "metric", "denominator", "stage"):
            a, b, cue = "甲类", "乙类", "为确定取样范围，改由甲类观察乙类。"
            e = edge("sequence", "记录样本值", "读取样本值", link=dict(product="样本值", action="记录样本值", use="读取样本值"))
            d = plan_for([[a,"记录样本值"], [b,"读取样本值",cue]], [e],
                         contexts={"p1":{axis:a}, "p2":{axis:b}})
            self.assertTrue(any("BRIDGE_CHANGE" in x for x in failures(d)))
            c = {"cue":cue, "why":"为确定取样范围"}
            d["transition_contract"]["edges"][0]["changes"] = {axis:c}
            self.assertEqual(failures(d), [])
            c["why"] = b
            self.assertTrue(any("BRIDGE_CHANGE" in x for x in failures(d)))

    def test_reset_and_same_measure_direct_reading(self):
        self.assertEqual(failures(self.direct), [])
        rows = self.direct["transition_contract"]["contexts"]
        times = [("a", 2, "第二次窗口开放"), ("b", 1, "第一次窗口开放")]
        for page, (pid, order, text) in zip(self.direct["pages"], times):
            rows[pid]["clock"] = dict(track="窗口开放次序", order=order, anchor=text)
            page["blocks"].append({"anchor":text})
        self.assertTrue(any("TIMELINE" in x for x in failures(self.direct)))
        e = self.direct["transition_contract"]["edges"][0]
        e["timeline"] = dict(mode="static", basis="中位等待时间", reading=e["after"])
        self.assertTrue(any("TIMELINE" in x for x in failures(self.direct)))
        reset = "本页从第一次窗口开放读起，再看第二次窗口开放。"
        self.direct["pages"][1]["blocks"].append({"anchor":reset})
        e["timeline"] = dict(mode="reset", reset=reset, baseline="第一次窗口开放", endpoint="第二次窗口开放")
        self.assertEqual(failures(self.direct), [])

    def test_navigation_parallel_expansion(self):
        configurations = [
            ([["站点索引","南站","北站"], ["南站","本页列车"]],
             edge("navigation","站点索引","南站",link=dict(menu="from", items=["南站","北站"], selected="南站")),
             {"p1":{"role":"navigation"}}, "selected","西站","NAVIGATION"),
            ([["南站的等候时长"],["北站的等候时长"]],
             edge("parallel","南站","北站",link=dict(axis="等候时长",first="南站",second="北站")),
             {}, "second","南站","PARALLEL"),
            ([["全程包括出发段和返程段。"],["返程段的安排"]],
             edge("expansion","全程","返程段",link=dict(direction="narrow",whole="全程",part="返程段",cue="全程包括出发段和返程段。")),
             {}, "cue","备注才写到的包含关系","SCOPE")]
        for lines, e, ctx, key, bad, code in configurations:
            with self.subTest(code=code):
                d=plan_for(lines,[e],contexts=ctx)
                self.assertEqual(failures(d), [])
                d["transition_contract"]["edges"][0]["link"][key] = bad
                self.assertTrue(any(code in x for x in failures(d)))

    def test_return_to_identified_page(self):
        first = edge("sequence","写下报价","核对报价",link=dict(product="报价",action="写下报价",use="核对报价"))
        cue = "回看首轮报价，送达晚一天说明当时少算了时间。"
        last = edge("return","送达晚一天",cue,link=dict(target="p1",prior="首轮报价",addition="送达晚一天",cue=cue))
        d = plan_for([["首轮报价","写下报价"],["核对报价","送达晚一天"],[cue]],[first,last],
                     contexts={"p1":{"object":"报价"},"p2":{"object":"报价"},
                               "p3":{"role":"discussion","object":"报价","revisits":"p1"}})
        self.assertEqual(failures(d), [])
        last = d["transition_contract"]["edges"][-1]
        last["link"]["target"] = "p2"
        self.assertTrue(any("RETURN" in x for x in failures(d)))
        last.update(kind="sequence",link=dict(product="送达",action=last["before"],use=cue))
        self.assertTrue(any("RETURN" in x for x in failures(d)))

    def test_pptx_paragraphs_hide_metadata_and_offscreen(self):
        with TemporaryDirectory() as temp:
            path=Path(temp)/"a.pptx"
            with ZipFile(path,"w") as z:
                z.writestr("ppt/presentation.xml", '<p xmlns:r="r"><sldSz cx="100" cy="100"/><sldId r:id="x"/></p>')
                z.writestr("ppt/_rels/presentation.xml.rels", '<r><rel Id="x" Target="slides/s.xml"/></r>')
                z.writestr("ppt/slides/s.xml", '<sld><cSld><spTree><sp><p><t>前</t><t>半</t></p><p><t>后半</t></p></sp>'
                    '<sp><nvSpPr><cNvPr hidden="1"/></nvSpPr><p><t>隐藏</t></p></sp><sp><spPr><xfrm>'
                    '<off x="200" y="0"/><ext cx="20" cy="20"/></xfrm></spPr><p><t>移出画布</t></p></sp>'
                    '</spTree></cSld><extLst><t>作者说明</t></extLst></sld>')
            self.assertEqual(pptx_lines(path), [["前半","后半"]])


class Legacy(unittest.TestCase):
    def setUp(self):
        self.s = {"p1":["样本甲占三份。"], "p2":["乙样本有五份。"]}
        self.obs = {"contexts":{"p1":{"denominator":{"value":"3","quote":"三份"}},
                                "p2":{"denominator":{"value":"5","quote":"五份"}}}}
        self.review = {"edges":[{"from":"p1","to":"p2","kind":"sequence","checks":[{
            "dimension":"denominator","verdict":"gap","reason":"下一页换了记录范围，没有交代来源。",
            "anchors":[{"page":"p1","quote":"三份"},{"page":"p2","quote":"五份"}]}]}]}

    def test_machine_and_reader_do_not_fabricate_each_other(self):
        alone=audit(self.s, {}, self.obs)
        with_review=audit(self.s, self.review, self.obs)
        self.assertIsNone(alone["passed"])
        self.assertEqual(alone["automatic_observations"],with_review["automatic_observations"])
        self.assertEqual(alone["review_counts"],{"unassessed":7})
        self.assertEqual(with_review["independent_review"][0]["status"],"reviewed_gap")
        self.assertEqual(audit(self.s, self.review)["automatic_observations"][0]["axes"]["denominator"]["status"],"unassessed")

    def test_wrong_endpoint_and_fabricated_quote_fail(self):
        with self.assertRaises(InputError):
            audit(self.s, self.review, display={"p1":["三份"],"p2":["此页没有对应字"]})
        self.review["edges"][0]["checks"][0]["anchors"].pop()
        with self.assertRaises(InputError):
            audit(self.s, self.review)

    def test_author_release_cannot_use_unassessed_receipt(self):
        with TemporaryDirectory() as temp:
            folder=Path(temp)
            doc=read(ROOT/"examples/transition-minimal.json")
            del doc["transition_contract"]
            path=folder/"legacy.json"; path.write_text(json.dumps(doc),encoding="utf8")
            receipt=folder/"receipt.json"
            r=subprocess.run([sys.executable,"-B",str(ROOT/"scripts/verify_run.py"),str(path),"--receipt",str(receipt)],
                             capture_output=True)
            self.assertEqual(r.returncode,1)
            self.assertFalse(read(receipt)["passed"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
