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
from design_rules import load_design


def visible_slide_numbers(deck):
    """Return PowerPoint's physical slide numbers in the order shown to the audience."""
    with ZipFile(deck) as package:
        part = "ppt/presentation.xml"
        links = {rel.get("Id"): rel.get("Target") for rel in relationships(package, part)}
        slides = ET.fromstring(package.read(part)).findall(".//{*}sldId")
        result = []
        for number, slide in enumerate(slides, 1):
            rid = next(value for key, value in slide.attrib.items() if key.endswith("}id"))
            root = ET.fromstring(package.read(xml_target(part, links[rid])))
            if root.get("show", "1").lower() not in ("0", "false", "off"):
                result.append(number)
    return result


def verify_method_figure(plan, deck, manifest, require_coverage=True, pdf_hash=None):
    if manifest is None or not manifest.is_file():
        message = "FIG_MANIFEST: 完整成品缺少方法图依据。将visuals.json放在底稿旁，或传入--visual-manifest。详见references/method-figures.md。"
        return {"passed":False, "status":"unassessed", "errors":[message]}
    from figure_evidence import verify
    report = verify(manifest, deck)
    if not report.get("passed") or not require_coverage:
        return report
    from visual_coverage import coverage
    errors = coverage(plan, read(manifest)["pages"], visible_slide_numbers(deck), pdf_hash)
    if errors:
        report["passed"] = False
        report["status"] = "failed"
        report["errors"].extend(errors)
    return report

def hash_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def xml_target(owner, target):
    return target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join(posixpath.dirname(owner),target))

def relationships(z, owner):
    folder,name=posixpath.split(owner)
    part=posixpath.join(folder,"_rels",name+".rels")
    return [] if part not in z.namelist() else list(ET.fromstring(z.read(part)))

def presentations_notes(path, include_sources=False):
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
                        if not include_sources and val.startswith(("[补充备查]","[Sources]","[来源]")):break
                        lines.append(val)
            output.append(normal("".join(lines)))
    return output

def speech(plan,pptx,docx):
    with ZipFile(docx) as z:
        root=ET.fromstring(z.read("word/document.xml"))
        doc=normal("".join(t.text or "" for t in root.findall(".//{*}t")))
    notes=presentations_notes(pptx)
    all_notes=presentations_notes(pptx,True) if any(p.get("provenance") for p in plan["pages"]) else []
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
        if page.get("provenance"):
            from provenance import lines,speech_sources
            if i>=len(all_notes) or any(normal(line) not in all_notes[i] for line in lines(page)):
                errors.append(f"ORIGIN_NOTES: {page['id']}备注缺少逐项来源或来源与底稿不符。")
            end = doc.find(normal(plan["pages"][i+1]["title"]),cursor) if i+1<len(plan["pages"]) else len(doc)
            section = doc[heading:end if end>=0 else len(doc)]
            if index<0 or any(normal(line) not in section for line in [page["provenance"]["legend"],*speech_sources(page)]):
                errors.append(f"ORIGIN_SCRIPT: {page['id']}独立稿需在对应小节注明本页出处及各句的归属。")
    return errors

