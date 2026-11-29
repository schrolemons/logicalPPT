"""Run independent acceptance stages and persist an input-bound verification receipt."""
import argparse
import hashlib
import json
import os
import posixpath
import sys
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from xml.etree import ElementTree as ET
from zipfile import ZipFile
from check_plan import ROOT, mermaid, normal, validate, visible_slides
from transition_contract import replay
from transition_screen import projected, read, screens
from pptlogic import compile_program, evaluate

def hash_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def xml_target(owner, target):
    return target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join(posixpath.dirname(owner),target))

def relationships(z, owner):
    folder,name=posixpath.split(owner)
    part=posixpath.join(folder,"_rels",name+".rels")
    return [] if part not in z.namelist() else list(ET.fromstring(z.read(part)))

def presentations_notes(path):
    output=[]
    with ZipFile(path) as z:
        pres="ppt/presentation.xml"
        rel={x.get("Id"):x.get("Target") for x in relationships(z,pres)}
        for entry in ET.fromstring(z.read(pres)).findall(".//{*}sldId"):
            rid=next(v for k,v in entry.attrib.items() if k.endswith("}id"))
            slide=xml_target(pres,rel[rid])
            if ET.fromstring(z.read(slide)).get("show","1").lower() in ("0","false"):continue
            notes=next((x.get("Target") for x in relationships(z,slide) if x.get("Type","").endswith("/notesSlide")),None)
            lines=[]
            if notes:
                for shape in ET.fromstring(z.read(xml_target(slide,notes))).findall(".//{*}sp"):
                    ph=shape.find(".//{*}ph")
                    if ph is None or ph.get("type")!="body":continue
                    for par in shape.findall(".//{*}p"):
                        val="".join(t.text or "" for t in par.findall(".//{*}t")).strip()
                        if val.startswith(("[补充备查]","[Sources]","[来源]")):break
                        lines.append(val)
            output.append(normal("".join(lines)))
    return output

def speech(plan,pptx,docx):
    with ZipFile(docx) as z:
        root=ET.fromstring(z.read("word/document.xml"))
        doc=normal("".join(t.text or "" for t in root.findall(".//{*}t")))
    notes=presentations_notes(pptx)
    errors=[];cursor=0
    for i,page in enumerate(plan["pages"]):
        script=normal(page.get("script",""))
        if not script:
            errors.append(f"SCRIPT: {page['id']} 缺少口播底本");continue
        if i>=len(notes) or script!=notes[i]:
            errors.append(f"NOTES: {page['id']} 备注与口播底本不符")
        heading=doc.find(normal(page["title"]),cursor)
        index=doc.find(script,heading+len(normal(page["title"]))) if heading>=0 else -1
        if index<0:errors.append(f"DOCX: {page['id']} 独立稿中缺少有序标题或正文")
        else:cursor=index+len(script)
    return errors

