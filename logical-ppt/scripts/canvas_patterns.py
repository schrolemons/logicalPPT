"""Fixed relation vocabulary for presentation graphs. Content fills roles, never defines an operator."""


from meeting_patterns import RECIPES, LAYER, allowed, role_names, check_instance

# Preferred input order is a reading order, not a data-flow edge.
PATTERNS={
    "总分":("类别总起","分项"),
    "分总":("分项依据","归纳结论"),
    "总分总":("类别总起","分项","归纳结论"),
    "并列":("并列成员",),
    "对比":("类别总起","对比方向","比较结论"),
    "取舍":("方法描述","优点","局限性"),
    "流程":("输入","处理步骤","输出"),
    "因果":("原因","条件","结果"),
    "推进":("推进对象","步骤"),
    "论证":("研究主张","依据","结论"),
    "说明":("说明对象","解释","补充说明"),
    "问答":("提出问题","回答"),
    "例证":("一般判断","具体例子","归纳"),
    "导航":("入口","主题"),
}
PATTERNS.update({name:role_names(name) for name in RECIPES})
ALIASES={"递进":"推进","对比归结":"对比","推演":"推进","总起例证归纳":"例证","交接":"流程","证据支撑":"论证","设问作答":"问答","定位":"导航",
         "总分总":"总分总","导览":"导航","展开":"总分","归纳":"分总","比较":"对比","举例":"例证","推导":"推进","收窄":"推进","追问":"问答",
         "改进":"推进","细化":"总分","阶段切换":"流程","检验":"论证","分辨":"对比","原页序":"导航"}

def instance(pattern, bindings, edges, axis="", layout=None):
    if pattern not in PATTERNS:raise ValueError(f"未知菱形类型 {pattern}，可用类型：{'、'.join(PATTERNS)}")
    valid=PATTERNS[pattern]
    for b in bindings:
        if b["role"] not in valid:raise ValueError(f"{pattern}不接受角色 {b['role']}，可用：{'、'.join(valid)}")
    roles=[b["role"] for b in bindings]
    if pattern in ("总分","总分总") and (roles.count("类别总起")!=1 or roles.count("分项")<2):
        raise ValueError(f"{pattern}须有一个总起和至少两个不同分项。")
    if pattern in ("分总","总分总") and (roles.count("归纳结论")!=1 or (pattern=="分总" and roles.count("分项依据")<2)):
        raise ValueError(f"{pattern}须有至少两个分项和一个归结。")
    if pattern=="取舍" and not {"方法描述","局限性"}<={b["role"] for b in bindings}:
        raise ValueError("取舍需要方法描述与局限性；优点可省略。")
    if pattern=="对比" and sum(b["role"]=="对比方向" for b in bindings)<2:
        raise ValueError("对比需要至少两个对比方向。")
    if pattern=="推进":
        if [b["role"] for b in bindings] != ["推进对象"]+["步骤"]*(len(bindings)-1) or len(bindings)<2:
            raise ValueError("推进必须先给出一个推进对象，再依次列出一个或多个步骤。")
        bindings=[{**b,"label":(b.get("label") or ("总起 · 推进对象" if i==0 else f"步骤{i}")),"order":i}
                  for i,b in enumerate(bindings)]
    if layout=="compass":
        slots=[b.get("slot") for b in bindings]
        if any(s not in ("top","bottom","left","right") for s in slots) or len(set(slots))!=len(slots):
            raise ValueError("四向菱形的方位须明确且互异。")
    return {"label":pattern,"axis":axis,"layout":layout,"bindings":[{"port":"position",**b} for b in bindings],"edgeIds":list(edges)}

