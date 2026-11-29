"""Export four answers, slide-by-slide production instructions and speech from a single verified plan."""
import argparse
from pathlib import Path
import json
import re
import shutil
import subprocess
import sys
import tempfile
import os
from transition_screen import digest, read, save
from content_graph import compile_graph,graph_screen
from design_rules import load_design,design_brief

ROOT=Path(__file__).resolve().parents[1]
FRAME_NAMES={"Q1":"问题及其重要性","Q2":"已有工作的缺陷","Q3":"思路与技术挑战","Q4":"对比基线与实验结果"}
def markdown(value,depth=0):
    if isinstance(value,dict):
        return "\n".join("  "*depth+f"- **{k}**　"+(markdown(v,depth+1) if not isinstance(v,(dict,list))
                         else "\n"+markdown(v,depth+1)) for k,v in value.items())
    if isinstance(value,list):
        return "\n".join("  "*depth+"- "+markdown(v,depth+1) for v in value)
    return str(value)

def speech_review(pages):
    """Flag phrases for the author to reread. Leave quoted and approved text intact."""
    cue = re.compile(r"^(?:接下来|下面)?(?:我们|咱们|大家)?先来?看|"
                     r"看得见|拿到什么|大家(?:想一想|猜一猜)|咱们一起来看")
    lines = []
    for number, page in enumerate(pages, 1):
        for sentence in re.findall(r"[^。！？\n]+[。！？]?", page["script"]):
            if cue.search(sentence.strip()):
                lines.append(f"- 第{number}页　{sentence.strip()}")
    return lines


