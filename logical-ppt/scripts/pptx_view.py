"""Export visible PowerPoint content to a read-only logicalPPT graph or portable HTML."""
import argparse
import base64
import hashlib
import io
import json
import re
from pathlib import Path
from copy import deepcopy
from discourse_units import flatten, source_units, merge_units
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE as ShapeType
from PIL import Image

VIEW = Path(__file__).resolve().parents[1] / "tree-view"
CLAUSE = re.compile(r"[^。！？；\n\v]+[。！？；]?")
VERB_NOUN_SUFFIXES = ("器", "模块", "模型", "开销", "误差", "目标", "成本", "过程", "条件", "端", "函数", "空间", "结果", "时间", "分布", "率", "器")
def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def picture(shape):
    with Image.open(io.BytesIO(shape.image.blob)) as img:
        w, h = img.size
        bounds = (round(w * shape.crop_left), round(h * shape.crop_top),
                  round(w * (1 - shape.crop_right)), round(h * (1 - shape.crop_bottom)))
        if bounds != (0, 0, w, h):
            img = img.crop(bounds)
        img.thumbnail((1600, 1200))
        buffer = io.BytesIO()
        img.save(buffer, "PNG")
        return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")

def _indexed_chunks(text):
    parts=[]
    for match in CLAUSE.finditer(text):
        part=match.group().strip()
        if not part:continue
        if parts and all(c in "”’）)]】》" for c in part):parts[-1]+=part
        else:parts.append(part)
    return parts

def split_lines(text):
    return [flatten(text[a:b]) for a,b,_ in source_units(text)]

def term_index(profile):
    lex = {"nouns": {}, "verbs": {}, "figures": {}}
    def add(bucket, prefix, words, kind=None):
        used = {item["word"] for item in lex[bucket].values()}
        for word in words:
            if word and word not in used:
                entry = {"word": word}
                if kind:
                    entry["type"] = kind
                lex[bucket][f"{prefix}{len(used)+1:02}"] = entry
                used.add(word)
    add("nouns", "n", profile.get("nouns", []))
    for kind, words in profile.get("verbs", {}).items():
        add("verbs", "v", words.split() if isinstance(words,str) else words, kind)
    terms = {item["word"]: (prefix, key) for bucket, prefix in (("verbs","v"),("nouns","n"))
             for key, item in lex[bucket].items()}
    pattern = re.compile("|".join(map(re.escape, sorted(terms, key=len, reverse=True)))) if terms else None
    return lex, terms, pattern

def tokens(text, terms, pattern):
    pos, out = 0, []
    for match in pattern.finditer(text) if pattern else ():
        kind, key = terms[match.group()]
        if kind == "v" and text[match.end():].startswith(VERB_NOUN_SUFFIXES):
            continue
        if match.start() > pos:
            out.append(text[pos:match.start()])
        out.append({kind: key})
        pos = match.end()
    if pos < len(text):
        out.append(text[pos:])
    return out

def edge(a, b, kind, why=""):
    return {"from": a, "to": b, "type": kind, "answer": why}

