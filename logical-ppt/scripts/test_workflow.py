"""Regression tests for the normal macro-workflow entry point."""
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import workflow as wf


def fill(value):
    if isinstance(value,dict):
        return {key: fill(item) for key,item in value.items()}
    if isinstance(value,list):
        return [fill(item) for item in value]
    return "论文§1，给出节选的具体依据"

def storyboard(pdf):
    data=wf.template()
    data["资料收集"]["原论文PDF"]=pdf
    data["论文解构"]=fill(data["论文解构"])
    method=data["论文解构"][wf.METHOD]
    method["哪些技术挑战"][0].update({"编号":"c1","屏显短语":"预测候选轨迹"})
    method["系统中的关键组件"][0]["组件名"]="编码器"
    data["论文解构"][wf.EXPERIMENT]["实验"][0]["名称"]="规划实验"
    method["系统中的关键组件"][0]["挑战编号"]=["c1"]

    pack=data["PPT排布"]
    pack["最小满足词库"]={
        "词元":{"system":"世界模型","predict":"预测","trajectory":"候选轨迹",
              "rank":"比较","target":"目标","model":"编码器","extract":"提取","feature":"图像特征"},
        "图片":{"f1":{"依据":"论文图1","取图范围":"训练架构"}},
    }
    pack["句子逻辑范式"]=["动作"]
    for index, section in enumerate(("总览",*wf.SECTIONS),1):
        items=[{"编号":"b1","类型":"导航","屏显":"世界模型的研究结构"}]
        page={
            "编号":f"p{index}","栏目":section,"标题":"世界模型",
            "作用":"说明世界模型的论证环节","依据":"论文§1","口播":"说明论文在这个部分的内容。",
            "组件":items,"组件间":[],
        }
        if section==wf.EXPERIMENT:
            items[0]["屏显"]="世界模型的规划实验"
        if section==wf.METHOD:
            items[0]={
                "编号":"b1","类型":"段落",
                "句子":[
                    {"编号":"s1","文本":"世界模型预测候选轨迹。","范式":"动作","成分":["system","predict","trajectory"]},
                    {"编号":"s2","文本":"编码器比较候选轨迹。","范式":"动作","成分":["model","rank","trajectory"]},
                ],
                "句间":[{"从":"s1","到":"s2","关系":"推演",
                        "词元":{"前操作":"predict","后操作":"rank","交出":"trajectory"},
                        "依据":"世界模型输出的轨迹用于后续排序。"}],
            }
            items.append({"编号":"b2","类型":"原图","屏显":"世界模型的候选轨迹与目标","图片编号":"f1"})
            page["组件间"]=[{"从":"b1","到":"b2","关系":"总分",
                           "词元":{"整体":"system","子项":"target"},
                           "依据":"原图说明如何按目标确定轨迹分数。","画法":"在图上框选目标比较步骤。"}]
            page["红色重点"]=["预测候选轨迹"]
        pack["页"].append(page)
        if index>1:
            pack["页间"].append({
                "从":f"p{index-1}","到":f"p{index}","关系":"定位",
                "词元":{"对应名称":"system"},"依据":"主题定位测试用。",
            })
    return data

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder=Path(self.temp.name)
        (self.folder/"paper.pdf").write_bytes(b"%PDF-1.5\n%%EOF")
        self.draft=storyboard("paper.pdf")

    def audit(self):
        check=wf.Audit()
        check.decomposition(self.draft,self.folder)
        check.layout(self.draft)
        return "\n".join(check.errors)

    def test_handoff(self):
        data=self.folder/"draft.json"
        data.write_text(json.dumps(self.draft,ensure_ascii=False),encoding="utf8")
        dest=self.folder/"brief.md"
        with patch("sys.argv",["workflow.py","handoff",str(data),str(dest)]),redirect_stdout(StringIO()):
            self.assertEqual(wf.main(),0)
        text=dest.read_text("utf8")
        self.assertIn("红色粗体　预测候选轨迹",text)
        self.assertIn("原图 论文图1",text)

    def test_missing_field_and_unaddressed_challenge(self):
        self.draft["论文解构"][wf.BACKGROUND]["必要性"]=""
        self.draft["论文解构"][wf.METHOD]["系统中的关键组件"][0]["挑战编号"]=["c2"]
        report=self.audit()
        self.assertIn("背景.必要性",report)
        self.assertIn("挑战 c1 缺少对应解法",report)
        self.assertIn("挑战编号 'c2' 未在挑战总览定义",report)

    def test_sentence_and_component_missing(self):
        page=next(p for p in self.draft["PPT排布"]["页"] if p["栏目"]==wf.METHOD)
        page["组件"][0]["句子"][1]["文本"]="编码器比较。"
        page["组件间"]=[]
        report=self.audit()
        self.assertIn("缺少「候选轨迹」",report)
        self.assertIn("组件 b2 没有连到",report)

    def test_outline_items_have_screen_locations(self):
        method=self.draft["论文解构"][wf.METHOD]
        method["哪些技术挑战"][0]["屏显短语"]="表示坍缩"
        method["系统中的关键组件"][0]["组件名"]="SIGReg"
        report=self.audit()
        self.assertIn("「表示坍缩」没有在对应章节找到屏显位置",report)
        self.assertIn("「SIGReg」没有在对应章节找到屏显位置",report)

    def test_disconnected_and_fake_transition(self):
        edges=self.draft["PPT排布"]["页间"]
        edges.pop()
        edges[0].update({"关系":"推演","词元":{"前操作":"predict","后操作":"rank","交出":"trajectory"}})
        report=self.audit()
        self.assertIn("页间缺少 p7 → p8",report)
        self.assertIn("两端屏显中无法定位",report)
        self.assertIn("交接物「候选轨迹」",report)

if __name__=="__main__":
    unittest.main()
