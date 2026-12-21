"""Questionnaire, tree validator, model review and read-only workflow viewer."""
import argparse
import json
import secrets
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from tree_catalog import PATTERNS
from tree_check import Check, digest, items, load, questionnaire, record, spans, surface, template
from tree_review import review
from canvas_model import compile_model

ROOT=Path(__file__).resolve().parents[1]
VIEW=ROOT/"tree-view"

def validate(data,path,stage="content",with_llm=False,provider=None):
    check=Check(data,path.parent)
    result=check.run(stage)
    report={"version":1,"stage":stage,"digest":digest(data),"structure":result,
            "semantics":{"status":"未运行","findings":[]}}
    if with_llm and result["ok"]:
        try:
            report["semantics"]=(review(check.tasks,check.sources,provider) if provider
                                 else review(check.tasks,check.sources))
        except (ValueError,RuntimeError,OSError,subprocess.TimeoutExpired) as exc:
            report["semantics"]={"status":"执行失败","reason":str(exc),"findings":[]}
    return report

def handoff(data,path,receipt):
    check=Check(data,path.parent)
    if not check.run()["ok"]:
        raise ValueError("底稿结构仍有错误，先运行check。")
    if receipt.get("digest")!=digest(data) or receipt.get("stage")!="content":
        raise ValueError("回执与当前内容树不对应，请重新运行检查。")
    semantic=record(receipt.get("semantics"))
    expected={task["id"] for task in check.tasks}
    findings=items(semantic.get("findings"))
    if (semantic.get("status")!="通过" or len(findings)!=len(expected)
        or {r.get("id") for r in findings if isinstance(r,dict) and isinstance(r.get("id"),str)}!=expected
        or any(not isinstance(r,dict) or r.get("status")!="成立" or not isinstance(r.get("reason"),str)
               or not r["reason"].strip() for r in findings)):
        raise ValueError("当前内容仍缺少逐项通过的语义回执。")
    from outline_delivery import full_issues, manifest, PRODUCTION_RULES
    if data.get("documentScope")!="full":
        raise ValueError("交付完整大纲前，请设documentScope为full并复核章序。")
    issues=full_issues(data, delivery=True)
    if issues:
        raise ValueError("整篇大纲尚未齐备："+" ".join(issues))
    output=["# "+data["paper"]["title"]+" · 完整PPT内容大纲",
            "按逐页大纲放置已选的屏显内容，解构表供汇报人阅读和备答，保持页序、文字、数值、素材及讲稿归属。仅绘制标记draw的关键脉络，其他关系用于审稿。遵守用户约定和逐页指示后，排版环节可自由安排页码、角标、来源行与阅读导航。",
            "由用户指定的制作工具按清单放置屏显文字、表格和已选图片，保留登记的裁图范围、标注、图例、单位及比较条件。",
            "强调词交由排版工具处理。另有逐页讲稿时写入对应的演讲者备注。页目的、审稿连线和资料定位供制作时核对。"]
    output.append("**制作要求（不上屏）**")
    output.extend("- "+rule for rule in PRODUCTION_RULES)
    materials=record(data.get("materials"))
    output.extend("用户要求　"+s for s in items(materials.get("requirements")))
    output.extend("原文标题备查　"+s for s in items(materials.get("bold_headings")))
    lex=data["lexicon"]
    for page in data["deck"]["pages"]:
        output.append(f"## {page['title']}")
        output.append(f"- 制作定位（不上屏）　{page['id']}")
        output.extend(f"- 小标题　{s}" for s in page["headings"])
        output.append(f"- 页目的　{page['goal']}")
        for key,label in (("layout","排版"),("visual","图示")):
            if value:=page.get(key):
                hint=value if isinstance(value,str) else json.dumps(value,ensure_ascii=False)
                output.append(f"- {label}提示（不上屏）　{hint}")
        sources=record(data["paper"].get("sources"))
        output.append("- 依据　"+"；".join(sources[q]["locator"] for q in page["evidence"]))
        from figure_assets import asset_hosts
        for host in asset_hosts(page):
            art=lex["figures"][host["ui"]["figure"]]
            output.append("### 图片素材　"+art["locator"])
            for link in host["ui"]["bindings"]:
                output.append("- "+art["parts"][link["part"]]["label"]+" → "+link["component"]+"　"+link["quote"])
        for comp in page["components"]:
            output.append(f"### {comp['id']}　{comp['ui']['kind']}")
            if fig:=comp["ui"].get("figure"):
                item=lex["figures"][fig]
                output.append(f"- 原图　{item['locator']}　{item['purpose']}")
            peers=record(comp.get("parallel"))
            if peers:
                output.append("- 并列维度　"+peers["axis"])
                for m in peers["members"]:
                    output.append("- "+m["label"]+"　"+"；".join(k+"："+v for k,v in m.get("values",{}).items()))
                    if m.get("figure"):
                        output.append("- 图片成员　"+lex["figures"][m["figure"]]["locator"])
            for b in comp["ui"].get("bindings",[]):
                region=lex["figures"][b["figure"]]["parts"][b["part"]]
                output.append("- 图文对应　"+region["label"]+" → "+b["component"]+"　"+b["quote"])
            output.extend("- "+label for label in comp["ui"]["labels"])
            output.extend("- "+surface(c,lex) for c in comp["clauses"])
        for diamond in page["diamonds"]:
            output.append(f"- 组件范式　{diamond['pattern']}")
            if diamond["pattern"]=="并列":
                output.append("- 共同维度　"+diamond["axis"]+"　成员："+"、".join(diamond["members"]))
            output.extend(f"  - {e['from']} → {e['to']}（{e['type']}）　{e['answer']}" for e in diamond["edges"])
        for key,label in (("emphasis","标红加粗"),("blueEmphasis","标蓝加粗")):
            if page.get(key):
                output.append(label+"　"+"、".join(page[key]))
        if page.get("speech"):output.append("讲稿　"+page["speech"])
    output.append("## 翻页逻辑")
    for di in data["deck"]["diamonds"]:
        output.extend(f"- {e['from']} → {e['to']}（{e['type']}）　{e['answer']}" for e in di["edges"])
    output.extend(["## 排版用内容清单","\n".join(["```json",json.dumps(manifest(data, path.parent),ensure_ascii=False,indent=2),"```"])])
    return "\n\n".join(output)+"\n"

