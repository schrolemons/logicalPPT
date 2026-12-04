"""Enforce the storyboard-to-release handoff for full paper talks."""
from transition_screen import present, read, string

from argument_roles import ROLES as QUESTIONS

EXTRA = ("精读目录主线", "设计微总结", "全篇贡献", "不足", "未来方向")
GENERIC = {"四问", "论文精读的四个问题", "论文精读", "研究问题", "技术挑战", "结论"}


def framework(plan, display):
    graph = plan["content_graph"]
    if graph["mode"] != "full":
        return []
    rows = plan.get("framework_review", {})
    ids = list(display)
    errors = []
    reading = next((s for s in graph["sections"] if s.get("purpose") == "paper_reading"), {})
    final = ids[-1]

    def check(label, item, page=None):
        if not isinstance(item, list) or len(item) < 2:
            errors.append(f"FRAME_MISSING: {label}需要[页ID,可见原句]。")
            return
        pid, quote = item[:2]
        if pid not in display or not string(quote) or not present(display[pid], quote) or (page and pid != page):
            errors.append(f"FRAME_ANCHOR: {label}缺少对应页面上的判断「{quote}」。")
        return pid

    for question, roles in QUESTIONS.items():
        fields = plan.get("argument_map", {}).get(question, {})
        for role in roles:
            items = fields.get(role)
            if not isinstance(items, list) or not items:
                errors.append(f"FRAME_MISSING: {question}.{role}缺少论点及对应屏显。")
            else:
                for item in items:
                    check(f"{question}.{role}", item)
    for role in EXTRA:
        item = rows.get(role) if isinstance(rows, dict) else None
        if role in ("不足", "未来方向") and isinstance(item, dict) and string(item.get("未报告依据")):
            continue
        pid = check(role, item, reading.get("agenda") if role == EXTRA[0] else final if role in EXTRA[2:] else None)
        if pid and role == EXTRA[0]:
            title = next(p["title"] for p in plan["pages"] if p["id"] == pid)
            if title.strip("？? 。") in GENERIC or item[1] not in title:
                errors.append("FRAME_AGENDA: 将本篇的研究问题写入精读分目录主标题，并引用标题中的论文判断。")
    method = plan.get("argument_map", {}).get("Q3", {})
    order = []
    for role in ("一般思路", "技术挑战", "过程总览", "关键模块"):
        anchors = method.get(role, [])
        if anchors and all(isinstance(a,list) and a and a[0] in ids for a in anchors):
            order.append(min(ids.index(a[0]) for a in anchors))
    recap = rows.get("设计微总结") if isinstance(rows,dict) else None
    keys = method.get("关键模块",[])
    evidence = plan.get("argument_map",{}).get("Q4",{}).get("结果",[])
    if isinstance(recap,list) and recap and recap[0] in ids and keys and evidence:
        position = ids.index(recap[0])
        details = [ids.index(x[0]) for x in keys if isinstance(x,list) and x and x[0] in ids]
        results = [ids.index(x[0]) for x in evidence if isinstance(x,list) and x and x[0] in ids]
        if details and results and not max(details) <= position < min(results):
            errors.append("FRAME_RECAP: 设计微总结须回收已讲解的组件，位置应在实验结果之前。")
    if order != sorted(order):
        errors.append("FRAME_ORDER: 按一般思路、技术挑战、解法总览、重要组件组织。允许同页分层。")
    from audience_structure import verify as audience_structure
    errors.extend(audience_structure(plan, display))
    # When a user requests a paper talk, its method overview must show how the method works.
    figures = {page["id"] for page in plan["pages"] if page.get("visual")}
    for row in method.get("过程总览", []):
        if isinstance(row,list) and row and string(row[0]) and row[0] not in figures:
            errors.append(f"OVERVIEW_FIGURE: {row[0]}的核心算法总览需要主图。用原图、带箭头与载荷的机制图或条件对照图表达本页主张。")
    from naming_scope import verify as naming_scope
    errors.extend(naming_scope(plan, display))
    from talk_arc import check as audience_arc
    errors.extend(audience_arc(plan, display))
    return errors


def prior_storyboard(receipt, hashes, plan_path, paper, snapshot, profile, artifacts=()):
    if not receipt.is_file():
        return ["ORDER_PREFLIGHT: 缺少排版前通过的底稿回执。先运行免渲染verify_run，再从通过的底稿制作。"]
    record = read(receipt)
    required = {"框架逐项核对", "论证底稿", "转场底稿屏显", "内容规则与屏显复核"}
    stages = record.get("stages")
    if (record.get("mode") != "storyboard" or record.get("passed") is not True
            or not isinstance(stages, list) or not stages
            or any(not isinstance(s,dict) or s.get("status") != "passed" for s in stages)
            or not required.issubset({s.get("name") for s in stages})):
        return ["ORDER_PREFLIGHT: 该回执没有通过完整的排版前检查。"]
    from datetime import datetime
    try:
        checked = datetime.fromisoformat(record["verified_at"])
        if checked.utcoffset() is None:
            raise ValueError
    except (KeyError, TypeError, ValueError):
        return ["ORDER_TIME: 缺少底稿验收完成时间。请重新冻结本次底稿。"]
    if any(path.stat().st_mtime < checked.timestamp() for path in artifacts):
        return ["ORDER_RENDER: 成品早于底稿验收完成时间。请按已通过的底稿重新制作或导出，保留旧稿作为输入。"]
    frozen = record.get("storyboard_inputs", {})
    for role,path in (("plan",plan_path),("paper",paper),("scope",snapshot),("profile",profile)):
        if frozen.get(role) != hashes.get(str(path)) or (role in ("plan","profile") and role not in frozen):
            return [f"ORDER_STALE: {path.name}与排版前回执不一致，请重验底稿。"]
    return []

def checklist(plan):
    pages={p["id"]:p for p in plan["pages"]}
    lines=["# "+plan["paper"],"","以下逐项列出已通过底稿检查的屏显依据。"]
    def report(label, rows):
        for line in rows:
            pid,quote=line[:2]
            lines.append(f"- {label}　{pid}《{pages[pid]['title']}》　{quote}　（{pages[pid]['source']}）")
    from talk_arc import resolve
    from transition_screen import screens
    background, _ = resolve(plan,screens(plan["pages"]))
    lines.extend(["","## 前置一问：这篇论文的两类问题背景是什么？",""])
    for label,(answer,source,pid) in background.items():
        lines.append(f"- {label}　{answer}（{source}"+(f"，见{pid}" if pid else "")+"）")
    for q,roles in QUESTIONS.items():
        lines.extend(["","## "+q,""])
        for role in roles:
            report(role,plan["argument_map"][q][role])
    lines.extend(["","## 目录、收束与结论",""])
    for role,item in plan["framework_review"].items():
        if isinstance(item,dict):
            lines.append(f"- {role}　{item['未报告依据']}")
        else:
            report(role,[item])
    lines.extend(["","## 相邻页的论证关系",""])
    for edge in plan["transition_contract"]["edges"]:
        lines.append(f"- {edge['from']} → {edge['to']}　{edge['explanation']}")
    return "\n".join(lines)+"\n"
