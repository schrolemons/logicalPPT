"""Content topology, independent of slide coordinates, typeface, colour and renderer."""
from copy import deepcopy
import json
import posixpath
from xml.etree import ElementTree as ET
from zipfile import ZipFile
from transition_screen import InputError, present, screens, string

ROLES={"cover","overview","agenda","content","conclusion"}
def require(test,msg):
    if not test:raise InputError(msg)
def unique(seq,where):
    require(all(string(x) for x in seq) and len(seq)==len(set(seq)),f"{where}: duplicate or empty name")

def compile_graph(talk,normalized=False):
    src=talk.get("content_graph",{})
    require(isinstance(src,dict) and src.get("mode") in ("full","excerpt"),
            "content_graph.mode: declare full for a whole talk, excerpt for an expressly shortened example")
    pages=talk["pages"]
    ids=[p["id"] for p in pages]
    unique(ids,"page ids")
    full=src["mode"]=="full"
    if normalized:
        nav=src.get("navigation",{})
        require(set(nav)=={"overview","agendas","subtitles"} and all(type(v) is bool for v in nav.values()),"compiled navigation policy malformed")
    else:
        from design_rules import load_design
        chosen=load_design(talk.get("design",{}))
        nav={k:chosen["navigation."+k]["value"] for k in ("overview","agendas","subtitles")}
        require("navigation" not in src,"put user replacements in design.requirements")
    sections=src.get("sections",[])
    require(isinstance(sections,list),"sections must be a list")
    unique([s["id"] for s in sections],"section ids")
    if full:
        require(sections and (not nav["overview"] or src.get("overview") in ids),"full: specify sections and the required overview")
    meta=src.get("pages",{})
    require(isinstance(meta,dict) and set(meta)<=set(ids),"content_graph.pages: unknown page id")
    if full:require(set(meta)==set(ids),"full: give every page a native role")
    compiled={}
    section_ids=[s["id"] for s in sections]
    for page in pages:
        pid=page["id"]
        m=meta.get(pid,{})
        role=m.get("role","content")
        require(role in ROLES,f"{pid}: unknown page role {role}")
        sec=m.get("section")
        sub=m.get("subtitle")
        if sec is not None:require(sec in section_ids,f"{pid}: unknown section")
        if full and role in ("agenda","content"):
            require(sec in section_ids and (not nav["subtitles"] or string(sub)),f"{pid}: section and visible subtitle required")
        titles=[b["anchor"] for b in page["blocks"]]
        nodes=m.get("nodes",[{"id":f"b{i+1}","block":i} for i in range(len(titles))])
        unique([n["id"] for n in nodes],f"{pid}.nodes")
        require(len(nodes)==len(titles) and {n["block"] for n in nodes}==set(range(len(titles)))
                and all(type(n["block"]) is int for n in nodes),f"{pid}: nodes must bind once to each visible block")
        names={n["block"]:n["id"] for n in nodes}
        node_labels={n["id"]:n.get("label",titles[n["block"]]) for n in nodes}
        require(all(present([titles[n["block"]]],node_labels[n["id"]]) for n in nodes),f"{pid}: a node label must name its visible component")
        links=m.get("edges",[{"from":names[e["from"]],"to":names[e["to"]],"relation":e["type"]} for e in page.get("component_edges",[])])
        edges=[]
        for e in links:
            a,b=e["from"],e["to"]
            require(a in names.values() and b in names.values() and a!=b and string(e.get("relation")),f"{pid}: invalid component edge")
            require(not any((v["from"],v["to"])==(a,b) for v in edges),f"{pid}: duplicate directed edge")
            # A caption is an alternative witness when a renderer expresses a relationship with text.
            edge={"from":a,"to":b,"relation":e["relation"]}
            if "witness" in e:
                require(string(e["witness"]) and present(titles,e["witness"]) and
                        all(present([e["witness"]],node_labels[v]) for v in (a,b)),
                        f"{pid}: a caption must display both named endpoints and be visible")
                edge["witness"]=e["witness"]
            edges.append(edge)
        compiled[pid]={"role":role,"section":sec,"subtitle":sub,"title":page["title"],
            "nodes":[{"id":n["id"],"block":n["block"],"anchor":titles[n["block"]],"label":node_labels[n["id"]]} for n in nodes],
            "edges":edges,"relation":page.get("relation"),"frames":page.get("questions",[])}
    if full:
        ov=src.get("overview")
        require(compiled[ids[0]]["role"]=="cover" and compiled[ids[-1]]["role"]=="conclusion","full: opening cover and closing conclusion required")
        require([p for p in ids if compiled[p]["role"]=="overview"]==([ov] if ov else []),"declared overview must match its role")
        last=ids.index(ov) if ov else -1
        for j,s in enumerate(sections):
            agenda=s.get("agenda")
            require(string(s.get("title")),"each section needs a readable title")
            if not nav["agendas"] and not agenda:
                members=[p for p in ids if compiled[p]["role"]=="content" and compiled[p]["section"]==s["id"]]
                require(members and min(ids.index(p) for p in members)>last,"chapter bodies must follow reading order")
                last=max(ids.index(p) for p in members)
                continue
            require(agenda in ids and ids.index(agenda)>last,"section agendas must follow overview in reading order")
            require(compiled[agenda]["role"]=="agenda" and compiled[agenda]["section"]==s["id"],"section agenda identity mismatch")
            end=ids.index(sections[j+1]["agenda"]) if j+1<len(sections) and sections[j+1].get("agenda") in ids else len(ids)
            members=[p for p in ids if compiled[p]["role"]=="content" and compiled[p]["section"]==s["id"]]
            require(members and all(ids.index(agenda)<ids.index(p)<end for p in members),f"{s['id']}: chapter body must follow its agenda")
            items=s.get("items",[])
            require(isinstance(items,list) and items,f"{s['id']}: map each agenda entry to the first page it opens")
            item_pages=[i["page"] for i in items]
            unique(item_pages,f"{s['id']} agenda targets")
            require(all(p in members for p in item_pages) and item_pages==sorted(item_pages,key=ids.index) and item_pages[0]==members[0],f"{s['id']}: agenda targets must follow the chapter reading order")
            require(all(string(i.get("label")) for i in items),f"{s['id']}: agenda items need visible labels")
            last=ids.index(agenda)
        require([p for p in ids if compiled[p]["role"]=="agenda"]==[s["agenda"] for s in sections if s.get("agenda")],"undeclared or repeated chapter agenda")
    return {"version":1,"mode":src["mode"],"navigation":nav,"overview":src.get("overview"),"sections":deepcopy(sections),"pages":compiled}

