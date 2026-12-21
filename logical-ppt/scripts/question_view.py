"""Render reading order and answer dependencies separately from the same questionnaire."""
import json
import re
from html import escape
from question_logic import GROUPS, SCHEMA
from question_order import chapters


def title(q):
    match = re.match(r"【([^】]+)】",q["question"])
    return match[1] if match else q["question"]


def render(questions, suffix):
    by_key = {q["key"]:q for q in questions}
    sections = chapters(questions)
    if suffix == ".json":
        return json.dumps({"sectionOrder":list(sections),"criteria":SCHEMA["criteria"],
                           "questions":questions,"groups":GROUPS},ensure_ascii=False,indent=2)+"\n"
    if suffix == ".md":
        lines=["# 论文解构问卷逻辑树","","**完整性**逐对象答全子问，**正确性**用论文证据核对回答，**一致性**核对不同问题是否沿用相同的对象、条件和指标。","","## PPT讲述顺序",""]
        lines.extend(f"- {section}" for section in sections)
        lines.extend(["","## 答题依赖","","箭头表示下游作答要调用的上游答案。分组按问卷章序排列。实线表示章内引用，虚线表示跨章引用。跨章箭头只供取证、复核。","","```mermaid","flowchart TB"])
        for index,(section,keys) in enumerate(sections.items()):
            lines.append(f'  subgraph section{index}["{section}"]')
            for key in keys:
                lines.append(f'    {key}["{by_key[key]["id"].upper()} {title(by_key[key])}"]')
            lines.append('  end')
        for q in questions:
            for edge in q["parents"]:
                same_section = by_key[edge["source"]]["section"] == q["section"]
                arrow = "-->" if same_section else "-.->"
                lines.append(f'  {edge["source"]} {arrow}|{edge["relation"]}| {q["key"]}')
        lines.extend(["```","","## 逐题必答项","","| 问题 | 核心词元 | 作答动作 | 必填项与范围 |","|---|---|---|---|"])
        for q in questions:
            fields="、".join(f+"（每个"+GROUPS[g]["label"]+"）" if g else f for f,g in q["fields"].items())
            lines.append("| "+" | ".join([q["question"],"、".join(q["terms"]),"、".join(q["actions"]),fields])+" |")
        lines.extend(["","## 同一问题里的论证",""])
        for q in questions:
            if q["within"]:
                pairs="；".join(e["upstream"]+" → "+e["downstream"]+"（"+e["relation"]+"）" for e in q["within"])
                lines.append(f"- **{q['id'].upper()} {title(q)}**　{pairs}")
        return "\n".join(lines)+"\n"
    if suffix != ".html":
        raise ValueError("问题树支持.html、.md和.json。")
    children = {}
    for q in questions:
        parent=q["parents"][0]["source"] if q["parents"] else None
        children.setdefault(parent,[]).append(q)
    def toc(parent):
        if parent not in children:
            return ""
        rows=[]
        for q in children[parent]:
            relation = q["parents"][0]["relation"] if q["parents"] else ""
            rows.append(f'<li><small>{escape(relation)}</small><a href="#{q["id"]}">{q["id"].upper()} {escape(title(q))}</a>{toc(q["key"])}</li>')
        return "<ul>"+"".join(rows)+"</ul>"
    def linked(key):
        q=by_key[key]
        return f'<a href="#{q["id"]}">{q["id"].upper()} {escape(title(q))}</a>'
    detail=[]
    for q in questions:
        previous="".join(f'<li>{linked(e["source"])}的「{escape(e["upstream"])}」 → 本题「{escape(e["downstream"])}」 · {escape(e["relation"])}</li>' for e in q["parents"])
        following="".join(f'<li>本题「{escape(e["upstream"])}」 → {linked(n["key"])}的「{escape(e["downstream"])}」</li>' for n in questions for e in n["parents"] if e["source"]==q["key"])
        inner="".join(f'<li>{escape(e["upstream"])} → {escape(e["downstream"])} · {escape(e["relation"])}</li>' for e in q["within"])
        fields="".join(f"<tr><td>{escape(f)}</td><td>{'每个'+escape(GROUPS[g]['label'])+'各答一次' if g else '本题答一次'}</td></tr>" for f,g in q["fields"].items())
        detail.append(f'<article id="{q["id"]}"><small>{q["id"].upper()} · {escape(q["section"])}</small><h2>{escape(q["question"])}</h2><p><b>核心词元</b>　{escape("、".join(q["terms"]))}</p><p><b>作答动作</b>　{escape("、".join(q["actions"]))}</p><table><tr><th>必答项</th><th>填写范围</th></tr>{fields}</table>'+('<h3>题内核对</h3><ul>'+inner+'</ul>' if inner else '')+('<h3>作答时调用</h3><ul>'+previous+'</ul>' if previous else '')+('<h3>答案用于</h3><ul>'+following+'</ul>' if following else '')+'</article>')
    order=" → ".join(escape(s.split("（")[0]) for s in sections)
    css="""*{box-sizing:border-box}body{margin:0;color:#192d40;background:#f6f7f8;font:16px/1.6 system-ui,sans-serif}header,main{max-width:1420px;margin:auto;padding:22px 4%}h1{font-size:28px;margin:0}h2{font-size:22px;margin:10px 0}h3{font-size:16px}p{margin:8px 0}main{display:grid;grid-template-columns:minmax(310px,0.9fr) minmax(340px,1.3fr);gap:22px;padding-top:0}nav,article{background:#fff;border:1px solid #dce2ea;border-radius:10px;padding:20px}article{margin-bottom:15px;scroll-margin-top:12px}nav{align-self:start;max-height:92vh;overflow:auto;position:sticky;top:12px}nav ul{padding-left:13px;list-style:none}nav li{border-left:1px solid #bac8d6;padding-left:12px;position:relative}nav li:before{content:'';position:absolute;left:0;top:13px;width:8px;border-top:1px solid #bac8d6}nav a{display:inline-block}small{color:#516b7c}nav small:not(:empty){margin-right:6px}a{color:#135485;text-underline-offset:3px}article:target{border-color:#246a99;box-shadow:0 0 0 2px #cee2f1}table{border-collapse:collapse;width:100%;margin-top:12px}td,th{padding:6px 10px;border:1px solid #d9e1e6;text-align:left}th{background:#f3f6f8}@media(max-width:760px){main{display:block}nav{position:static;max-height:48vh;margin-bottom:12px}header,main{padding:12px}article{padding:14px}}"""
    return f'<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>论文解构问卷逻辑树</title><style>{css}</style><header><h1>论文解构问卷逻辑树</h1><p>完整性 · 正确性 · 一致性</p><p><b>PPT讲述顺序</b>　{order}</p></header><main><nav aria-label="答题依赖"><b>答题依赖</b><p>点题目查看必答项和跨题依据。</p>{toc(None)}</nav><section>{"".join(detail)}</section></main></html>'