def save(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with NamedTemporaryFile(dir=path.parent,mode="w",encoding="utf8",delete=False) as f:
        json.dump(data,f,indent=2,ensure_ascii=False);f.write("\n")
        temp=f.name
    os.replace(temp,path)

HANDOFF_FILES = {
    "四问与词汇": ("四问.md",),
    "逐页制作提示": ("逐页制作提示.md", "设计要求.md"),
    "屏显底稿": ("screen.json",),
    "逐页口播": ("逐页口播.md",),
    "可执行规则": ("论文规则.pptl", "talk.pptlogic", "pptlogic.pyz"),
    "验证记录": ("底稿回执.json", "验证回执.json", "复验说明.md", "验证语言.md"),
}


def check_handoff(folder, plan_path):
    manifest = read(folder / "manifest.json")
    errors = []
    if manifest.get("plan_sha256") != hash_file(plan_path):
        errors.append("交接包与本轮底稿的指纹不同")
    for category, names in HANDOFF_FILES.items():
        for name in names:
            path = folder / name
            if not path.is_file() or path.stat().st_size == 0:
                errors.append(f"{category}：缺少 {name} 或文件为空")
            elif hash_file(path) != manifest["files"].get(name):
                errors.append(f"{category}：{name} 与导出清单不符")
    return errors


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("plan",type=Path)
    ap.add_argument("--profile",type=Path,default=ROOT/"profiles/default.json")
    ap.add_argument("--pptx",type=Path)
    ap.add_argument("--docx",type=Path)
    ap.add_argument("--receipt",type=Path,required=True)
    ap.add_argument("--graph",type=Path)
    ap.add_argument("--handoff",type=Path,help="复核导出交接包的产物类别和文件指纹")
    a=ap.parse_args()
    if bool(a.docx)!=bool(a.pptx):
        ap.error("成品检查需同时提供PPTX与DOCX；纯底稿检查省略两者。")
    inputs=[a.plan,a.profile,*sorted((ROOT/"scripts").rglob("*.py"))]
    if a.pptx:inputs.extend([a.pptx,a.docx])
    if a.handoff:
        protected = {a.handoff / name for names in HANDOFF_FILES.values() for name in names}
        protected.add(a.handoff / "manifest.json")
        outputs = {a.receipt.resolve()} | ({a.graph.resolve()} if a.graph else set())
        if outputs.intersection(path.resolve() for path in protected):
            ap.error("输出路径与交接材料冲突")
    if a.receipt.resolve() in [x.resolve() for x in inputs] or (a.graph and a.graph.resolve() in [x.resolve() for x in inputs+[a.receipt]]):
        ap.error("回执、依赖图和输入须使用不同路径")
    record={"time_utc":datetime.now(timezone.utc).isoformat(),"mode":"release" if a.pptx else "storyboard","hashes":{},"stages":[]}
    def stage(name,func):
        try:errors=func()
        except Exception as exc:errors=[f"{type(exc).__name__}: {exc}"]
        record["stages"].append({"name":name,"status":"failed" if errors else "passed","errors":errors})
        return not errors
    def transitions(name, display=None):
        try:
            rows=replay(plan, projected(display, screens(plan["pages"])) if display else None)
            errors=[error for row in rows for error in row["errors"]]
        except Exception as exc:
            rows=[]
            errors=[f"BRIDGE_INPUT: {exc}"]
        record["stages"].append({"name":name,"status":"failed" if errors else "passed",
                                 "errors":errors,"edges":rows})
    def verify_program():
        from content_graph import graph_screen
        program=compile_program(plan,profile=rules)
        if a.pptx:
            data=projected(a.pptx,screens(plan["pages"]))
            screen_doc=None
        else:
            screen_doc=graph_screen(plan,program["content_graph"])
            data=screens(screen_doc["pages"])
        result=evaluate(program,data,screen_doc=screen_doc,pptx=a.pptx)
        record["logic"]=result
        messages=[f"{r['path']}: {r['detail']}" for r in result["checks"] if not r["passed"]]
        for name in ("numeric_ranges","comparison_targets","evidence_scope"):
            messages.extend(f"{name}: {r['from']}→{r['to']}「{r['claim']}」{r['reason']}"
                            for r in result[name]["checks"] if r["status"]=="contradiction")
        logic=result["content_logic"]
        messages.extend(f"{r['code']}: {r.get('path') or r.get('line')} {r['message']}"
                        for r in logic["graph_issues"]+logic["errors"])
        messages.extend(f"RULE: {r.get('name','')} {r.get('detail','')}"
                        for r in logic["statements"] if r.get("status") in ("failed","inconclusive"))
        return messages or ([] if result["passed"] else [result["status"]])
    try:
        record["hashes"]={str(p):hash_file(p) for p in inputs}
        plan,rules=read(a.plan),read(a.profile)
        record["pages"]=len(plan["pages"])
        if a.handoff:
            stage("交接产物类别与完整性", lambda: check_handoff(a.handoff, a.plan))
        stage("论证底稿",lambda:validate(plan,rules))
        transitions("转场底稿屏显")
        if a.pptx:
            stage("实际投影",lambda:validate(plan,rules,visible_slides(a.pptx)))
            transitions("转场成品屏显",a.pptx)
            stage("双稿同步",lambda:speech(plan,a.pptx,a.docx))
        if "content_graph" in plan or "design" in plan or "source_lines" in plan:
            stage("内容规则与屏显复核",verify_program)
        else:
            record["logic"]={"status":"unassessed","reason":"旧底稿未登记content_graph；本回执仅覆盖已列出的基础检查。"}
        if a.graph and all(s["status"]=="passed" for s in record["stages"]):
            a.graph.parent.mkdir(parents=True,exist_ok=True)
            a.graph.write_text(mermaid(plan),encoding="utf8")
    except Exception as exc:
        record["stages"].append({"name":"读取输入","status":"failed","errors":[str(exc)]})
    record["passed"]=all(s["status"]=="passed" for s in record["stages"])
    save(a.receipt,record)
    for s in record["stages"]:print(s["name"],s["status"],*s["errors"][:4],sep=" | ")
    for k in ("numeric_ranges","comparison_targets","evidence_scope"):
        for row in record.get("logic",{}).get(k,{}).get("checks",[]):
            if row["status"]=="needs_review":
                print(f"REVIEW {k} {row['from']}→{row['to']}「{row['claim']}」{row['reason']}")
    return 0 if record["passed"] else 1

if __name__=="__main__":
    sys.exit(main())