def view_data(path):
    plan=load(path)
    _,qs=questionnaire()
    fingerprint=digest(plan)
    if plan.get("view")!="pptx":
        import base64,hashlib
        for fig in record(record(plan.get("lexicon")).get("figures")).values():
            if not isinstance(fig,dict) or not isinstance(fig.get("file"),str) or not fig.get("sha256"):continue
            try:
                path_to_image=(path.parent/fig["file"]).resolve()
                raw=path_to_image.read_bytes()
                mime="png" if raw.startswith(b"\\x89PNG") else "jpeg" if raw[:3]==b"\\xff\\xd8\\xff" else "webp" if raw[:4]==b"RIFF" and raw[8:12]==b"WEBP" else ""
                if mime and hashlib.sha256(raw).hexdigest()==fig["sha256"]:
                    fig["src"]="data:image/"+mime+";base64,"+base64.b64encode(raw).decode("ascii")
            except (OSError,ValueError):pass
    return {"plan":plan,"logic":compile_model(plan),"draftDigest":fingerprint,"questions":qs,
            "patterns":{k:list(v) for k,v in PATTERNS.items()}}

def server(path,port):
    ticket=secrets.token_urlsafe(24)
    mutex=threading.Lock()
    class Handler(BaseHTTPRequestHandler):
        def write(self,status,value,mime="application/json; charset=utf-8"):
            data=value if isinstance(value,bytes) else json.dumps(value,ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type",mime)
            self.send_header("Content-Length",str(len(data)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Security-Policy","default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)

        def origin_allowed(self):
            return self.headers.get("Host")==f"127.0.0.1:{self.server.server_port}"

        def do_GET(self):
            if not self.origin_allowed():
                self.write(403,{"error":"只接受本机工作流窗口访问。"})
                return
            if self.path=="/api/revision":
                try:
                    self.write(200,{"revision":str(path.stat().st_mtime_ns)})
                except OSError as exc:
                    self.write(422,{"error":str(exc)})
                return
            if self.path=="/api/data":
                try:
                    revision=str(path.stat().st_mtime_ns)
                    self.write(200,{**view_data(path),"ticket":ticket,"revision":revision})
                except (OSError,ValueError) as exc:
                    self.write(422,{"error":str(exc)})
                return
            routes={"/":("index.html","text/html"),"/view.css":("view.css","text/css"),"/view.js":("view.js","text/javascript")}
            for script in ("vendor/dagre.min.js","wire-router.js","logic-canvas.js"):
                routes["/"+script]=(script,"text/javascript")
            if self.path not in routes:
                self.write(404,{"error":"页面不存在。"})
                return
            filename,mime=routes[self.path]
            self.write(200,(VIEW/filename).read_bytes(),mime+"; charset=utf-8")

        def do_POST(self):
            if (self.path!="/api/run" or not self.origin_allowed()
                    or self.headers.get("Origin")!=f"http://127.0.0.1:{self.server.server_port}"
                    or not secrets.compare_digest(self.headers.get("X-LogicalPPT", ""),ticket)):
                self.write(403,{"error":"此次请求不属于已打开的工作流界面。"})
                return
            if not mutex.acquire(blocking=False):
                self.write(409,{"error":"已有检查正在运行。"})
                return
            try:
                current=load(path)
                if current.get("view")=="pptx":
                    self.write(422,{"error":"原件提取视图用于阅读。检查命令接受内容树底稿。"})
                elif digest(current)!=self.headers.get("X-LogicalPPT-Draft"):
                    self.write(409,{"error":"底稿已更新，请刷新后再运行检查。"})
                else:
                    self.write(200,validate(current,path,with_llm=True))
            except (OSError,ValueError) as exc:
                self.write(422,{"error":str(exc)})
            finally:
                mutex.release()
    service=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    print(f"http://127.0.0.1:{service.server_port}",flush=True)
    service.serve_forever()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    subs=parser.add_subparsers(dest="command",required=True)
    for key in ("init","check","run","serve","handoff"):
        child=subs.add_parser(key)
        child.add_argument("draft",type=Path)
        if key in ("check","run"):
            child.add_argument("--stage",choices=("answers","content"),default="content")
            child.add_argument("--receipt",type=Path)
        if key=="serve":
            child.add_argument("--port",type=int,default=8765)
        if key=="handoff":
            child.add_argument("receipt",type=Path)
            child.add_argument("output",type=Path)
    sheet=subs.add_parser("reading-sheet",help="按原题导出给汇报人阅读、查证与备答的Markdown解构表")
    sheet.add_argument("draft",type=Path)
    sheet.add_argument("output",type=Path)
    audit=subs.add_parser("audit-reading",help="清点Markdown解构表的原题和答文，可逐题检查切题性")
    audit.add_argument("sheet",type=Path)
    audit.add_argument("--review",action="store_true",help="逐题复核切题性，原文查证另行进行")
    graph=subs.add_parser("question-tree",help="导出问卷的作答依赖、词元、动作和讲述章序")
    graph.add_argument("output",type=Path)
    blanks=subs.add_parser("blanks",help="按已登记的对象展开必答行，保留已填答案")
    blanks.add_argument("draft",type=Path)
    blanks.add_argument("output",type=Path)
    arg=parser.parse_args()
    try:
        if arg.command=="audit-reading":
            from reading_audit import audit_markdown
            result=audit_markdown(arg.sheet.read_text("utf-8-sig"),questionnaire()[1])
            if arg.review and result["ok"]:
                from tree_review import review
                result["semantics"]=review(result["checks"],{})
            elif arg.review:
                result["semantics"]={"status":"待修订","reason":"先修复缺题、题干或格式错误。"}
            print(json.dumps(result,ensure_ascii=False,indent=2))
            return 0 if result["ok"] and (not arg.review or result["semantics"]["status"]=="通过") else 1
        if arg.command=="question-tree":
            from question_view import render
            content=render(questionnaire()[1],arg.output.suffix.lower())
            with arg.output.open("x",encoding="utf8") as file:
                file.write(content)
            return 0
        if arg.command=="blanks":
            from question_logic import expand
            plan=load(arg.draft)
            revision,qs=questionnaire()
            if not isinstance(plan,dict) or plan.get("questionnaire")!=revision:
                raise ValueError("问卷版本不同，请以init生成本版底稿。")
            try:
                expand(plan,qs)
            except (KeyError,TypeError,AttributeError) as exc:
                raise ValueError("对象清单或答案表结构不正确，请检查answerObjects与answers："+str(exc)) from exc
            with arg.output.open("x",encoding="utf8") as file:
                json.dump(plan,file,ensure_ascii=False,indent=2)
            return 0
        if arg.command=="init":
            with arg.draft.open("x",encoding="utf8") as file:
                json.dump({**template(),"requireInputs":True,"documentScope":"full"},file,ensure_ascii=False,indent=2)
            return 0
        if arg.command=="serve":
            server(arg.draft.resolve(),arg.port)
            return 0
        data=load(arg.draft)
        if arg.command=="reading-sheet":
            from reading_sheet import reading_sheet
            content=reading_sheet(data,arg.draft)
            with arg.output.open("x",encoding="utf8") as file:
                file.write(content)
            return 0
        if arg.command=="handoff":
            brief=handoff(data,arg.draft,load(arg.receipt))
            with arg.output.open("x",encoding="utf8") as file:
                file.write(brief)
            return 0
        if arg.receipt and arg.receipt.resolve()==arg.draft.resolve():
            raise ValueError("回执不可覆盖底稿。")
        report=validate(data,arg.draft,arg.stage,arg.command=="run")
        output=json.dumps(report,ensure_ascii=False,indent=2)
        if arg.receipt:
            arg.receipt.write_text(output+"\n",encoding="utf8")
        print(output)
        return 0 if report["structure"]["ok"] and (arg.command=="check" or report["semantics"]["status"]=="通过") else 1
    except (OSError,ValueError) as exc:
        print(str(exc),file=sys.stderr)
        return 2

if __name__=="__main__":
    raise SystemExit(main())
