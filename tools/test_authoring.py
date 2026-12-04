"""Regression cases for the public authoring workflow, including deliberate reader-facing errors."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"logical-ppt/scripts"))
from branch_scope import factor_flow, reverse_methods
from draft import bounded,convert
from export_materials import build_text, speech_review
from example_scope import check as examples
from pptlogic import compile_program
from provenance import check as origins
from readability import analyze
from sentence_patterns import check as sentences, parts
from transition_screen import InputError, read, screens


class Authoring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan=read(ROOT/"examples/mapreduce/talk.json")
        cls.graph=compile_program(cls.plan)["content_graph"]
        cls.display=screens(cls.plan["pages"])

    def test_spoken_style_is_reviewed_in_handoff_and_respects_user_choice(self):
        text = "先看这个例子。机器人看得见物块。评分器拿到什么？先编码观测，再预测状态。"
        hits = speech_review([{"script": text}])
        self.assertEqual(len(hits), 3)
        self.assertTrue(all(line.startswith("- 第1页") for line in hits))
        plan = deepcopy(self.plan)
        plan["pages"][0]["script"] += "。" + text
        materials = build_text(plan, self.graph)
        self.assertIn("## 口播复读", materials["逐页制作提示.md"])
        self.assertIn(plan["pages"][0]["script"], materials["逐页口播.md"])
        self.assertNotIn("## 口播复读", materials["逐页口播.md"])
        plan.setdefault("design", {}).setdefault("requirements", []).append(
            {"id":"talk.style","request":"本次课程采用问答","value":"问答式课堂讲述"})
        prompts = build_text(plan, self.graph)["逐页制作提示.md"]
        self.assertIn("问答式课堂讲述", "\n".join(prompts))
        self.assertNotIn("## 口播复读", prompts)

    def test_same_plan_from_compact_and_full(self):
        for name in ("mapreduce","dijkstra"):
            t=read(ROOT/"examples"/name/"talk.json")
            compact=convert(t,True)
            self.assertEqual(convert(compact,False),t)
            self.assertEqual(compile_program(convert(compact,False)),compile_program(t))

    def test_bad_reference_and_short_diagnostics(self):
        d=convert(self.plan,True)
        d["transition_contract"]["edges"][0]["after"]={"$unit":"p999.b0"}
        with self.assertRaisesRegex(InputError,"DRAFT_REF"):convert(d,False)
        error=bounded(["SENTENCE_SLOT: p6","SENTENCE_SLOT: p8","EXAMPLE_LEAK: p4"],1)
        self.assertEqual(len(error),1)
        self.assertIn("同类2项",error[0])

    def test_control_message_is_not_payload(self):
        spec=deepcopy(self.plan["sentence_design"])
        row=next(r for r in spec["patterns"] if isinstance(r,dict) and r["unit"]=="b18")
        row["slots"]["payload"]="ptr_b"
        self.assertIn("SENTENCE_SLOT",str(sentences(self.plan["pages"],self.graph,spec,self.display)))
        row["slots"]["payload"]="ptr_a"
        row["slots"]["sender"],row["slots"]["receiver"]=row["slots"]["receiver"],row["slots"]["sender"]
        self.assertIn("SENTENCE_DIRECTION",str(sentences(self.plan["pages"],self.graph,spec,self.display)))

    def test_projection_and_speech_ambiguity(self):
        display=deepcopy(self.display); display["p06"]+=["函数把键传给运行库。"]
        pages=deepcopy(self.plan["pages"]);pages[10]["script"]+="该方法可以提升性能。"
        errors=sentences(pages,self.graph,self.plan["sentence_design"],display)
        self.assertIn("SENTENCE_REFERENT: p06.screen",str(errors))
        self.assertIn("SENTENCE_VAGUE: p11.s",str(errors))
        pages=deepcopy(self.plan["pages"]);pages[5]["blocks"][3]["anchor"]="函数"
        self.assertIn("SENTENCE_REFERENT: p06.b3",str(sentences(pages,self.graph,self.plan["sentence_design"],self.display)))

    def test_qualified_shorthand_uses_local_context(self):
        p={"id":"x","title":"比较候选边","blocks":[{"anchor":"入树边的总长"},{"anchor":"该长度取6"}],"script":""}
        g={"pages":{"x":{"role":"content"}}}
        s={"vocabulary":{"tree":{"forms":["入树边的总长"],"source":"问题一"},"path":{"forms":["路径长度"],"source":"问题二"},
                         "measure":{"forms":["取6"],"source":"算例"}},
           "families":[{"heads":["该长度"],"members":["tree","path"]}],
           "patterns":[{"page":"x","unit":"b1","kind":"definition","slots":{"term":"tree","property":"measure"},"context":["b0"]}]}
        self.assertEqual(sentences([p],g,s,screens([p])),[])
        p["blocks"][0]["anchor"]+="与路径长度"
        self.assertIn("SENTENCE_REFERENT",str(sentences([p],g,s,screens([p]))))

    def test_example_value_cannot_replace_method_concept(self):
        pp=deepcopy(self.plan["pages"]);p=pp[5]
        p["blocks"][2]["anchor"]=p["blocks"][2]["anchor"].replace("分区编号（如P）","P")
        self.assertIn("EXAMPLE_LEAK: p06.b2",str(examples(pp,self.plan["casebook"],self.display)))
        invalid=deepcopy(self.plan["casebook"]);del invalid[0]["gap"]
        self.assertIn("EXAMPLE_NEED",str(examples(self.plan["pages"],invalid,self.display)))

    def test_reversed_outline_and_sources(self):
        g=deepcopy(self.graph);g["sections"].reverse()
        self.assertIn("SECTION_PURPOSE",str(parts(g)))
        p=deepcopy(self.plan["pages"][5]);p["provenance"]["entries"][0].update(kind="external",url="invalid")
        self.assertIn("ORIGIN_EXTERNAL",str(origins(p)))
        del p["provenance"]["entries"][-1]
        self.assertIn("ORIGIN_COVERAGE",str(origins(p)))

    def test_source_priority_and_export(self):
        from provenance import PRIORITY, PRIORITY_TEXT, LABELS, lines, speech_sources
        materials=build_text(self.plan,self.graph)
        for doc in ("四问.md","逐页制作提示.md"):
            self.assertIn(PRIORITY_TEXT,"\n".join(materials[doc]))
        def page(kind,other):
            return {"id":"p","title":"路径长度","blocks":[{"anchor":"总长为六。"}],"script":"总长为六。",
                    "provenance":{"legend":LABELS[kind],"entries":[
                        {"kind":kind,"basis":"逐段求和","work":"课前笔记","locator":"第二段",
                         "url":"https://example.org/data","units":["title","b0","s0"],"alternatives":[other]}]}}
        for index,kind in enumerate(PRIORITY):
            for j,other in enumerate(PRIORITY):
                p=page(kind,other)
                self.assertEqual(not origins(p,"content"),index<=j)
                self.assertIn(LABELS[kind],lines(p)[0])
                self.assertIn(LABELS[kind],speech_sources(p)[0])
        note=page("user_note","paper")
        del note["provenance"]["entries"][0]["work"]
        self.assertIn("ORIGIN_NOTE",str(origins(note)))
        invalid=page("paper","webpage")
        self.assertIn("ORIGIN_PRIORITY",str(origins(invalid)))

    def test_missing_parent_and_unused_parent(self):
        t=deepcopy(self.plan)
        scope=t["branch_groups"]
        branch=next(v for group in scope.values() for v in group["branches"].values() if v["detail"][0]=="p12")
        branch.pop("challenge",None)
        result=reverse_methods(t["scope_inventory"],scope,t["argument_map"],self.graph,self.display)
        self.assertTrue(result)
        t["factor_names"]["新指标"]=["新指标"]
        errors=factor_flow(t["pages"],t["factor_names"],self.display)
        self.assertIn("FACTOR_UNUSED",str(errors))

    def test_geometry_collision_wrap_and_stale(self):
        base={"name":"n","text":"接收工作进程","box":[1,1,40,8],"ink":[1,1,40,8],"lines":[{"count":1,"last":"接收工作进程"}]}
        g={"sha256":"abc","width":100,"height":80,"slides":[{"number":1,"shapes":[base]}]}
        self.assertEqual(analyze(g,"abc",1)["status"],"passed")
        g["slides"][0]["shapes"].append({**base,"text":"发送工作进程"})
        self.assertEqual(analyze(g,"abc",1)["status"],"failed")
        g["slides"][0]["shapes"]=[{**base,"lines":[{"count":2,"last":"程"}]}]
        self.assertEqual(analyze(g,"abc",1)["status"],"needs_review")
        for suffix in ("理。",",3)"):
            g["slides"][0]["shapes"][0]["lines"]=[{"count":2,"last":suffix}]
            self.assertEqual(analyze(g,"abc",1)["status"],"needs_review")
        g["slides"][0]["shapes"][0]["ink"]=[88,20,20,10]
        self.assertIn("LAYOUT_CLIP",str(analyze(g,"abc",1)))
        with self.assertRaisesRegex(ValueError,"LAYOUT_STALE"):analyze(g,"wrong",1)

if __name__=="__main__":
    unittest.main(verbosity=2)