def typed_graph(owner,depth,key,nodes,edges,old,notes,source_view):
    ids=[n["id"] for n in nodes]; known=set(ids)
    if len(ids)<2:return []
    def auto(kind,members,rows,axis=""):
        kind=ALIASES.get(kind,kind)
        if source_view and (kind not in allowed(LAYER[depth]) or (kind=="对比" and not axis)):return None
        if kind not in PATTERNS:
            raise ValueError(f"{key} 未注册的菱形类型 {kind}，可用类型：{'、'.join(PATTERNS)}")
        incoming={e["to"] for e in rows};outgoing={e["from"] for e in rows}
        roles=PATTERNS[kind];bins=[]
        for i,n in enumerate(members):
            if len(roles)==1:r=roles[0]
            elif kind=="推进":r="推进对象" if i==0 else "步骤"
            elif kind=="总分":r=roles[0] if n not in incoming else roles[1]
            elif kind=="分总":r=roles[-1] if n not in outgoing else roles[0]
            elif kind=="对比":
                sources=[m for m in members if m not in incoming]
                if len(members)>2 and n in sources and len(sources)==1 and sum(e["from"]==n for e in rows)>1:r="类别总起"
                elif len(members)>2 and n not in outgoing and sum(e["to"]==n for e in rows)>1:r="比较结论"
                else:r="对比方向"
            elif len(roles)==2:r=roles[0] if n not in incoming else roles[-1]
            elif kind=="说明" and len(members)==2 and len(rows)==1:
                r="说明对象" if n==rows[0]["from"] else "解释"
            elif kind=="说明":r=roles[0] if i==0 else ("解释" if i==1 else "补充说明")
            else:r=roles[0] if n not in incoming else roles[-1] if n not in outgoing else roles[1]
            bins.append({"node":n,"role":r})
        if kind=="对比" and sum(b["role"]=="对比方向" for b in bins)<2:
            bins=[{"node":m,"role":"对比方向"} for m in members]
        if source_view and kind in ("总分","分总","总分总"):
            roles=[b["role"] for b in bins]
            if (kind in ("总分","总分总") and (roles.count("分项")<2 or roles.count("类别总起")!=1)
                or kind in ("分总","总分总") and roles.count("归纳结论")!=1
                or kind=="分总" and roles.count("分项依据")<2):
                return None
        return instance(kind,bins,[e["id"] for e in rows],axis)
    specs=notes.get("patterns",{}).get(key)
    modes=notes.get("patternTypes",{})
    by_id={e["id"]:e for e in edges}
    if specs is not None:
        result=[]
        for spec in specs:
            bindings=spec["bindings"]
            members={b["node"] for b in bindings}
            if not members<=known or len(members)!=len(bindings):raise ValueError(f"{key}含未知或重复的角色成员。")
            rows=[e["id"] for e in edges if e["from"] in members and e["to"] in members]
            if "paths" in spec:
                pairs=[tuple(v) for v in spec["paths"]]
                edge_lookup={(by_id[i]["from"],by_id[i]["to"]):i for i in rows}
                if len(set(pairs))!=len(pairs) or any(pair not in edge_lookup for pair in pairs):
                    raise ValueError(f"{key}/{spec['type']} 含重复、跨组或未登记的承接边。")
                rows=[edge_lookup[pair] for pair in pairs]
            if spec["type"]=="对比" and not spec.get("axis","").strip():
                raise ValueError(f"{key} 对比须声明各方向共同回答的比较维度。")
            if depth=="页间" and spec["type"]=="对比":
                for b in bindings:
                    if b["role"]!="对比方向":continue
                    node=next(n for n in nodes if n["id"]==b["node"])
                    source=" ".join([node.get("title","")]+[s.get("text","") for c in node.get("components",[]) for s in c.get("clauses",[])])
                    quote=b.get("quote","")
                    if not quote or quote not in source:
                        raise ValueError(f"{key}/{node['id']} 对比方向须引用该页对应比较维度的原句。")
            result.append(instance(spec["type"],bindings,rows,spec.get("axis",""),spec.get("layout")))
        covered={b["node"] for g in result for b in g["bindings"]}
        pictures={n["id"] for n in nodes if n.get("_type")=="图片"} if source_view and depth=="分句" else set()
        references=set(notes.get("referenceOnly",{}).get(key,())) if source_view and depth=="分句" else set()
        if not known-pictures-references<=covered or covered-known:
            raise ValueError(f"{key}的菱形未覆盖全部成员。")
    elif (source_view and depth=="分句" and len(nodes)==2 and len(edges)==1
          and edges[0]["type"]=="解释要点" and key not in modes):
        e=edges[0]
        result=[instance("要点释义",[{"node":e["from"],"role":"要点名"},{"node":e["to"],"role":"具体含义"}],[e["id"]])]
    elif source_view and key in modes:
        result=[auto(modes[key],ids,edges)]
    elif owner.get("diamonds"):
        result=[]
        for d in owner["diamonds"]:
            k=ALIASES.get(d["pattern"],d["pattern"])
            if k not in PATTERNS:raise ValueError(f"未注册的底稿范式：{d['pattern']}")
            pairs={(e["from"],e["to"]) for e in d.get("edges",[])}
            rows=[e for e in edges if (e["from"],e["to"]) in pairs]
            by_node={n["id"]:n for n in nodes}
            roles=[]
            for mid in d["members"]:
                pos=by_node[mid].get("position",{}).get(d.get("id"))
                roles.append(pos.get("role") if isinstance(pos,dict) else pos)
            if all(r in PATTERNS[k] for r in roles):
                result.append(instance(k,[{"node":mid,"role":r} for mid,r in zip(d["members"],roles)],
                                       [e["id"] for e in rows],d.get("axis","")))
            else:result.append(auto(k,d["members"],rows,d.get("axis","")))
    elif source_view and depth=="页间":
        # Physical adjacency alone attests the reading order, not an argument.
        result=[]
    elif depth=="分句":
        if not edges and not owner.get("peerGroups"):return []
        peers=owner.get("peerGroups",[])
        if source_view:
            result=[auto("并列",p["members"],[],p.get("axis","")) for p in peers]
        else:
            result=[auto("并列" if peers and not edges else "说明",ids,edges,peers[0].get("axis","") if peers else "")]
    else:
        result=[]
        for g in old:
            members=g["peers"] or list(dict.fromkeys(g["from"]+g["to"]))
            if source_view and not g["peers"] and g["label"] not in PATTERNS and g["label"] not in ALIASES:
                continue
            fallback="并列" if g["peers"] else "总分" if len(g["to"])>1 else "分总" if len(g["from"])>1 else "说明"
            k=ALIASES.get(g["label"],g["label"] if g["label"] in PATTERNS else fallback)
            result.append(auto(k,members,[by_id[eid] for eid in g["edgeIds"]],g["axis"]))
    result=[group for group in result if group is not None]
    for g in result:
        pairs=[(by_id[i]["from"],by_id[i]["to"]) for i in g["edgeIds"]]
        check_instance(LAYER[depth],g["label"],g["bindings"],pairs)
        if g["label"] in ("实验解释","图表解释") and source_view:
            from meeting_patterns import experiment_evidence
            def visible(item):
                return " ".join([item.get("title",""),item.get("text","")]+[c.get("text","") for comp in [item,*item.get("components",[])] for c in comp.get("clauses",[])])
            experiment_evidence(g["bindings"],{n["id"]:n for n in nodes},visible)
        if g["label"] in ("总分","分总","总分总"):
            head=[b["node"] for b in g["bindings"] if b["role"]=="类别总起"]
            branches=[b["node"] for b in g["bindings"] if b["role"] in ("分项","分项依据")]
            tail=[b["node"] for b in g["bindings"] if b["role"]=="归纳结论"]
            required={(h,b) for h in head for b in branches}|{(b,t) for b in branches for t in tail}
            if required!={(by_id[i]["from"],by_id[i]["to"]) for i in g["edgeIds"]}:
                raise ValueError(f"{key}/{g['label']} 的分项须同级并列，各自承接总起并分别支撑归结。收窄、释义、流程处理应独立建块。")
        if g["label"]=="推进":
            order=[b["node"] for b in g["bindings"]]
            actual=[(by_id[eid]["from"],by_id[eid]["to"]) for eid in g["edgeIds"]]
            expected=list(zip(order,order[1:]))
            if len(actual)!=len(expected) or set(actual)!=set(expected):
                raise ValueError(f"{key} 的推进步骤必须依次承接，实际连接 {actual}，预期 {expected}。")
    for i,g in enumerate(result):
        g["id"]=f":r{i+1}"
        for b in g["bindings"]:
            b["portId"]="position"+g["id"]
            b["side"]="peer" if g["label"]=="并列" else ("from" if b["role"] in ("类别总起","说明对象","推进对象","输入","原因","方法描述","提出问题","概念","入口","一般判断","研究主张","分项依据") else "to")
        if g["label"] in RECIPES:
            from meeting_patterns import dependencies
            deps=dependencies(g["label"],[b["node"] for b in g["bindings"]],[b["role"] for b in g["bindings"]],[(by_id[i]["from"],by_id[i]["to"]) for i in g["edgeIds"]])
            targets={t for _,t,_ in deps}
            for b in g["bindings"]:
                b["side"]="to" if b["node"] in targets else "from"
    return result