def graph_screen(talk,graph):
    """A non-rendered handoff exposes native nodes and edge endpoints, but no rationale or notes."""
    return {"pages":[{"id":p["id"],"title":p["title"],"blocks":[{"anchor":b["anchor"]} for b in p["blocks"]],
            "content":{"nodes":[{"id":n["id"],"block":n["block"]} for n in graph["pages"][p["id"]]["nodes"]],
                       "edges":[{k:e[k] for k in ("from","to","relation")} for e in graph["pages"][p["id"]]["edges"]]}} for p in talk["pages"]]}

def default_rules(graph):
    q=lambda v:json.dumps(v,ensure_ascii=False)
    args=lambda xs:" ".join(q(t) for t in xs)
    statements=[]
    def rule(pred,*values):
        label=" / ".join((pred,*values))
        statements.append(f"(assert {q(label)} ({pred} {args(values)}))")
    for pid,page in graph["pages"].items():
        rule("role",pid,page["role"])
        for n in page["nodes"]:rule("node",pid,n["id"])
        for e in page["edges"]:rule("edge",pid,e["from"],e["to"])
        if page["section"]:rule("section",pid,page["section"])
        if page["subtitle"]:rule("subtitle",pid,page["subtitle"])
    ids=list(graph["pages"])
    for a,b in zip(ids,ids[1:]):rule("next",a,b)
    for s in graph["sections"]:
        if s.get("agenda"):rule("member",s["id"],s["agenda"])
    return statements