def make_component(slide, page_no, position, title, refs, lex, terms, pattern, profile):
    ident = f"p{page_no}c{position}"
    comp = {"id": ident, "title": title, "clauses": [], "figures": [], "tables": [], "edges": []}
    shapes = {s.shape_id: s for s in slide.shapes}
    def add_text(text, ref, role="屏显原文"):
        annotations = profile.get("clause_relations", {}).get(f"{page_no}:{ref}", [])
        bounds=source_units(text)
        offset=0
        occurrence=len(comp["clauses"])
        for chunk in _indexed_chunks(text):
            index=text.find(chunk,offset)
            if index < 0:
                raise ValueError(f"P{page_no} 形状{ref} 无法在原文定位文本。")
            offset=index+len(chunk)
            for junit,(ustart,uend,kind) in enumerate(bounds):
                lo,hi=max(index,ustart),min(offset,uend)
                if lo>=hi:
                    continue
                sentence=text[lo:hi]
                spans = [sentence]
                joins = []
                for separator, relation in annotations:
                    matches = [j for j, part in enumerate(spans) if separator in part]
                    if not matches:
                        continue
                    if len(matches) != 1:
                        raise ValueError(f"分句界标不唯一：P{page_no} 形状{ref} {separator}")
                    j = matches[0]
                    left, right = spans[j].split(separator, 1)
                    first = left + separator[:1]
                    second = separator[1:] + right
                    if not first.strip() or not second.strip():
                        raise ValueError(f"分句缺一端：{separator}")
                    spans[j:j+1] = [first, second]
                    joins.insert(j, relation)
                prev = None
                for j, part in enumerate(spans):
                    cid = f"{ident}s{len(comp['clauses'])+1}"
                    comp["clauses"].append({"id": cid, "text": part, "tokens": tokens(part,terms,pattern),
                                            "role": role, "origin": f"P{page_no:02} · 形状{ref}", "_unit":(occurrence,junit),
                                            "_whole":flatten(text[ustart:uend]), "unitKind":kind})
                    if prev:
                        comp["edges"].append(edge(prev, cid, joins[j-1]))
                    prev = cid
    for ref in refs.split():
        shape_id, _, row_index = ref.partition("@")
        shape = shapes[int(shape_id)]
        if shape.has_table:
            rows = [[c.text for c in row.cells] for row in shape.table.rows]
            selected = [rows[int(row_index)]] if row_index else rows[1:]
            comp["tables"].append([rows[0], *selected])
            for row in selected:
                first = len(comp["clauses"])
                for head, cell in zip(rows[0],row):
                    offset=len(comp["clauses"])
                    add_text(cell,ref,head)
                    for clause in comp["clauses"][offset:]:
                        clause["cell"]={"row":row[0],"column":head}
                cells = comp["clauses"][first:]
                rule = profile.get("table_relations", {}).get(f"{page_no}:{shape_id}")
                if cells and rule:
                    challenge = [x for x in cells if x["role"]==rule[0]]
                    answer = [x for x in cells if x["role"]==rule[1]]
                    if challenge and answer:
                        comp["edges"].append(edge(challenge[-1]["id"],answer[0]["id"],rule[2]))
        elif shape.shape_type == ShapeType.PICTURE:
            key = f"p{page_no}f{shape_id}"
            label = profile.get("figures", {}).get(f"{page_no}:{shape_id}",shape.name)
            lex["figures"][key] = {"word":label,"locator":f"第{page_no:02}页 · 形状{shape_id}","src":picture(shape)}
            lex["figures"][key]["parts"]=read_regions(slide,shape,f"{page_no}:{shape_id}",profile)
            comp["figures"].append(key)
        elif shape.has_text_frame:
            add_text(shape.text, ref, "要点名" if shape.text.strip() == title else "屏显原文")
    # Label -> explanation only when an explicit printed label is immediately followed by body copy.
    clauses = comp["clauses"]
    for a,b in zip(clauses,clauses[1:]):
        if a["role"]=="要点名" and b["role"]=="屏显原文":
            comp["edges"].append(edge(a["id"], b["id"], "解释要点"))
    comp["edges"].extend(profile.get("paragraph_edges",{}).get(ident,[]))
    comp["peerGroups"]=profile.get("paragraph_peers",{}).get(ident,[])
    return comp

def read_regions(slide, shape, key, profile):
    from tree_visual import rect_ok
    boxes={s.shape_id:s for s in slide.shapes}
    regions={}
    for n, entry in enumerate(profile.get("visual_review", {}).get(key, []),1):
        label, box, links, *review = entry
        if not rect_ok(box):
            raise ValueError(f"{key} {label} 定位框错误")
        refs=[]
        for shape_id, quote in links:
            target=boxes[shape_id]
            if not target.has_text_frame or not quote or quote not in target.text:
                raise ValueError(f"{key} {label} 旁文没有这段原话：{quote}")
            dx=max(0, target.left-shape.left-shape.width, shape.left-target.left-target.width)
            dy=max(0, target.top-shape.top-shape.height, shape.top-target.top-target.height)
            refs.append({"quote":quote, "shape":shape_id, "gapCm":round((dx*dx+dy*dy)**0.5/360000,2)})
        status=review[0] if review else "对应"
        if not refs and status!="缺说明":
            raise ValueError(f"{key} {label} 没有屏显依据")
        regions[f"r{n}"]={"label":label,"box":box,"links":refs,"status":status,"reason":review[1] if review else ""}
    return regions

