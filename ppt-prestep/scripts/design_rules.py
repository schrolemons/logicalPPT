"""Resolve an explicit design brief against named defaults, then produce a production brief."""
import argparse
from pathlib import Path
import json
import re
from fractions import Fraction
from transition_screen import InputError,read,save,string
from content_graph import default_rules

ROOT=Path(__file__).resolve().parents[1]
def load_design(design):
    defaults=read(ROOT/"profiles/design-default.json")
    if not isinstance(design,dict):raise InputError("design must be an object")
    if set(design)-{"request","requirements","methods"}:raise InputError("design: unknown top-level property")
    seen=set()
    rows=design.get("requirements",[])
    if not isinstance(rows,list):raise InputError("design.requirements must be an ordered list")
    decisions={k:{**v,"origin":"template"} for k,v in defaults.items()}
    for i,item in enumerate(rows):
        if not isinstance(item,dict):raise InputError(f"requirements[{i}]: expected an object")
        key=item.get("id")
        if not string(key) or key in seen:raise InputError(f"requirements[{i}]: empty or conflicting ID {key}")
        seen.add(key)
        if not string(item.get("request")):raise InputError(f"{key}: quote the user's requirement or give its precise formulation")
        if set(item)-{"id","request","value","source"}:raise InputError(f"{key}: unknown requirement field")
        base=defaults.get(key)
        if base and "value" in base:
            v=item.get("value")
            if "source" in item or type(v)!=type(base["value"]) or (isinstance(v,str) and not string(v)) or (key=="talk.seconds" and v<=0):
                raise InputError(f"{key}: expected a {type(base['value']).__name__} setting of the same kind as the default")
            value={"value":v}
        else:
            if not base and not key.startswith("user."):raise InputError(f"{key}: unknown default; prefix new rule IDs with user.")
            lines=item.get("source")
            if "value" in item or not isinstance(lines,list) or not lines or not all(string(s) for s in lines):
                raise InputError(f"{key}: provide nonempty .pptl source lines for the replacement rule")
            value={"source":lines}
        decisions[key]={**value,"origin":"user","request":item["request"],"replaces":base}
    methods=design.get("methods",[])
    if not isinstance(methods,list) or not all(isinstance(m,dict) and all(string(m.get(k)) for k in ("name","purpose")) for m in methods):
        raise InputError("methods: each chosen method requires a name and purpose")
    for i,m in enumerate(methods):
        if ("page" in m)!=("anchor" in m) or any(k in m and not string(m[k]) for k in ("page","anchor","rule_id")):
            raise InputError(f"methods[{i}]: a screen binding needs a page and an exact anchor")
        if "rule_id" in m and not decisions.get(m["rule_id"],{}).get("source"):
            raise InputError(f"methods[{i}].rule_id: expected the ID of an effective executable rule")
    return decisions

def resolve_rules(design,graph):
    decisions=load_design(design)
    statements=default_rules(graph)
    for key,v in decisions.items():
        if "source" in v:
            statements.extend(v["source"])
        if v.get("template")=="four_frames" and graph["mode"]=="full":
            for frame in ("Q1","Q2","Q3","Q4"):
                statements.append(f'(assert "四问覆盖 {frame}" (frame "{frame}"))')
    methods=[]
    for m in design.get("methods",[]):
        method={**m,"verification":"reader_review"}
        if m.get("page"):
            pid=m["page"]
            if pid not in graph["pages"]:raise InputError(f"method {m['name']}: unknown page {pid}")
            q=lambda x:json.dumps(x,ensure_ascii=False)
            statements.append(f'(assert {q(m["name"]+"的屏显依据")} (shown {q(pid)} {q(m["anchor"])}))')
            method["verification"]="screen_witness"
        if m.get("rule_id"):method["verification"]="executable_rule_and_screen_witness" if m.get("page") else "executable_rule"
        methods.append(method)
    decisions["methods"]={"origin":"user" if methods else "template","bindings":methods}
    return {"decisions":decisions,"source_lines":statements}

def design_brief(design):
    ds=load_design(design)
    out=["# 制作任务",str(design.get("request") or "依据所给论文制作中文课题组精读分享。"),"## 生效要求"]
    for key,d in ds.items():
        desc=d.get("request",d.get("purpose",""))
        value=d.get("value",d.get("template","自定义逻辑式"))
        out.append(f"- {key}（{'用户指定' if d['origin']=='user' else '内置默认'}）　{value}。{desc}")
    if design.get("methods"):
        out.append("## 用户指定的方法")
        for m in design["methods"]:
            binding="　".join(x for x in [m.get("rule_id"),(m["page"]+"「"+m["anchor"]+"」") if m.get("page") else None] if x)
            out.append(f"- {m['name']}　{m['purpose']}　"+(f"核验依据为{binding}。" if binding else "编排后绑定页内依据或规则；当前列入读屏复核。"))
    out.extend(["## 编排任务","先阅读论文并回答四问。按生效要求安排章节、术语、组件和页间关系；把用户给定的设计与方法保存在talk.design。检查所选方法的来源和适用条件，给论断配原文证据。以脚本的诊断为依据修订。将通过的内容交给所选制作技能。"])
    return "\n\n".join(out)+"\n"

def parse_duration(text):
    """Accept minutes (including fractions written as decimals) or minutes:seconds."""
    if re.fullmatch(r"[0-9]+:[0-5][0-9]", text):
        minutes, seconds = map(int, text.split(":"))
        total = minutes * 60 + seconds
    elif re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", text):
        total = Fraction(text) * 60
    else:
        raise argparse.ArgumentTypeError("时长请写为分钟（如8.5）或分:秒（如8:30）")
    if total <= 0 or int(total) != total:
        raise argparse.ArgumentTypeError("时长须为正整数秒")
    return int(total)


def with_duration(design, seconds):
    load_design(design)
    rows = [row for row in design.get("requirements", []) if row["id"] != "talk.seconds"]
    rows.append({"id": "talk.seconds", "value": seconds,
                 "request": f"本次讲解用时{seconds // 60}分{seconds % 60}秒"})
    return {**design, "requirements": rows}


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("design",type=Path,nargs="?",help="可选，沿用已有设计")
    ap.add_argument("--duration",type=parse_duration,help="总时长，以分钟或分:秒指定")
    ap.add_argument("out",type=Path)
    args=ap.parse_args()
    ds=read(args.design) if args.design else {}
    if args.duration is not None:
        ds=with_duration(ds,args.duration)
    text=design_brief(ds)
    args.out.mkdir(parents=True,exist_ok=False)
    save(args.out/"design.json",ds)
    save(args.out/"生效要求.json",load_design(ds))
    (args.out/"制作任务.md").write_text(text,encoding="utf8")