def _native_edges(path,order):
    """Resolve named, attached OOXML connectors against stable native shape IDs."""
    result={}
    with ZipFile(path) as z:
        pres=ET.fromstring(z.read("ppt/presentation.xml"))
        rel=ET.fromstring(z.read("ppt/_rels/presentation.xml.rels"))
        targets={x.get("Id"):x.get("Target") for x in rel}
        slides=[]
        for s in pres.findall(".//{*}sldId"):
            rid=next((v for k,v in s.attrib.items() if k.endswith("}id")),None)
            target=targets[rid]
            part=target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join("ppt",target))
            slide=ET.fromstring(z.read(part))
            if slide.get("show","1").lower() not in ("false","0"):slides.append(slide)
        if len(slides)!=len(order):raise InputError("native slide count differs from the specification")
        size=pres.find("{*}sldSz")
        def visible_top(shape):
            xf=shape.find("./{*}spPr/{*}xfrm")
            if xf is None or size is None:return True
            off,ext=xf.find("{*}off"),xf.find("{*}ext")
            if off is None or ext is None:return True
            x,y,w,h=int(off.get("x")),int(off.get("y")),int(ext.get("cx")),int(ext.get("cy"))
            return x<int(size.get("cx")) and y<int(size.get("cy")) and x+w>=0 and y+h>=0
        for pid,s in zip(order,slides):
            names={}
            node_text={}
            # Complex transformed groups cannot establish projected direction without a renderer.
            for sp in s.findall("./{*}cSld/{*}spTree/{*}sp"):
                nv=sp.find("./{*}nvSpPr/{*}cNvPr")
                if nv is not None and visible_top(sp) and nv.get("hidden","0").lower() not in ("true","1") and nv.get("name","").startswith("pptlogic.node."):
                    node=nv.get("name")[len("pptlogic.node."):]
                    names[nv.get("id")]=node
                    paragraphs=["".join(t.text or "" for t in p.findall(".//{*}t"))
                                for p in sp.findall("./{*}txBody/{*}p")]
                    node_text.setdefault(node,[]).append(paragraphs)
            links=set()
            usable=set()
            for cx in s.findall("./{*}cSld/{*}spTree/{*}cxnSp"):
                prop=cx.find("./{*}nvCxnSpPr/{*}cNvPr")
                if prop is None or not visible_top(cx) or prop.get("hidden","0").lower() in ("true","1"):continue
                if not prop.get("name","").startswith("pptlogic.edge."):continue
                st=cx.find(".//{*}stCxn")
                en=cx.find(".//{*}endCxn")
                if st is not None and en is not None and st.get("id") in names and en.get("id") in names:
                    a,b=names[st.get("id")],names[en.get("id")]
                    relname=prop.get("name")[len("pptlogic.edge."):]
                    line=cx.find("./{*}spPr/{*}ln")
                    if line is None or line.find("{*}noFill") is not None:continue
                    for endpoint,x,y in (("tailEnd",a,b),("headEnd",b,a)):
                        tip=line.find("{*}"+endpoint)
                        if tip is not None and tip.get("type") in ("triangle","stealth","arrow"):
                            links.add((x,y,relname))
                            usable.add((a,b))
                            usable.add((b,a))
            result[pid]=(usable,links,node_text)
    return result

