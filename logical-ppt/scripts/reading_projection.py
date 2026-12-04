"""Project argument-bearing statements. Keep titles, table cells and credits in their own media."""
import re
from meeting_patterns import RECIPES, check_instance

def normalize(s):
    return re.sub(r"[\s。:：|｜]+","",s or "")

def project(levels,plan):
    for page in plan.get("deck",{}).get("pages",[]):
        for comp in page.get("components",[]):
            key=f"page:{page['id']}/component:{comp['id']}";level=levels[key]
            cells={s["id"] for s in comp.get("clauses",[]) if s.get("cell")}
            source=plan.get("canvasNotes",{}).get("referenceOnly",{}).get(key,[])
            title=comp.get("title","")
            removed={n["id"] for n in level["nodes"] if n["id"] in cells or n["id"] in source or
                     (len(level["nodes"])>1 and normalize(n["screen"])==normalize(title))}
            if not removed:continue
            nodes={n["id"]:n for n in level["nodes"] if n["id"] not in removed}
            level["readingContext"]={"title":title,"references":[n["screen"] for n in level["nodes"] if n["id"] in source]}
            level["nodes"]=list(nodes.values())
            edges={e["id"]:e for e in level["edges"] if e["from"] in nodes and e["to"] in nodes}
            level["edges"]=list(edges.values())
            groups=[]
            for d in level["diamonds"]:
                bindings=[b for b in d["bindings"] if b["node"] in nodes]
                if len(bindings)<2:continue
                ids=[i for i in d["edgeIds"] if i in edges]
                pairs=[(edges[i]["from"],edges[i]["to"]) for i in ids]
                if len(bindings)!=len(d["bindings"]):
                    if d["label"] in RECIPES:
                        try:check_instance("paragraph",d["label"],bindings,pairs)
                        except ValueError:continue
                    elif d["label"]=="推进" and set(pairs)==set(zip([b["node"] for b in bindings],[b["node"] for b in bindings][1:])):
                        bindings=[{**b,"role":"推进对象" if i==0 else "步骤","side":"from" if i==0 else "to"} for i,b in enumerate(bindings)]
                    elif d["label"]=="对比" and all(b["role"]=="对比方向" for b in bindings):pass
                    else:continue
                groups.append({**d,"bindings":bindings,"edgeIds":ids})
            level["diamonds"]=groups
            kept={d["id"] for d in groups};incoming={e["to"] for e in edges.values()}
            entries=[e for e in level.get("contextEdges",[]) if e["to"] in nodes]
            linked={e["to"] for e in entries}
            if "contextQuestion" in level:
                for nid,n in nodes.items():
                    if nid not in incoming|linked:
                        entries.append({"id":"entry."+nid,"from":"@scope","to":nid,"type":"段落主题","label":"正文",
                                        "reason":"本段围绕“"+title+"”展开。","hook":level["contextQuestion"],
                                        "fromPort":"hook","toPort":"goal","answerQuote":n["screen"]})
            level["contextEdges"]=entries
            for n in nodes.values():
                n["memberships"]=[b for b in n["memberships"] if b["diamond"] in kept]
                for m in n["memberships"]:
                    dg=next(d for d in groups if d["id"]==m["diamond"]);b=next(b for b in dg["bindings"] if b["node"]==n["id"]);m["role"]=b["role"]
                if not n["memberships"]:n["position"]="正文"
                n["links"]["incoming"]=[{"edge":e["id"],"node":e["from"]} for e in [*level["edges"],*entries] if e["to"]==n["id"]]
                n["links"]["outgoing"]=[{"edge":e["id"],"node":e["to"]} for e in level["edges"] if e["from"]==n["id"]]