def fold_branch(page, spec):
    target=next(c for c in page["components"] if c["id"]==spec["into"])
    members=set(spec["members"])
    old=[c for c in page["components"] if c is target or c["id"] in members]
    clauses={s["id"]:s for c in old for s in c["clauses"]}
    new=[]
    for i,definition in enumerate(spec["clauses"],1):
        quotes=definition["parts"]
        if any(k not in clauses or quote not in clauses[k]["text"] for k,quote in quotes):
            raise ValueError("合并展示须引用原组件可见文字。")
        new.append({"id":target["id"]+"s"+str(i),"text":"　".join(q for _,q in quotes),"title":definition["title"],
                    "goal":definition["goal"],"opens":{"next":{"need":definition["hook"]}},
                    "role":definition["title"],"origin":"、".join(dict.fromkeys(clauses[k]["origin"] for k,_ in quotes)),
                    "sourceClauses":[{"id":k,"quote":q,"origin":clauses[k]["origin"]} for k,q in quotes]})
    target["clauses"]=new;target["edges"]=[{**edge(new[0]["id"],s["id"],s["title"]),"reason":reason}
                                         for s,reason in zip(new[1:],spec["reasons"],strict=True)]
    target["foldedComponents"]=spec["members"]
    page["components"]=[c for c in page["components"] if c["id"] not in members]
    def remap(k):return target["id"] if k in members else k
    remapped={}
    for e in page["edges"]:
        a,b=remap(e["from"]),remap(e["to"])
        if a!=b:remapped[(a,b)]={**e,"from":a,"to":b}
    page["edges"]=list(remapped.values())