def save(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with NamedTemporaryFile(dir=path.parent,mode="w",encoding="utf8",delete=False) as f:
        json.dump(data,f,indent=2,ensure_ascii=False);f.write("\n")
        temp=f.name
    os.replace(temp,path)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("plan",type=Path)
    ap.add_argument("--profile",type=Path,default=ROOT/"profiles/default.json")
    ap.add_argument("--pptx",type=Path)
    ap.add_argument("--docx",type=Path)
    ap.add_argument("--receipt",type=Path,required=True)
    ap.add_argument("--graph",type=Path)
    ap.add_argument("--source-scope",type=Path,help="独立于底稿冻结的原文范围清单，默认同目录source_scope.json")
    ap.add_argument("--paper",type=Path,help="核对清单原文短引的主论文，默认同目录paper.pdf或图形清单绑定的PDF")
    ap.add_argument("--visual-manifest",type=Path,help="实际放映中的论文插图、图形关系及阶段位置；默认查找底稿同目录的visuals.json")
    ap.add_argument("--geometry",type=Path,help="可选，渲染器测得并绑定当前PPTX指纹的文本范围")
    a=ap.parse_args()
    if a.geometry and not a.pptx:ap.error("--geometry需同时提供成品PPTX和DOCX")
    if bool(a.docx)!=bool(a.pptx):
        ap.error("成品检查需同时提供PPTX与DOCX；纯底稿检查省略两者。")
    inputs=[a.plan,a.profile,*sorted((ROOT/"scripts").rglob("*.py"))]
    snapshot = a.source_scope or a.plan.with_name("source_scope.json")
    if snapshot.is_file():
        inputs.append(snapshot)
    paper = a.paper or a.plan.with_name("paper.pdf")
    if paper.is_file():
        inputs.append(paper)
    visual = a.visual_manifest or a.plan.with_name("visuals.json")
    if a.pptx and (a.visual_manifest or visual.exists()):
        if visual.resolve() in {p.resolve() for p in (a.receipt, a.graph) if p}:
            ap.error("图形清单和输出文件须使用不同路径")
        if visual.is_file():
            inputs.append(visual)
            try:
                for entry in read(visual).get("pages", []):
                    for figure in entry.get("figures", []):
                        for key in ("pdf", "crop"):
                            if isinstance(figure.get(key), str):
                                dependency = (visual.parent / figure[key]).resolve()
                                if dependency.is_file() and dependency not in inputs:
                                    inputs.append(dependency)
            except (AttributeError, OSError, TypeError, ValueError):
                pass  # The figure checker will report the malformed manifest in the receipt.
    if a.pptx:inputs.extend([a.pptx,a.docx,ROOT/"scripts/measure_projection.ps1"])
    if a.geometry:inputs.append(a.geometry)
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
        stage("论证底稿",lambda:validate(plan,rules))
        transitions("转场底稿屏显")
        full = plan.get("content_graph", {}).get("mode") == "full"
        settings = load_design(plan.get("design", {}))
        needed = full and settings["visual.method_figure"]["value"]
        scope_needed = full and settings["argument.source_scope"]["value"]
        if scope_needed or needed:
            from source_scope import extracted, quotes, verify_snapshot
            def check_source():
                if not snapshot.is_file():
                    return ["SCOPE_FREEZE: 先按PDF登记独立的source_scope.json，可用--source-scope指定。"]
                source = read(snapshot)
                actual = paper if paper.is_file() else None
                if a.paper and not actual:
                    return [f"SCOPE_PDF: 无法读取指定的论文{a.paper}。"]
                if not actual:
                    actual = next((p for p in inputs if p.suffix.lower()==".pdf" and record["hashes"][str(p)]==source.get("pdf_sha256")),None)
                if not actual and a.pptx:
                    return ["SCOPE_PDF: 成品验收需提供当前论文核对原文引文。用--paper指定。"]
                errors = verify_snapshot(plan,source,{record["hashes"][str(actual)]} if actual else set(),check_branches=scope_needed,check_figures=needed)
                if scope_needed and actual and not errors:
                    errors += quotes(source,extracted(actual))
                record["source_scope"] = {"snapshot":str(snapshot),"pdf":str(actual) if actual else None,
                                          "pdf_quotes":"failed" if errors else "passed" if actual else "unassessed"}
                return errors
            stage("原文研究范围",check_source)
        if needed:
            from visual_coverage import visual_plan
            stage("论文选图与逐页读图任务",lambda:visual_plan(plan))
        if a.pptx:
            stage("实际投影",lambda:validate(plan,rules,visible_slides(a.pptx)))
            transitions("转场成品屏显",a.pptx)
            stage("双稿同步",lambda:speech(plan,a.pptx,a.docx))
            if full:
                from readability import verify as verify_readability
                record["readability"]=verify_readability(a.pptx,len(plan["pages"]),a.geometry)
                if record["readability"]["errors"]:
                    stage("投影可读性",lambda:record["readability"]["errors"])
                print("投影可读性 | "+record["readability"]["status"],*record["readability"]["review"][:3],sep=" | ")

            if needed or a.visual_manifest or visual.is_file():
                pdf_hash = read(snapshot).get("pdf_sha256") if needed and snapshot.is_file() else None
                record["visual_evidence"] = verify_method_figure(plan, a.pptx, visual, require_coverage=needed, pdf_hash=pdf_hash)
                result = record["visual_evidence"]
                stage("核心插图与机制图", lambda: [] if result.get("passed") else
                      (result.get("errors") or ["FIG_REVIEW: 核对方法插图、阶段标记与图中实体之间的连线。"]))
        elif plan.get("content_graph", {}).get("mode") == "full":
            record["visual_evidence"] = {"status":"unassessed", "reason":"免渲染底稿尚无真实投影可供验图。"}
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
    if a.pptx and "readability" in record:
        state=record["readability"]["status"]
        record["delivery_status"]="failed" if not record["passed"] else state
    save(a.receipt,record)
    for s in record["stages"]:print(s["name"],s["status"],*s["errors"][:4],sep=" | ")
    for k in ("numeric_ranges","comparison_targets","evidence_scope"):
        for row in record.get("logic",{}).get(k,{}).get("checks",[]):
            if row["status"]=="needs_review":
                print(f"REVIEW {k} {row['from']}→{row['to']}「{row['claim']}」{row['reason']}")
    return 0 if record["passed"] else 1

if __name__=="__main__":
    sys.exit(main())