def read_graph(graph,screen_json=None,pptx=None):
    from transition_screen import pptx_lines
    order=list(graph["pages"])
    require((screen_json is None)!=(pptx is None),"supply one independent screen or PPTX")
    native={}
    source={}
    if pptx is not None:
        lines=pptx_lines(pptx)
        require(len(lines)==len(order),"graph page count mismatch")
        display=dict(zip(order,lines))
        native=_native_edges(pptx,order)
    else:
        display=screens(screen_json["pages"])
        require(list(display)==order,"graph page identity or sequence mismatch")
        source={p["id"]:p for p in screen_json["pages"]}
    facts={k:[] for k in ("frame","node","edge","next","shown","role","section","subtitle","member")}
    # Untagged geometry/pictures or plain textual transcripts cannot establish an absence of arrows.
    if pptx is not None or any("edges" not in row.get("content",{}) for row in source.values()):
        facts["partial"]=["edge"]
    errors=[]
    def error(status,code,path,message,hint):
        errors.append(dict(status=status,code=code,path=path,message=message,hint=hint))
    def visible(pid,quote):
        return present(display[pid],quote)
    for a,b in zip(order,order[1:]):facts["next"].append((a,b))
    for pid,p in graph["pages"].items():
        for line in display[pid]:facts["shown"].append((pid,line))
        if visible(pid,p["title"]):
            facts["role"].append((pid,p["role"]))
            for f in p["frames"]:
                if (f,) not in facts["frame"]:facts["frame"].append((f,))
        else:error("failed","PAGE_TITLE",pid,"预期页标题未出现。","核对实际页序及标题。")
        if p.get("subtitle"):
            if visible(pid,p["subtitle"]):facts["subtitle"].append((pid,p["subtitle"]))
            else:error("failed","SUBTITLE",pid,"章节定位小标题缺失。","在标题或投影文字中保留本页章节定位。")
        if p["section"] and ((pid,p.get("subtitle")) in facts["subtitle"] or (not p.get("subtitle") and visible(pid,p["title"]))):facts["section"].append((pid,p["section"]))
        actual=source.get(pid,{}).get("content",{})
        node_rows=actual.get("nodes",[])
        unique([n["id"] for n in node_rows],f"{pid}.screen.nodes")
        bindings={n["id"]:n["block"] for n in node_rows}
        tagged,links,node_text=native.get(pid,(set(),set(),{}))
        for n in p["nodes"]:
            bound=True
            if n["id"] in node_text:
                boxes=node_text[n["id"]]
                bound=len(boxes)==1 and present(boxes[0],n["label"])
            if "nodes" in actual:
                index=bindings.get(n["id"])
                blocks=source[pid]["blocks"]
                bound=(type(index) is int and index==n["block"] and index<len(blocks)
                       and present([blocks[index]["anchor"]],n["anchor"]))
            if bound and visible(pid,n["anchor"]):
                facts["node"].append((pid,n["id"]))
            else:error("failed","NODE",f"{pid}.{n['id']}","节点绑定的可见文字缺失或归入了另一个组件。","对照实际组件、编号和文字。")
        observed={(e["from"],e["to"],e["relation"]) for e in actual.get("edges",[])}
        located_nodes={n for pg,n in facts["node"] if pg==pid}
        for a,b,k in (links if pptx else observed):
            if {a,b}<=located_nodes and a!=b and string(k):
                if (pid,a,b) not in facts["edge"]:facts["edge"].append((pid,a,b))
            else:error("failed","DANGLING_EDGE",pid,"实际关系包含未定位的端点。","将关系重新连接到同页存在的组件。")
        for e in p["edges"]:
            a,b,k=e["from"],e["to"],e["relation"]
            caption=visible(pid,e.get("witness"))
            ok=(a,b,k) in (links if pptx else observed)
            if (ok or caption) and {a,b}<=located_nodes:
                if (pid,a,b) not in facts["edge"]:facts["edge"].append((pid,a,b))
            else:
                uncertain=(pptx and (a,b) not in tagged) or (not pptx and "edges" not in actual)
                error("inconclusive" if uncertain else "failed","EDGE",f"{pid}.{a}→{b}",
                      "未能观察到登记方向和类型的组件关系。",
                      "屏显稿登记真实端点，PPTX用命名连接符或可读图注表示关系。")
    if graph["mode"]=="full":
        ov=graph["overview"]
        for s in graph["sections"]:
            ag=s.get("agenda")
            ok=(not ov or visible(ov,s["title"])) and (not ag or visible(ag,s["title"]))
            if not ok:error("failed","OVERVIEW",f"{ov}→{ag}","总目录与分目录缺少同一章节名称。","在两处使用可定位的同一章节名。")
            if not ag:continue
            for item in s.get("items",[]):
                if not (visible(ag,item["label"]) and visible(item["page"],item["label"])):
                    ok=False
                    error("failed","AGENDA",f"{ag}→{item['page']}","分目录条目未与正文的首个展开页对上。","条目使用正文标题或同页可见的小标题。")
            if ok:facts["member"].append((s["id"],ag))
    return facts,errors