def extract(source, profile):
    deck = Presentation(source)
    if profile and (source.name != profile.get("source") or len(deck.slides) != len(profile["slides"])
                    or profile.get("sha256") != hashlib.sha256(source.read_bytes()).hexdigest()):
        raise ValueError("页卡索引与PPTX文件指纹不一致。")
    lex, terms, pattern = term_index(profile)
    pages = []
    for i, slide in enumerate(deck.slides,1):
        raw = {s.shape_id:s for s in slide.shapes}
        src = next((s.text for s in slide.shapes if s.has_text_frame and
                    s.text.lower().startswith(("source:", "来源："))), "")
        tit = slide.shapes.title
        if profile:
            title = raw[2].text
            role,goal,groups,relations = profile["slides"][i-1]
        else:
            title = tit.text if tit is not None else f"第{i}页"
            role,goal,relations = "原页", "", []
            groups = [(s.name,str(s.shape_id)) for s in slide.shapes if
                      (s.has_table or s.shape_type==ShapeType.PICTURE or (s.has_text_frame and s.text.strip()))
                      and (tit is None or s.shape_id != tit.shape_id)]
        comps = [make_component(slide,i,k,name,refs,lex,terms,pattern,profile)
                 for k,(name,refs) in enumerate(groups,1)]
        for c in comps:
            if c["tables"]:
                c["tableAxes"]=[table[0] for table in c["tables"]]
        connections = []
        for rel in relations:
            pair,kind = rel.split(" ",1)
            a,b = map(int,pair.split(">"))
            connections.append(edge(comps[a-1]["id"],comps[b-1]["id"],kind))
        shared_tables={}
        for n,(_,refs) in enumerate(groups):
            for token in refs.split():
                if "@" in token:
                    ident=int(token.split("@")[0])
                    shared_tables.setdefault(ident,[]).append(comps[n]["id"])
        peer_groups=[{"axis":"、".join(c.text for c in raw[sid].table.rows[0].cells),"members":members}
                     for sid,members in shared_tables.items() if len(members)>1]
        pages.append({"relationGroups":profile.get("graph_groups",{}).get(f"p{i}",[]),"peerGroups":peer_groups,"id":f"p{i}","title":title.replace("\v"," ").replace("\n"," · "),"role":role,
                      "goal":goal,"source":src,"components":comps,"edges":connections})
    for page in pages:
        spec=profile.get("view_edits",{}).get(page["id"],{})
        if "fold" in spec:
            fold_branch(page,spec["fold"])
            for c in page["components"]:
                if c.get("foldedComponents"):
                    for clause in c["clauses"]:clause["tokens"]=tokens(clause["text"],terms,pattern)
    links = [edge(f"p{a}",f"p{b}",kind,why) for a,b,kind,why in profile.get("links",[])]
    if not profile:
        links = [edge(a["id"],b["id"],"原页序") for a,b in zip(pages,pages[1:])]
    notes=deepcopy(profile.get("canvasNotes",{}))
    for page in pages:
        for comp in page["components"]:
            merge_units(comp,notes,"page:"+page["id"]+"/component:"+comp["id"],lambda s:tokens(s,terms,pattern))
    from reading_aids import is_aid
    for page in pages:
        for comp in page["components"]:
            kept=[s for s in comp["clauses"] if not is_aid(s.get("text"),s.get("unitKind"))]
            ids={s["id"] for s in kept};comp["clauses"]=kept
            comp["edges"]=[e for e in comp["edges"] if e["from"] in ids and e["to"] in ids]
    from shape_figures import attach
    for figure in profile.get("shapeFigures",[]):
        page=next(p for p in pages if p["id"]==figure["page"])
        attach(page,lex,figure)
    for page in pages:
        for comp in page["components"]:
            reviewed=profile.get("reviewedParagraphEdges",{}).get(comp["id"])
            if reviewed is None:continue
            valid={s["id"] for s in comp["clauses"]};seen=set()
            for link in reviewed:
                pair=(link["from"],link["to"])
                if not set(pair)<=valid or pair in seen or pair[0]==pair[1] or not link.get("reason"):
                    raise ValueError(f"{comp['id']} 段落连线缺少原文节点、理由或方向不唯一。")
                seen.add(pair)
            comp["edges"]=deepcopy(reviewed)
    return {"view":"pptx","paper":{"title":profile.get("title",source.stem),"file":source.name},
            "canvasNotes":notes,"lexicon":lex,"deck":{"pages":pages,"edges":links,"relationGroups":profile.get("graph_groups",{}).get("deck",[])}}

def offline(plan, path):
    html = (VIEW / "index.html").read_text("utf8").replace('<link rel="stylesheet" href="/view.css">',
        "<style>"+(VIEW/"view.css").read_text("utf8")+"</style>")
    from canvas_model import compile_model
    scripts=["vendor/dagre.min.js","wire-router.js","logic-canvas.js","view.js"]
    js="\n;\n".join((VIEW/name).read_text("utf8") for name in scripts)
    for name in scripts:
        html=html.replace(f'<script src="/{name}" defer></script>',"")
    payload = json.dumps({"plan":plan,"logic":compile_model(plan)},ensure_ascii=False).replace("<","\\u003c")
    html = html.replace('<script src="/view.js" defer></script>',"")
    html = html.replace("</body>",'<script type="application/json" id="embedded">'+payload+
                         "</script><script>"+js+"</script></body>")
    path.write_text(html,encoding="utf8")

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pptx",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--map",type=Path)
    p.add_argument("--html",type=Path)
    p.add_argument("--logic-json",type=Path,help="输出与画布共用的AI逻辑图JSON。")
    args = p.parse_args()
    plan = extract(args.pptx,read_json(args.map) if args.map else {})
    args.output.write_text(json.dumps(plan,ensure_ascii=False),encoding="utf8")
    if args.logic_json:
        from canvas_model import compile_model
        args.logic_json.write_text(json.dumps(compile_model(plan),ensure_ascii=False,indent=2),encoding="utf8")
    if args.html:
        offline(plan,args.html)
