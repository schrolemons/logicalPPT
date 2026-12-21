import unittest
from canvas_model import compile_model
from tree_demo import sample

class GraphView(unittest.TestCase):
    def setUp(self):
        self.plan=sample("sample.pdf")
    def test_short_local_caption_keeps_the_global_evidence(self):
        plan={"view":"pptx","deck":{"pages":[
            {"id":"a","title":"测量条件","components":[]},{"id":"b","title":"同条件下的读数","components":[]}],
            "edges":[{"from":"a","to":"b","type":"确定比较范围"}]},
            "canvasNotes":{"edges":{"a~b":{"reason":"相同的测量条件限定可以比较的读数。"},
                                   "deck/a~b":{"label":"共同条件"}}}}
        edge=compile_model(plan)["levels"]["deck"]["edges"][0]
        self.assertEqual(edge["label"],"共同条件")
        self.assertEqual(edge["reason"],"相同的测量条件限定可以比较的读数。")

    def test_entry_can_quote_visible_content_after_the_card_excerpt(self):
        entry=self.plan["deck"]["contextInput"]["entries"]["p1"]
        entry["answer"]="省去中转进程的缓冲写入"
        graph=compile_model(self.plan)["levels"]["deck"]
        self.assertNotIn(entry["answer"],str(graph["nodes"][0]["description"]))
        self.assertEqual(graph["contextEdges"][0]["answerQuote"],entry["answer"])
        entry["answer"]="只有讲稿提到的依据"
        with self.assertRaisesRegex(ValueError,"可见内容"):
            compile_model(self.plan)

    def test_stars_only_represent_declared_paths(self):
        compiled=compile_model(self.plan)
        for graph in compiled["levels"].values():
            ids={e["id"]:e for e in graph["edges"]}
            claimed=[]
            for d in graph["diamonds"]:
                rows=[ids[i] for i in d["edgeIds"]]
                claimed.extend(d["edgeIds"])
                members={b["node"] for b in d["bindings"]}
                self.assertIn(d["label"],compiled["catalog"])
                self.assertTrue(all(e["from"] in members and e["to"] in members for e in rows))
                self.assertTrue(all(b["port"]=="position" for b in d["bindings"]))
            self.assertCountEqual(claimed,ids.keys())
            for e in ids.values():
                self.assertEqual((e["fromPort"],e["toPort"]),("hook","goal"))
                self.assertTrue(e["reason"])

    def test_each_membership_has_a_distinct_field_and_matching_wire_endpoint(self):
        self.plan["deck"]["diamonds"].append({"id":"peer","pattern":"并列","axis":"子问题",
                                               "members":["p2","p3"],"edges":[]})
        graph=compile_model(self.plan)["levels"]["deck"]
        for node in graph["nodes"]:
            entries=node["memberships"]
            self.assertEqual(len(entries),len({m["portId"] for m in entries}))
            bindings=[(d["id"],b["portId"]) for d in graph["diamonds"] for b in d["bindings"]
                      if b["node"]==node["id"]]
            self.assertCountEqual([(m["diamond"],m["portId"]) for m in entries],bindings)
            if node["id"]=="p2":
                self.assertEqual(len(entries),2)
                self.assertEqual({m["pattern"] for m in entries},{"总分","并列"})

    def test_image_explanation_follows_the_declared_direction(self):
        from canvas_patterns import typed_graph
        parts=[{"id":"caption"},{"id":"figure"}]
        edges=[{"id":"e1","from":"figure","to":"caption","type":"图文对应"}]
        notes={"patternTypes":{"detail":"说明"}}
        groups=typed_graph({},"分句","detail",parts,edges,[],notes,True)
        self.assertEqual({b["node"]:b["role"] for b in groups[0]["bindings"]},
                         {"figure":"说明对象","caption":"解释"})

    def test_local_ids_and_descent(self):
        model=compile_model(self.plan)
        first=model["levels"]["page:p2/component:c1"]
        second=model["levels"]["page:p3/component:c1"]
        self.assertNotEqual(first["nodes"],second["nodes"])
        for scope,g in model["levels"].items():
            for n in g["nodes"]:
                self.assertTrue({"summaryTitle","description","links","goal","hook","position"}<=n.keys())
                if n["links"]["children"]:self.assertIn(n["links"]["children"],model["levels"])
    def test_independent_peers_are_not_causal_edges(self):
        self.plan["deck"]["contextInput"]["entries"].update({
            "p2":{"answer":"写入阶段","reason":"解释写入。"},
            "p3":{"answer":"读取阶段","reason":"解释读取。"}})
        self.plan["deck"]["diamonds"]=[{"pattern":"并列","axis":"任务范围","members":["p2","p3"],"edges":[]}]
        graph=compile_model(self.plan)["levels"]["deck"]
        self.assertFalse(graph["edges"])
        self.assertEqual([b["node"] for b in graph["diamonds"][0]["bindings"]],["p2","p3"])
    def test_missing_explanation_is_visible(self):
        self.plan["deck"]["contextInput"]["entries"]["p3"]={"answer":"读取阶段","reason":"解释读取。"}
        self.plan["deck"]["diamonds"]=[]
        self.plan["deck"]["edges"]=[{"from":"p1","to":"p2","type":"比较"}]
        e=compile_model(self.plan)["levels"]["deck"]["edges"][0]
        self.assertEqual(e["reason"],"原稿未登记承接理由")

    def test_closed_palette_and_sequence(self):
        from canvas_patterns import PATTERNS,instance,typed_graph
        from tree_catalog import CANVAS_RULES
        self.assertEqual(set(CANVAS_RULES),set(PATTERNS))
        self.assertNotIn("定义",PATTERNS)
        with self.assertRaisesRegex(ValueError,"未知菱形类型"):
            instance("按候选动作推演",[],[])
        with self.assertRaisesRegex(ValueError,"不接受角色"):
            instance("取舍",[{"node":"n1","role":"代价和背景"}],[])
        base=[{"node":"a","role":"方法描述"},{"node":"b","role":"局限性"}]
        self.assertEqual(len(instance("取舍",base,[])["bindings"]),2)
        with self.assertRaisesRegex(ValueError,"两个对比方向"):
            instance("对比",[{"node":"a","role":"对比方向"}],[])
        ids=["a","b","c","d"]
        records=[{"id":i} for i in ids]
        edges=[{"id":str(n),"from":a,"to":b} for n,(a,b) in enumerate(zip(ids,ids[1:]))]
        args=({}, "分句","demo",records)
        notes={"patternTypes":{"demo":"推进"}}
        graph=typed_graph(*args,edges,[],notes,True)
        self.assertEqual([b["label"] for b in graph[0]["bindings"]],["总起 · 推进对象","步骤1","步骤2","步骤3"])
        with self.assertRaisesRegex(ValueError,"依次承接"):
            typed_graph(*args,[edges[0],edges[2]],[],notes,True)

    def test_hook_cannot_borrow_future_or_sibling_and_answer_must_be_displayed(self):
        from hook_grounding import bind_proofs
        g={"nodes":[{"id":i,"summaryTitle":title,"description":[title],"goal":title,"hook":hook}
                    for i,title,hook in [("start","两条路线","怎么选？"),("pixel","还原画面","有什么利弊？"),
                                         ("code","表示当前状态","这个状态会发生变化吗？"),("next","按动作预测后续状态","")]],
           "edges":[{"from":"start","to":"pixel"},{"from":"start","to":"code"},{"from":"code","to":"next"}]}
        proof={"prefix":[["code","当前状态"]],"answer":"按动作预测后续状态"}
        bind_proofs(g,{"code~next":proof},["动作"],"demo")
        self.assertEqual(g["edges"][-1]["hook"],"这个状态会发生变化吗？")
        g["nodes"][2]["hook"]="动作如何改变当前状态？"
        with self.assertRaisesRegex(ValueError,"提前使用"):
            bind_proofs(g,{"code~next":proof},["动作"],"demo")
        g["nodes"][2]["hook"]="这个状态会发生变化吗？"
        for bad in ("pixel","next"):
            with self.assertRaisesRegex(ValueError,"已读"):
                bind_proofs(g,{"code~next":{**proof,"prefix":[[bad,g["nodes"][1 if bad=="pixel" else 3]["summaryTitle"]]]}},[],"demo")
        with self.assertRaisesRegex(ValueError,"屏显原文"):
            bind_proofs(g,{"code~next":{**proof,"answer":"占用容量"}},[],"demo")