def build_text(plan,graph):
    frames=[f"# {plan['paper']}｜四个阅读问题"]
    for key,name in FRAME_NAMES.items():
        answers = plan["answers"][key]
        if key == "Q3" and plan.get("argument_map"):
            solutions = plan["argument_map"]["Q3"]["解决方法"]
            answers = {"一般思路": answers["广泛思路"], "技术挑战": answers["技术挑战"],
                       "解决方法": {**({"方法说明": answers["解决方法"]} if answers.get("解决方法") else {}),
                                    "过程总览": answers["方法总览"],
                                    "逐项解法": [f"{group}（{page}）　{quote}" for page, quote, group in solutions],
                                    "关键模块": answers["关键模块"]},
                       **{k: v for k, v in answers.items()
                          if k not in ("广泛思路", "技术挑战", "方法总览", "关键模块", "解决方法")}}
        frames.extend([f"## {name}",markdown(answers)])
        if plan.get("argument_map") and any(p.get("provenance") for p in plan["pages"]):
            frames.append("以上是讲者按阅读问题归纳的回答。以下引文对应实际正文。")
            from provenance import LABELS
            from argument_roles import entries
            for q,role,pid,quote,_ in entries(plan["argument_map"]):
                if q!=key: continue
                p=next(p for p in plan["pages"] if p["id"]==pid)
                for idx,block in enumerate(p["blocks"]):
                    if quote in block["anchor"]:
                        e=next((e for e in p["provenance"]["entries"] if f"b{idx}" in e["units"]),None)
                        if e:frames.append(f"- {role} · {LABELS[e['kind']]}　{quote}（{pid}，{e.get('locator',p['source'])}）")
                        break
    frames.append("## 分层关键词")
    levels={}
    for term in plan["terms"].values():
        aliases=term.get("aliases",[])
        prereq=[plan["terms"][k]["name"] for k in term.get("requires",[])]
        line=f"- **{term['name']}**　{term['definition']}"
        if aliases:line+="　同义名或符号为"+"、".join(aliases)+"。"
        if prereq:line+="　先理解"+"、".join(prereq)+"。"
        line+="　"+term.get("source","")
        levels.setdefault(term["layer"],[]).append(line)
    for level,words in levels.items():frames.extend([f"### {level}","\n".join(words)])
    figs = plan.get("source_figures") or {}
    if figs.get("atoms"):
        frames.append("## 论文图表原子")
        for key,atom in figs["atoms"].items():
            uses = [u["on"]+"　"+u["claim"] for u in figs["selected"] if u["atom"]==key]
            frames.append(f"- {key}　PDF第{atom['page']}页{atom['reference']}（{atom['role']}）　"+"；".join(uses))
    if plan.get("source"):
        frames.extend(["## 论文",str(plan["source"])])
    choices=load_design(plan.get("design",{}))
    style=choices["presentation.style"]["value"]
    prompts=[f"# {plan['paper']}｜逐页制作提示",
        f"请用{style}的可编辑学术版式制作。下列各页的屏显单元按阅读顺序列出。保持原文数据、单位、适用范围与图表编号。将组件之间的逻辑落实到位置、分栏、连线或共用坐标。按放映宽度检查图签、箭头标签及脚注。读数挤压时先缩短图签或拆页，并保留关系和单位。原图需回到附带论文核实。页间理由用于排版判断，核心关系应从屏幕读出。逐页口播另附。"]
    speech_style = choices["talk.style"]
    prompts.append("**逐页口播风格**　" + speech_style["value"] +
                   " 定稿后从同一份正文生成演讲者备注和独立讲稿。")
    speech=[f"# {plan['paper']}｜逐页口播"]
    edges={e["to"]:e for e in plan["transition_contract"]["edges"]}
    elapsed=0
    for i,p in enumerate(plan["pages"],1):
        title=f"## {i:02}　{p['title']}"
        prompts.extend([title,f"**本页要说明什么**　{p['claim']}"])
        for axis,group in (plan.get("branch_groups") or {}).items():
            top = group.get("overview")
            if top and top[0]==p["id"]:
                prompts.append(f"**先交代展开范围**　{axis}。本组将解释"+"、".join(group["branches"])+"。")
            for member,item in group["branches"].items():
                if item["detail"][0]==p["id"]:
                    text = f"**本页解释的分支**　{axis}／{member}。"
                    if item.get("challenge"):
                        text += f"沿用上位解法的「{plan['scope_inventory'][axis][member]['factor']}」，解释怎样处理「{item['challenge']}」。"
                    prompts.append(text)
        topology=graph["pages"][p["id"]]
        role_name={"cover":"封面","overview":"总目录","agenda":"章节分目录","content":"正文","conclusion":"结论"}[topology["role"]]
        prompts.append(f"**原生页面角色**　{role_name}")
        if topology["role"]=="overview":
            prompts.append("**目录对应**　"+"、".join(s["title"] for s in graph["sections"]))
        if topology["role"]=="agenda":
            section=next(s for s in graph["sections"] if s.get("agenda")==p["id"])
            prompts.append("**条目与展开页**　"+"、".join(f"{it['label']} → {it['page']}" for it in section["items"]))
        if topology.get("subtitle"):
            prompts.append(f"**定位小标题**　{topology['subtitle']}")
        for fig in plan.get("source_figures", {}).get("selected", []):
            if fig["on"] == p["id"]:
                prompts.append(f"**保留论文原图**　{fig['atom']}，PDF第{fig['page']}页{fig['reference']}。支撑「{fig['claim']}」。保留图例、标记与单位。")
        if p.get("visual"):
            labels = {"purpose":"读图任务", "form":"图形类型", "source":"核心插图来源", "stage":"阶段小标题", "trace":"顺图复述"}
            prompts.extend(f"**{label}**　{markdown(p['visual'][field])}" for field, label in labels.items()
                           if p["visual"].get(field))
        questions=[FRAME_NAMES[q] for q in p["questions"] if q in FRAME_NAMES]
        if questions:
            prompts.append("**对应阅读问题**　"+"、".join(questions))
        if plan.get("argument_map"):
            from argument_roles import entries
            bound=[f"- {role}"+(f"（{group}）" if group else "")+f"　{quote}"
                   for _,role,pid,quote,group in entries(plan["argument_map"]) if pid==p["id"]]
            if bound:prompts.append("**正文须能分辨的论证角色**\n\n"+"\n".join(bound))
        for case in plan.get("casebook",[]):
            example=case["pages"].get(p["id"])
            if example:
                prompts.append(f"**通则与算例**　{case['source_example']}　可见提示「{example['cue']}」。"+(f"补充理由：{case['gap']}　补充范围：{case['added']}" if case["origin"]!="paper" else "")+
                               "　避免将实例值代替方法概念。")
        design=plan.get("sentence_design") or {}
        for row in design.get("patterns",[]):
            if isinstance(row,list):
                if row[0]==p["id"]:
                    prompts.append(f"**语句范式**　{row[1]}／{row[2]}　"+" · ".join(row[3:]))
                continue
            if row["page"]==p["id"]:
                slots=" · ".join(role+"＝"+design["vocabulary"][key]["forms"][0] for role,key in row["slots"].items())
                prompts.append(f"**语句范式**　{row['unit']}／{row['kind']}　{slots}。省略的角色须能从同图的端点或标题读出。")
        if p.get("incoming"):
            e=edges[p["id"]]
            prompts.extend([f"**承接上页**　{p['incoming']['reason']}",
                    f"前页留下「{e['before']}」。本页让听众看到「{e['after']}」。"])
        prompts.extend([f"**组件与关系**　{p.get('layout') or p.get('relation','')}。版式由制作层按本页内容选择，相同角色允许用自然句、图注或分支标题表达。",
            "\n".join(f"{n}. {b['anchor']}" for n,b in enumerate(p["blocks"],1))])
        for edge in p.get("component_edges",[]):
            prompts.append(f"组件{edge['from']+1}到组件{edge['to']+1}采用{edge['type']}关系。{edge['reason']}")
        if topology["edges"]:
            labels={n["id"]:n["anchor"] for n in topology["nodes"]}
            prompts.append("**须表达的组件关系**\n\n"+"\n".join(
                f"- 「{labels[e['from']]}」→「{labels[e['to']]}」（{e['relation']}）" for e in topology["edges"]))
        terms=list(dict.fromkeys(t for b in p["blocks"] for t in b.get("defines",[])))
        if terms:
            prompts.append("**本页首次解释**　"+"　".join(f"{plan['terms'][t]['name']}（{plan['terms'][t]['definition']}）" for t in terms))
        for ev in plan.get("evidence",[]):
            if ev["page"]==p["id"]:
                prompts.append(f"**证据如何呈现**　{ev['criterion']}。{ev['result']}　**范围**　{ev['limit']}　**来源**　{ev['source']}")
        prompts.append(f"**来源定位**　{p['source']}")
        if p.get("provenance"):
            from provenance import lines
            prompts.extend(["**屏显出处**　"+p["provenance"]["legend"],"**逐项出处（备注及独立稿）**","\n\n".join(lines(p))])
        elapsed+=p["seconds"]
        speech.extend([f"{title}（{p['seconds']}秒）",p["script"]])
        if p.get("provenance"):
            from provenance import speech_sources
            speech.extend([p["provenance"]["legend"],"\n\n".join(speech_sources(p))])
    if speech_style["origin"] == "template":
        review = speech_review(plan["pages"])
        if review:
            prompts.extend(["## 口播复读", "以下原句含有常见串场或含糊口语。结合上下文确认，"
                            "需要修改时在原底稿写清动作、对象或比较，再同步两份讲稿。",
                            "\n".join(review)])
    speech.insert(1,f"预计合计{int(elapsed)//60}分{int(elapsed)%60}秒。")
    return {"四问.md":frames,"逐页制作提示.md":prompts,"逐页口播.md":speech}

