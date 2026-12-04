"""Low-context authoring and bounded diagnostics. All expansions go through the normal compiler."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys
from transition_screen import InputError, read
from pptlogic import compile_program

FORMAT = "logicalPPT-draft/1"
HELP = {
    "EXAMPLE":"references/sentence-patterns.md","SENTENCE": "references/sentence-patterns.md", "ORIGIN": "references/sentence-patterns.md",
    "SECTION": "references/native-content.md", "ARG": "references/visible-arguments.md",
    "SCOPE": "references/source-scope.md", "BRANCH": "references/source-scope.md",
    "FACTOR": "references/source-scope.md", "FIG": "references/method-figures.md",
    "EDGE": "references/native-content.md", "TRANS": "references/transition-contract.md"
}


def catalog(pages, compact):
    result = {}
    for p in pages:
        pid = p["id"]
        if not isinstance(pid,str) or pid+".title" in result:
            raise InputError("DRAFT_PAGE: 每页需要唯一的文本id。")
        for field in ("title","source","claim"):
            result[pid+"."+field]=p[field]
        for i, b in enumerate(p["blocks"]):
            result[f"{pid}.b{i}"] = b if compact and isinstance(b,str) else b["anchor"]
    if not all(isinstance(v,str) for v in result.values()):
        raise InputError("DRAFT_TEXT: 标题、来源、主张和屏显正文均需文本。")
    return result


def visit(value, fn):
    mapped = fn(value)
    if mapped is not value:
        return mapped
    if isinstance(value,dict):
        return {k:visit(v,fn) for k,v in value.items()}
    if isinstance(value,list):
        return [visit(v,fn) for v in value]
    return value


def convert(value, packing):
    work=deepcopy(value)
    if packing:
        if "draft_format" in work:
            raise InputError("DRAFT_FORMAT: pack接收展开后的talk.json。")
        work["draft_format"]=FORMAT
    elif work.pop("draft_format",None)!=FORMAT:
        raise InputError("DRAFT_FORMAT: expand接收logicalPPT-draft/1。")
    words=catalog(work["pages"],not packing)
    ids={}
    for key,word in words.items():
        if len(word)>=16:
            ids.setdefault(word,key)

    def change(v):
        if packing and isinstance(v,str) and v in ids:
            return {"$unit":ids[v]}
        if not packing and isinstance(v,dict) and "$unit" in v:
            key=v["$unit"]
            if set(v)!={"$unit"} or not isinstance(key,str) or key not in words:
                raise InputError(f"DRAFT_REF: 未定义的单元{key}。使用p06.b2或p06.source等已写出的正文标识。")
            return words[key]
        return v

    # The dictionary retains literal definitions; every other field may cite those definitions.
    for page in work["pages"]:
        for field in set(page)-{"id","blocks","source","title","claim"}:
            page[field]=visit(page[field],change)
        blocks=[]
        for b in page["blocks"]:
            if packing and isinstance(b,dict) and set(b)=={"anchor","uses","defines"} and not b["uses"] and not b["defines"]:
                b=b["anchor"]
            elif not packing and isinstance(b,str):
                b={"anchor":b,"uses":[],"defines":[]}
            blocks.append(b)
        page["blocks"]=blocks
    for key in set(work)-{"pages","draft_format"}:
        work[key]=visit(work[key],change)
    return work


def bounded(errors,limit):
    distinct={}
    for line in errors:
        family=line.partition(":")[0].split()[0] if line.strip() else "PLAN"
        distinct.setdefault(family,[]).append(line)
    rows=[]
    for key,items in list(distinct.items())[:limit]:
        ref=HELP.get(key.split("_")[0],"references/logic-tools.md")
        rows.append(f"{items[0]} 〔同类{len(items)}项 · {ref}〕")
    return rows


def write(path, data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    cmds=parser.add_subparsers(dest="cmd",required=True)
    init=cmds.add_parser("init",help="生成只含通用字段的空白底稿，尚待填论文内容")
    init.add_argument("-o",type=Path,required=True)
    peek=cmds.add_parser("page",help="只读一页、相邻标题及该页承接理由")
    peek.add_argument("input",type=Path)
    peek.add_argument("id")
    for cmd in ("pack","expand","check"):
        sub=cmds.add_parser(cmd)
        sub.add_argument("input",type=Path)
        if cmd=="check":
            sub.add_argument("--report",type=Path,help="完整诊断JSON")
            sub.add_argument("--limit",type=int,choices=range(1,21),default=4,metavar="1-20")
        else:
            sub.add_argument("-o",type=Path,required=True)
    args=parser.parse_args(argv)
    try:
        if args.cmd=="init":
            if args.o.exists():raise InputError("DRAFT_PATH: 请为新底稿选择未使用的文件名。")
            from pptlogic import QUESTIONS
            seed={"draft_format":FORMAT,"paper":"","source":"","budget":900,
                  "answers":{q:{role:"" for role in roles} for q,roles in QUESTIONS.items()},
                  "terms":{},"issues":{},"claims":{},"pages":[],"evidence":[],"argument_map":{},
                  "source_figures":{"atoms":{},"selected":[]},"scope_inventory":{},"branch_groups":{},
                  "background_question":{k:{"回答":"","依据":""} for k in ("大背景痛点","领域内的背景痛点")},
                  "audience_map":{"foundations":[],"components":[],"relations":[]},
                  "framework_review":{k:[] for k in ("精读目录主线","设计微总结","全篇贡献","不足","未来方向")},
                  "factor_names":{},"casebook":[],"sentence_design":{"vocabulary":{},"families":[],"patterns":[]},
                  "content_graph":{"mode":"full","overview":"","sections":[
                      {"id":"basics","purpose":"foundations","title":"基础知识补充","agenda":"","items":[]},
                      {"id":"reading","purpose":"paper_reading","title":"论文精读","agenda":"","items":[]}],"pages":{}},
                  "transition_contract":{"version":1,"contexts":{},"edges":[]}}
            write(args.o,seed)
            return 0
        value=read(args.input)
        if not isinstance(value,dict):
            raise InputError("DRAFT_FORMAT: 底稿须为JSON对象。")
        if args.cmd=="page":
            plan=convert(value,False) if "draft_format" in value else value
            pages=plan["pages"]
            i=next((i for i,p in enumerate(pages) if p["id"]==args.id),None)
            if i is None:raise InputError("DRAFT_PAGE: 没有这个页面ID。")
            print(json.dumps({"previous":pages[i-1]["title"] if i else None,
                  "page":pages[i], "next":pages[i+1]["title"] if i+1<len(pages) else None},
                  ensure_ascii=False,indent=2))
        elif args.cmd=="check":
            plan=convert(value,False) if "draft_format" in value else value
            compile_program(plan)
            if args.report:write(args.report,{"passed":True,"errors":[]})
            print("通过内容编译。成品仍需核对实际投影、图表和两份讲稿。")
        else:
            if args.input.resolve()==args.o.resolve():
                raise InputError("DRAFT_PATH: 输入和输出请选择不同文件名。")
            write(args.o,convert(value,args.cmd=="pack"))
        return 0
    except (InputError,KeyError,TypeError,ValueError,IndexError,OSError,AttributeError) as exc:
        messages=str(exc).splitlines() or ["DRAFT_FORMAT: 无法读取底稿。"]
        if args.cmd=="check" and args.report:
            write(args.report,{"passed":False,"errors":messages})
        print("\n".join(bounded(messages,getattr(args,"limit",4))),file=sys.stderr)
        return 1

if __name__=="__main__":
    sys.exit(main())