class ScopeInputs(unittest.TestCase):
    def test_independent_leaves_get_input_from_parent(self):
        from scope_inputs import checked_inputs
        nodes={"train":"联合训练","plan":"闭环规划"}
        entries={k:{"answer":v,"reason":"分别回答同一问题的一个阶段"} for k,v in nodes.items()}
        spec={"question":"怎样训练和规划？","entries":entries}
        self.assertCountEqual([e["to"] for e in checked_inputs(nodes,[],spec,"method")],nodes)
        del entries["plan"]
        with self.assertRaisesRegex(ValueError,"plan"):
            checked_inputs(nodes,[{"from":"train","to":"plan","type":"时间先后"}],spec,"method")
        actual=[{"from":"train","to":"plan","type":"将学得的参数用于规划"}]
        self.assertEqual(len(checked_inputs(nodes,actual,spec,"method")),1)
        entries["train"]["answer"]="不存在的原文"
        with self.assertRaisesRegex(ValueError,"可见内容"):
            checked_inputs(nodes,actual,spec,"method")

    def test_unreachable_cycle_and_invalid_generalization(self):
        from scope_inputs import checked_inputs
        from canvas_patterns import instance
        with self.assertRaisesRegex(ValueError,"追溯"):
            checked_inputs(dict(a="甲",b="乙"),[{"from":a,"to":b,"type":"承接"} for a,b in [("a","b"),("b","a")]],{"question":"起点？","entries":{}},"scope")
        with self.assertRaisesRegex(ValueError,"两个"):
            instance("总分",[{"node":"a","role":"类别总起"},{"node":"b","role":"分项"}],[])
        with self.assertRaisesRegex(ValueError,"未知"):
            instance("定义",[],[])

if __name__=="__main__":unittest.main()
