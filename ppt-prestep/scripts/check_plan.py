"""Validate a paper-talk storyboard without generating slides. Standard library only."""
import argparse
import importlib.util
import json
import sys
from pathlib import Path
from transition_screen import pptx_lines
import re
import unicodedata

ROOT = Path(__file__).resolve().parents[1]

def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))

def normal(text):
    return "".join(unicodedata.normalize("NFKC", text).split()).casefold()

def visible_slides(path):
    return ["\n".join(lines) for lines in pptx_lines(path)]

def missing(obj, fields):
    return [key for key in fields if not str(obj.get(key, "")).strip() or obj.get(key) in ([], {}, None)]

def validate(plan, rules, slides=None):
    projection=slides
    slides=None if projection is None else [normal(s) for s in projection]
    errors = []
    def fail(code, detail):
        errors.append(f"{code}: {detail}")
    questions = plan.get("answers", {})
    for q, fields in rules["questions"].items():
        answer = questions.get(q, {})
        for field in missing(answer, fields):
            fail("ANSWER", f"{q} 缺少{field}")
    terms = plan.get("terms", {})
    for key, term in terms.items():
        for field in missing(term, ["name","layer","definition","source"]):
            fail("TERM", f"{key} 缺少{field}")
    pages = plan.get("pages", [])
    if not pages:
        fail("EMPTY", "底稿没有页面")
    ids = {p["id"]: i for i,p in enumerate(pages)}
    if len(ids) != len(pages):
        fail("PAGE_ID", "页ID重复")
    if slides is not None and len(slides) != len(pages):
        fail("FILE_COUNT", "底稿和放映页数不同")
    seen, covered, running = set(), set(), 0
    for i,p in enumerate(pages):
        pid=p["id"]
        for f in missing(p,["title","claim","source","questions","blocks","relation"]):
            fail("PAGE", f"{pid} 缺少{f}")
        for q in p.get("questions",[]):
            if q not in rules["questions"]:
                fail("QUESTION", f"{pid} 引用未知问题{q}")
            covered.add(q)
        if p.get("relation") not in rules["relations"]:
            fail("LAYOUT", f"{pid} 页内关系未知")
        if i:
            edge=p.get("incoming",{})
            if edge.get("from")!=pages[i-1]["id"] or edge.get("type") not in rules["relations"] or not edge.get("reason"):
                fail("TRANSITION", f"{pid} 缺少可解释的相邻页交接")
        blocks=p.get("blocks",[])
        anchors=[p.get("title","")]
        for link in p.get("component_edges",[]):
            a,b=link.get("from"),link.get("to")
            if not (isinstance(a,int) and isinstance(b,int) and 0<=a<b<len(blocks) and link.get("type") in rules["relations"] and link.get("reason")):
                fail("COMPONENT_EDGE",f"{pid} 页内依赖端点、关系或理由无效")
        for block in blocks:
            if not block.get("anchor"):
                fail("BLOCK", f"{pid} 组件没有屏显锚点")
            anchors.append(block.get("anchor",""))
            if "attribution" in block:
                note = block["attribution"]
                if not isinstance(note, dict) or note.get("kind") not in ("paper", "external", "inference"):
                    fail("ATTRIBUTION", f"{pid} 的来源类型无效")
                else:
                    fields = ["source", "locator"]
                    if note["kind"] in ("external", "inference"):
                        fields.append("basis")
                    for field in fields:
                        if not isinstance(note.get(field), str) or not note[field].strip():
                            fail("ATTRIBUTION", f"{pid} 的 {note['kind']} 缺少 {field}")
            if slides is not None and i<len(slides):
                for t in block.get("defines",[])+block.get("uses",[]):
                    if t not in terms:
                        continue
                    aliases=[terms[t]["name"],*terms[t].get("aliases",[])]
                    if not any(normal(n) in slides[i] for n in aliases if n):
                        fail("TERM_VISIBLE",f"{pid} 词条{t}在投影上没有名称或已登记别名")
            for t in block.get("uses",[]):
                if t not in seen:
                    fail("BEFORE_DEF", f"{pid} 在定义之前使用{t}")
            for t in block.get("defines",[]):
                if t not in terms:
                    fail("UNKNOWN_TERM", f"{pid} 未登记词条{t}")
                elif any(k not in seen for k in terms[t].get("requires",[])):
                    fail("TERM_PREREQ", f"{pid} 定义{t}时缺少先修概念")
                seen.add(t)
        for e in p.get("handoffs",[]):
            # An architectural predecessor must have explicitly introduced or reused the
            # requested concept or its declared precursor, even if another page did.
            parent=e.get("from"); term=e.get("term"); precursor=e.get("precursor",term)
            if parent not in ids or ids[parent]>=i or term not in terms or precursor not in terms:
                fail("HANDOFF",f"{pid} 非法前置页或词条 {e}"); continue
            consumed={t for b in blocks for t in b.get("uses",[])+b.get("defines",[])}
            source_terms={t for b in pages[ids[parent]].get("blocks",[]) for t in b.get("defines",[])+b.get("uses",[])}
            if term not in consumed or precursor not in source_terms or (term!=precursor and precursor not in terms[term].get("requires",[])):
                fail("HANDOFF",f"{parent}→{pid} 缺少{term}或其已登记前身")
        if slides is not None and i < len(slides):
            for a in anchors:
                if a and normal(a) not in slides[i]:
                    fail("VISIBLE",f"{pid} 缺少投影文字「{a}」")
        seconds=p.get("seconds",0)
        if type(seconds) is not int or seconds<=0:
            fail("TIME",f"{pid} 时长无效")
        else:
            running+=seconds
    if rules.get("require_all_questions") and covered != set(rules["questions"]):
        fail("COVERAGE","四问未全部落到页面")
    budget = plan.get("budget")
    if "budget" in plan and (type(budget) is not int or budget <= 0 or running != budget):
        fail("TIME", f"逐页合计{running}秒，底稿预算为{budget}秒")
    if "design" in plan:
        from design_rules import load_design
        duration = load_design(plan["design"])["talk.seconds"]
        if duration["origin"] == "user" and budget != duration["value"]:
            fail("TIME", f"talk.seconds: 用户指定{duration['value']}秒，底稿预算为{budget}秒")
    for t in sorted(set(terms)-seen):
        fail("UNUSED",f"词库的{t}未落到任何定义")
    evidence=plan.get("evidence",[])
    if not evidence:
        fail("EVIDENCE","没有证据记录")
    for e in evidence:
        for field in missing(e,["claim","why","criterion","conditions","result","source","limit"]):
            fail("EVIDENCE",f"{e.get('page','?')} 缺少{field}")
        loc=e.get("page"); pre=e.get("motivated_on")
        if loc not in ids or pre not in ids or ids[pre]>ids[loc]:
            fail("MOTIVATION",f"{loc} 缺少事前评估理由")
        elif e.get("claim") not in plan.get("claims",{}) or not plan["claims"][e["claim"]].get("question") in covered:
            fail("CLAIM",f"{loc} 找不到所检验的研究主张")
        else:
            prior=[b.get("anchor") for b in pages[ids[pre]].get("blocks",[])]
            if e.get("reason_anchor") not in prior:
                fail("REASON_ANCHOR",f"{loc} 指标理由没有落在前置页面组件")
    for name in rules.get("checks", []):
        if not re.fullmatch(r"[a-z][a-z0-9_]*",name):
            fail("PROFILE",f"无效检查器名{name}"); continue
        file=ROOT/"scripts"/"checks"/(name+".py")
        spec=importlib.util.spec_from_file_location("prestep_"+name,file)
        module=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        if hasattr(module,"check"):
            errors.extend(module.check(plan,rules))
        if hasattr(module,"check_projection"):
            errors.extend(module.check_projection(plan,projection))
        elif hasattr(module,"check_display"):
            errors.extend(module.check_display(plan,slides))
    return errors

