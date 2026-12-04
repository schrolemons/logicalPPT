from copy import deepcopy
import unittest
from audience_structure import verify


class AudienceStructureTest(unittest.TestCase):
    def setUp(self):
        lines = {"a":["顺着时间轴，延迟观测到达时状态已改变"],
                 "b":["延迟观测使估计偏移","没有置信度就无法定权","校时器对齐延迟观测","融合器按置信度定权","校时器把对齐值交给融合器"],
                 "c":["校时器生成对齐值"],"d":["融合器合并加权观测"]}
        self.lines = lines
        self.plan={"pages":[{"id":p,"blocks":[{"anchor":s} for s in v],"visual":{"purpose":"解读时间轴","trace":"观测时刻晚于采样时刻","form":"sequence"}} for p,v in lines.items()],
                   "content_graph":{"mode":"full","sections":[{"id":"f","purpose":"foundations"}],
                                    "pages":{p:{"role":"content","section":"f" if p=="a" else "r"} for p in lines}},
                   "argument_map":{"Q3":{"技术挑战":[["b",lines["b"][0],"观测滞后"],["b",lines["b"][1],"可靠性"]],
                                         "关键模块":[["c","生成对齐值"],["d","合并加权观测"]]}},
                   "audience_map":{"foundations":[{"term":"延迟观测","read":["a",lines["a"][0]],"used":["b",lines["b"][0]]}],
                                   "components":[{"name":"校时器","detail":["c",lines["c"][0]],"result":"对齐值","answers":[{"challenge":"观测滞后","cue":"延迟观测","why":["b",lines["b"][2]]}]},
                                                 {"name":"融合器","detail":["d",lines["d"][0]],"result":"加权观测","answers":[{"challenge":"可靠性","cue":"置信度","why":["b",lines["b"][3]]}]}],
                                   "relations":[{"from":"校时器","to":"融合器","kind":"依赖","via":"对齐值","shown":["b",lines["b"][4]]}]}}
    def test_graph_and_regressions(self):
        self.assertEqual([],verify(self.plan,self.lines))
        for field,code in [("foundations","FOUNDATION_USE"),("relations","COMPONENT_ISLAND"),("components","COMPONENT_UNNAMED")]:
            p=deepcopy(self.plan);p["audience_map"][field]=[]
            self.assertIn(code," ".join(verify(p,self.lines)))
        for index,code in [(2,"COMPONENT_PAIR"),(4,"COMPONENT_LINK")]:
            screen=deepcopy(self.lines);screen["b"].pop(index)
            self.assertIn(code," ".join(verify(self.plan,screen)))


if __name__=="__main__":unittest.main()