class ExportError(ValueError):
    def __init__(self,stage,code,detail):
        super().__init__(detail)
        self.stage,self.code=stage,code

def run(cmd):
    stage=" ".join([Path(cmd[0]).name]+([str(cmd[1])] if len(cmd)>1 and str(cmd[1]) in ("check","compile","bundle") else []))
    proc=subprocess.run([sys.executable,"-B","-X","utf8",*map(str,cmd)],capture_output=True,
                        text=True,encoding="utf8",errors="replace",env=dict(os.environ,PYTHONIOENCODING="utf-8"))
    msg="\n".join(x.strip() for x in (proc.stdout,proc.stderr) if x.strip())
    if proc.returncode:raise ExportError(stage,proc.returncode,msg or "子步骤未完成")
    if msg:print(msg)

def export(plan_path,destination):
    plan=read(plan_path)
    choices=load_design(plan.get("design",{}))
    duration=choices["talk.seconds"]
    if duration["origin"]=="user" and plan.get("budget")!=duration["value"]:
        raise ValueError(f"talk.seconds: 用户指定{duration['value']}秒，底稿预算为{plan.get('budget')}秒")
    if any(not isinstance(p.get("script"),str) or not p["script"].strip() for p in plan["pages"]):
        raise ValueError("缺少逐页讲稿，无法导出完整交接材料")
    if destination.exists():
        raise ValueError("导出目录已存在。请使用新目录保存修订版。")
    destination.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        stage=Path(tmp)/"bundle"
        stage.mkdir()
        run([ROOT/"scripts/verify_run.py",plan_path,"--receipt",stage/"底稿回执.json"])
        graph=compile_graph(plan)
        (stage/"设计要求.md").write_text(design_brief(plan.get("design",{})),encoding="utf8")
        screen=graph_screen(plan,graph)
        save(stage/"screen.json",screen)
        for name,parts in build_text(plan,graph).items():
            (stage/name).write_text("\n\n".join(parts)+"\n",encoding="utf8")
        shutil.copy2(ROOT/"references/language.md",stage/"验证语言.md")
        source_tool=ROOT/"scripts/pptlogic.py"
        tool=stage/"pptlogic.pyz"
        run([source_tool,"bundle","-o",tool])
        run([source_tool,"compile",plan_path,"-o",stage/"talk.pptlogic"])
        statements=read(stage/"talk.pptlogic")["source_lines"]
        (stage/"论文规则.pptl").write_text("\n".join(statements)+"\n",encoding="utf8")
        run([tool,"check",stage/"talk.pptlogic","--screen",stage/"screen.json","--source",stage/"论文规则.pptl","--receipt",stage/"验证回执.json"])
        (stage/"复验说明.md").write_text(
            "# 复验这份汇报\n\n在本目录打开终端，用Python执行以下命令。\n\n"
            "```text\npython -B pptlogic.pyz check talk.pptlogic --screen screen.json --source 论文规则.pptl --receipt 复验.json\n```\n\n"
            "制作完PowerPoint后，把文件放在本目录，并复验实际投影文字。\n\n"
            "```text\npython -B pptlogic.pyz check talk.pptlogic --pptx 汇报.pptx --receipt 成品复验.json\n```\n\n"
            "原始回执与文件指纹在本目录。读者对论证的理解及图表在投影上的可辨性需另行核实。\n",
            encoding="utf8")
        files={p.relative_to(stage).as_posix():digest(p) for p in sorted(stage.rglob("*")) if p.is_file()}
        save(stage/"manifest.json",{"plan_sha256":digest(plan_path),"files":files})
        stage.rename(destination)

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("plan",type=Path)
    ap.add_argument("out",type=Path)
    ap.add_argument("--error-receipt",type=Path,help="另存失败回执；默认使用输出目录旁的 .errors.json")
    args=ap.parse_args()
    report=args.error_receipt or args.out.with_name(args.out.name+".errors.json")
    if report.resolve() in (args.plan.resolve(),args.out.resolve()):ap.error("失败回执不可覆盖输入或输出目录")
    try:
        export(args.plan,args.out)
    except (OSError,ValueError,TypeError,KeyError) as exc:
        step=getattr(exc,"stage","export")
        code=getattr(exc,"code",2)
        hint={"pptlogic.py compile":"查看诊断中的主张、四问归属、节点或证据位置，改正底稿后重试。",
              "pptlogic.pyz check":"在受检页核对屏显文字、节点端点及规则。未判定项目须补观察或调整预算。"}
        save(report,{"status":"inconclusive" if code==3 else "failed","exit_code":code,"stage":step,
                     "input":str(args.plan),"input_sha256":digest(args.plan) if args.plan.is_file() else None,
                     "diagnostic":str(exc),"hint":hint.get(step,"依照具体字段或文件位置修正，再次运行同一命令。")})
        print(f"{step}：{exc}\n诊断回执：{report}",file=sys.stderr)
        sys.exit(code)