def mermaid(plan):
    def label(v):
        return str(v).replace('"','＂').replace('|','／').replace('\n',' ')
    lines=['flowchart TD']
    pages=plan['pages']
    names={p['id']:f'P{i+1}' for i,p in enumerate(pages)}
    for p in pages:
        lines.append(f'  {names[p["id"]]}["{label(p["title"])}"]')
    for p in pages[1:]:
        e=p['incoming']
        lines.append(f'  {names[e["from"]]} -->|"{label(e["type"]+"："+e["reason"])}"| {names[p["id"]]}')
        for h in p.get('handoffs',[]):
            lines.append(f'  {names[h["from"]]} -.->|"{label(h["term"])}"| {names[p["id"]]}')
    return '\n'.join(lines)+'\n'

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("plan",type=Path)
    ap.add_argument("--profile",type=Path,default=ROOT/"profiles/default.json")
    ap.add_argument("--pptx",type=Path)
    ap.add_argument("--graph",type=Path)
    args=ap.parse_args()
    try:
        plan=read(args.plan)
        errors=validate(plan,read(args.profile),visible_slides(args.pptx) if args.pptx else None)
        from transition_contract import replay
        from transition_screen import projected, screens
        passes=[replay(plan)]
        if args.pptx:
            passes.append(replay(plan, projected(args.pptx, screens(plan["pages"]))))
        errors.extend(msg for rows in passes for row in rows for msg in row["errors"])
        if errors:
            print('\n'.join(errors)); return 1
        if args.graph:
            args.graph.write_text(mermaid(plan),encoding="utf8")
        print(f"PASS | {len(plan['pages'])} pages | {len(plan['terms'])} terms | {len(plan['evidence'])} evidence records")
        return 0
    except (KeyError,ValueError,TypeError,AttributeError,OSError) as exc:
        print("INPUT:",exc); return 2

if __name__=="__main__":
    sys.exit(main())
