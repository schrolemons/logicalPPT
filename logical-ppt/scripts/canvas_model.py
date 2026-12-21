"""Compile one semantic graph for the live canvas, offline HTML and AI JSON."""
from collections import defaultdict
from canvas_patterns import PATTERNS, typed_graph

def text_of(s,lex):
    if s.get("text"):
        return s["text"]
    return "".join(t if isinstance(t,str) else lex.get("nouns" if "n" in t else "verbs",{}).get(t.get("n") or t.get("v"),{}).get("word","") for t in s.get("tokens",[]))

def stars(edges):
    remaining=list(edges)
    while remaining:
        fans=defaultdict(list)
        for e in remaining:
            fans[("from",e["from"])].append(e)
            fans[("to",e["to"])].append(e)
        batch=max(fans.values(),key=len)
        yield batch
        remaining=[e for e in remaining if e not in batch]

def compile_model(plan, *, retain_source_picture_nodes=False):
    lex=plan.get("lexicon",{}); levels={}
    from term_highlight import Vocabulary
    from discourse_labels import echo_goal, stitched
    vocabulary=Vocabulary(lex)
    figures=lex.get("figures",{})
    config=plan.get("canvasNotes",{})
    def printed_blocks(n):
        blocks={}
        for s in n.get("clauses",[]):
            val=text_of(s,lex)
            if not val or val==n.get("title"):continue
            loc=s.get("origin") or s["id"]; role=s.get("role","")
            if "@" in loc or n.get("tables"):loc += ":"+role
            if loc not in blocks:blocks[loc]=[]
            blocks[loc].append(val)
        if n.get("tables"):
            text_blocks=["；".join(f"{h}：{v}" for h,v in zip(tab[0],row)) for tab in n["tables"] if tab for row in tab[1:]]
            text_blocks.extend("".join(v) for k,v in blocks.items() if k.rsplit(":",1)[-1] in ("屏显原文","要点名"))
            return list(dict.fromkeys(text_blocks))
        return list(dict.fromkeys(["".join(v) for v in blocks.values()] or n.get("ui",{}).get("labels",[])))
    def component_text(comp):
        peer=comp.get("parallel",{})
        columns=peer.get("columns",[])
        cells=[part for row in peer.get("members",[]) for part in
               [row["label"],*(row.get("values",{}).get(k,"") for k in columns)]]
        return " ".join(x for x in [*comp.get("ui",{}).get("labels",[]),
                        *(text_of(s,lex) for s in comp.get("clauses",[])),
                        peer.get("axis",""),*columns,*cells] if x)

    def page_text(page):
        if plan.get("view")=="pptx":
            return " ".join([page.get("title","")]+[part for c in page.get("components",[]) for part in (printed_blocks(c)+[text_of(s,lex) for s in c.get("clauses",[])])])
        return " ".join(x for x in [page.get("title",""),*page.get("headings",[]),
                        *(component_text(c) for c in page.get("components",[]))] if x)
    def layer(owner,raw,depth,key,parent_hook=""):
        data={n["id"]:n for n in raw}
        screen={}
        for n in raw:
            cid=n["id"]
            screen[cid]=(n.get("title") or text_of(n,lex) or " · ".join(n.get("ui",{}).get("labels",[])) or n.get("label") or cid)
        ds=[];edges=[]
        def pack(e):
            a,b=e["from"],e["to"]
            if a not in data or b not in data:raise ValueError(f"{key} 无效边 {a} → {b}")
            annotations=config.get("edges",{})
            pair=a+"~"+b
            custom={**annotations.get(pair,{}),**annotations.get(key+"/"+pair,{})}
            upstream=data[a].get("opens",{}).get(e.get("point"),{}).get("need")
            why=e.get("reason") or custom.get("reason") or e.get("why")
            if stitched(why):why=None
            edge={"id":f"e{len(edges)+1}","from":a,"to":b,"type":e["type"],"reason":why or "原稿未登记承接理由",
                  "label":custom.get("label") or e["type"], "fromPort":"hook","toPort":"goal","hook":custom.get("hook") or upstream or "",
                  "basis":custom.get("basis") or ("原稿释读" if plan.get("view")=="pptx" else "底稿声明")}
            edges.append(edge)
            return edge
        def group(label, rows=(), peers=(), axis="",stem=""):
            rows=list(rows)
            ds.append({"id":f":r{len(ds)+1}","label":label,"from":list(dict.fromkeys(e["from"] for e in rows)),
                       "to":list(dict.fromkeys(e["to"] for e in rows)), "peers":list(peers),"axis":axis or "",
                       "stem":stem or "", "edgeIds":[e["id"] for e in rows]})
        if owner.get("diamonds"):
            for d in owner["diamonds"]:
                links=[pack(e) for e in d.get("edges",[])]
                if d["pattern"]=="并列" and all(e["type"]=="并列" for e in links):
                    group("并列",peers=d["members"],axis=d.get("axis",""))
                    ds[-1]["edgeIds"]=[e["id"] for e in links]
                else:
                    for batch in stars(links):
                        group(batch[0]["type"] if d["pattern"]=="总分总" else d["pattern"],batch,axis=d.get("axis",""))
        left=[pack(e) for e in owner.get("edges",[])]
        for spec in owner.get("relationGroups",[]):
            aa,bb=spec["from"],spec["to"]
            slots={(a,b) for a in aa for b in bb}
            rows=[e for e in left if (e["from"],e["to"]) in slots]
            if min(len(aa),len(bb))!=1 or slots!={(e["from"],e["to"]) for e in rows}:
                raise ValueError(f"{key} 菱形与实际连接不一致：{spec}")
            group(spec["label"],rows,axis=spec.get("axis",""),stem=spec.get("stem",""))
            left=[e for e in left if e not in rows]
        for spec in owner.get("peerGroups",[]):
            peers=spec["members"]
            existing=next((r for r in ds if set(r["to"])==set(peers)),None)
            if existing:existing["axis"]=spec["axis"]
            else:group("并列",peers=peers,axis=spec["axis"])
        for kind in dict.fromkeys(e["type"] for e in left):
            for batch in stars([e for e in left if e["type"]==kind]):group(kind,batch)
        ds=typed_graph(owner,depth,key,raw,edges,ds,config,plan.get("view")=="pptx")
        nodes=[]
        for n in raw:
            cid=n["id"]; meta=config.get("nodes",{}).get(key+"/"+cid,config.get("nodes",{}).get(cid,{}))
            inc=[e for e in edges if e["to"]==cid];out=[e for e in edges if e["from"]==cid]
            membership=[];roles=[]
            for g in ds:
                for port in g["bindings"]:
                    if port["node"]==cid:
                        roles.append(g["label"]+"·"+(port.get("label") or port["role"]))
                        membership.append({"diamond":g["id"],"pattern":g["label"],"axis":g.get("axis",""),
                                           "role":port["role"],"label":port.get("label",port["role"]),
                                           "port":"position","portId":port["portId"]})
            origpos=[]
            for d,pos in n.get("position",{}).items():
                name=next((g.get("pattern") for g in owner.get("diamonds",[]) if g.get("id")==d),d)
                origpos.append(name+"·"+(pos if isinstance(pos,str) else pos.get("role","")))
            hook=("；".join(dict.fromkeys(v.get("need","") for v in n.get("opens",{}).values())) if n.get("sourceClauses") else "") or meta.get("hook") or "；".join(dict.fromkeys(v.get("need","") for v in n.get("opens",{}).values()))
            if not hook:hook="；".join(dict.fromkeys(e["hook"] for e in out if e["hook"]))
            if not hook and out:hook="原稿未登记承接问题"
            if not hook:hook=("本组归结，接到"+parent_hook if parent_hook else "本层归结")
            goal=(n.get("goal") if n.get("sourceClauses") else None) or meta.get("goal") or n.get("goal")
            if echo_goal(goal,[hook,*[e.get("hook","") for e in inc]]):
                goal=None
            fallback=not bool(goal)
            if not goal:goal=(roles[0].split("·")[-1]+" · " if roles else "")+(n.get("title") or n.get("label") or owner.get("title") or "本段")
            node={"id":cid,"screen":screen[cid],"goal":goal,"hook":hook,
                  "position":(None if n.get("sourceClauses") else meta.get("position")) or "；".join(origpos or roles) or "本层成员",
                  "memberships":membership,"origin":n.get("origin") or n.get("source") or "",
                  "fieldSource":"原稿释读" if plan.get("view")=="pptx" else "底稿及其逻辑声明",
                  "type":n.get("_type",depth)}
            if fallback:node["inferredRoleTitle"]=True
            if depth=="页间":
                first=next((x for c in n.get("components",[]) for x in printed_blocks(c) if len(x)>9),"")
                desc=[first] if first else n.get("headings",[])
                if meta.get("screenQuote"):
                    printed=page_text(n)
                    if meta["screenQuote"] not in printed:raise ValueError(f"{cid} 页卡摘句未出现在组件原文中。")
                    desc=[meta["screenQuote"]]
                title=n.get("title",cid)
            elif depth=="页内":
                desc=printed_blocks(n)
                if not desc:desc=[figures[fid].get("word") or figures[fid].get("purpose","") for fid in n.get("figures",[]) if fid in figures]
                title=screen[cid]
            else:
                desc=[text_of(n,lex) or screen[cid]]
                title=n.get("title") or meta.get("summaryTitle") or (meta.get("position","").split("·")[-1] if meta.get("position") else None)
                if not title:
                    local=[b.get("label") for d in ds for b in d["bindings"] if b["node"]==cid and b.get("label") and b["label"]!=b["role"]]
                    title=next(iter(local),None)
                if not title:title=(n.get("role") if n.get("role") not in ("屏显原文","要点名") else None) or (inc[0]["type"] if inc else n.get("_type") or "要点")
            fidlist=n.get("figures",[])+([n["ui"]["figure"]] if n.get("ui",{}).get("figure") else [])
            node.update(summaryTitle=title,description=desc,links={
                "children":("page:"+cid if depth=="页间" else key+"/component:"+cid if depth=="页内" else None),"source":node["origin"] or owner.get("source") or plan.get("paper",{}).get("file",""),
                "figures":list(dict.fromkeys(fidlist+([cid] if cid in figures else []))),
                "incoming":[{"edge":e["id"],"node":e["from"]} for e in inc],
                "outgoing":[{"edge":e["id"],"node":e["to"]} for e in out]})
            if depth=="分句" and ("tokens" in n or "text" in n):
                node["terms"]=vocabulary.highlight(text_of(n,lex))
            if depth=="分句":
                bound_roles={m["role"] for m in membership}
                kind=n.get("unitKind","分句")
                if n.get("sourceClauses"):kind="结构摘录"
                elif n.get("cell"):kind="表格值"
                elif "清单主题" in bound_roles:kind="清单主题"
                elif bound_roles & {"要点名","条目名"} and not text_of(n,lex).endswith(("。","；",";")):kind="要点名"
                elif n.get("role")=="要点名":kind="要点名"
                node["unitKind"]=kind
            if n.get("sourceClauses"):node["sourceClauses"]=n["sourceClauses"]
            if n.get("foldedComponents"):node["foldedComponents"]=n["foldedComponents"]
            if cid in figures:node["figure"]=cid
            nodes.append(node)
        levels[key]={"level":depth,"nodes":nodes,"diamonds":ds,"edges":edges}
        spec=owner.get("contextInput") or config.get("scopeInputs",{}).get(key)
        if spec or ((config.get("requireInputs") or plan.get("requireInputs")) and nodes):
            from scope_inputs import checked_inputs
            # The compact card may display only the first excerpt. Check the actual source.
            if plan.get("view")=="pptx":
                corpus={n["id"]:" ".join([n["summaryTitle"],*n["description"],n["screen"]]) for n in nodes}
            else:
                visible={"页间":page_text,"页内":component_text,"分句":lambda s:text_of(s,lex)}[depth]
                corpus={n["id"]:visible(n) for n in raw}
            entries=checked_inputs(corpus,edges,spec,key)
            levels[key].update(contextQuestion=spec["question"],contextEdges=entries)
            for entry in entries:
                member=next(n for n in nodes if n["id"]==entry["to"])
                member["links"]["incoming"].append({"edge":entry["id"],"node":"@scope","kind":"上位问题展开"})
            for n in nodes:
                if not n["links"]["outgoing"]:n["hook"]="本项在此收束。"
        from hook_grounding import bind_proofs
        screens={n["id"]:page_text(n) for n in raw} if depth=="页间" else None
        bind_proofs(levels[key],config.get("handoffs",{}).get(key,{}),
                    [n.get("word","") for n in lex.get("nouns",{}).values()],key,screens)
        for edge in edges:
            if not edge["hook"]:
                origin=next(x for x in nodes if x["id"]==edge["from"])
                if origin["hook"]!="原稿未登记承接问题":
                    edge["hook"]=origin["hook"]
        for n,mode in zip(raw,nodes):
            if depth=="页间":
                layer(n,n.get("components",[]),"页内",mode["links"]["children"],n.get("title",""))
            elif depth=="页内":
                children=list(n.get("clauses",[]))
                # A reproduced picture is itself a member of the component.
                ui=n.get("ui",{});p=n.get("parallel",{})
                ids=list(dict.fromkeys([*n.get("figures",[]),*([ui["figure"]] if ui.get("figure") else [])]))
                more=[]; pgroups=list(n.get("peerGroups",[]))
                for fid in ids:
                    f=figures.get(fid,{})
                    children.append({"id":fid,"label":f.get("word") or f.get("purpose") or fid,"goal":f.get("purpose") or "以原图说明"+mode["screen"],"_type":"图片"})
                    for s in n.get("clauses",[]):
                        printed=text_of(s,lex)
                        if not printed:continue
                        matches=[(part.get("label",""),ref["quote"]) for part in f.get("parts",{}).values()
                                 for ref in part.get("links",[]) if ref["quote"] in printed or printed.rstrip("。；，") in ref["quote"]]
                        matches += [(b.get("part",""),b["quote"]) for b in ui.get("bindings",[]) if b.get("figure")==fid and b.get("component")==n["id"] and b.get("quote") in printed]
                        if matches:more.append({"from":fid,"to":s["id"],"type":"图文对应","reason":"；".join(dict.fromkeys(a+"对应“"+q+"”" for a,q in matches))})
                if p.get("members"):
                    ids=[]
                    for m in p["members"]:
                        k="member:"+m["id"];ids.append(k);children.append({"id":k,"label":m["label"],"goal":"；".join(m.get("values",{}).values()) or m["label"],"_type":"并列成员"})
                    pgroups.append({"axis":p["axis"],"members":ids})
                part={**n,"edges":list(n.get("edges",[]))+more,"peerGroups":pgroups}
                layer(part,children,"分句",mode["links"]["children"],mode["screen"])
    deck=plan.get("deck",{});layer(deck,deck.get("pages",[]),"页间","deck")
    from meeting_patterns import allowed, RECIPES
    catalogs={scope:allowed(scope) for scope in ("paragraph","page","deck")}
    from figure_assets import page_assets, detach_legacy_pictures
    assets={page["id"]:page_assets(page,figures,lambda s:text_of(s,lex)) for page in deck.get("pages",[])}
    if not retain_source_picture_nodes:
        detach_legacy_pictures(levels,assets)
        if plan.get("view")=="pptx":
            from reading_projection import project
            project(levels,plan)
            for scope,proofs in config.get("verifiedHandoffs",{}).items():
                from hook_grounding import bind_proofs
                bind_proofs(levels[scope],proofs,[r["word"] for r in lex.get("nouns",{}).values()],scope)
            if config.get("requireReviewEvidence"):
                for scope,level in levels.items():
                    for edge in level["edges"]:
                        if not edge.get("prefixEvidence") or not edge.get("answerQuote"):
                            raise ValueError(f"{scope}/{edge['id']} 缺少独立的上游依据或下游原文。")
    # Keep the source string intact. Each screen surface reuses the same registered IDs.
    printed = {line for level in levels.values() for node in level["nodes"] for line in node["description"]}
    for page in deck.get("pages", []):
        for comp in page.get("components", []):
            printed.update(cell for table in comp.get("tables", []) for row in table for cell in row)
    source_terms = {}
    for line in sorted(t for t in printed if isinstance(t, str) and t):
        terms = vocabulary.highlight(line)
        if any("id" in term for term in terms):
            source_terms[line] = terms
    return {"sourceTerms":source_terms,"figureAssets":assets,"catalog":PATTERNS,"catalogs":catalogs,"meetingPatterns":RECIPES,"schema":"logicalPPT.canvas/3","paper":plan.get("paper",{}).get("title",""),
            "source":plan.get("paper",{}).get("file",""),"levels":levels}
