"""Assign projected content to the human questionnaire order. Dependencies are for review."""


def chapters(questions):
    result = {}
    for q in questions:
        result.setdefault(q["section"], []).append(q["key"])
    return result


def review_order(plan, questions, lexicon, tasks=None):
    from canvas_model import text_of
    owners = {q["key"]:q["section"] for q in questions}
    sections = list(chapters(questions))
    covered = set()
    previous = -1
    errors = []
    for index, page in enumerate(plan.get("deck", {}).get("pages", []), 1):
        if not isinstance(page, dict):
            continue
        kind = page.get("pageType", "body")
        if kind in ("cover","agenda","sectionAgenda"):
            # Navigation may name several sections; coverage needs substantive content.
            continue
        loc = f"第{index}页"
        section = page.get("section")
        if section not in sections:
            errors.append(loc+"缺少有效的大问题章节。请从问卷的问题树复制章节名称。")
            continue
        order = sections.index(section)
        if order < previous:
            errors.append(loc+"章序倒置。请按人工问卷的大问题顺序展开。")
        previous = max(previous, order)
        if kind == "conclusion" and section != sections[-1]:
            errors.append(loc+"结论页应归入问卷的收尾章节。")
        screens = []
        components = page.get("components",[])
        for comp in components if isinstance(components,list) else []:
            if not isinstance(comp,dict):
                continue
            component = str(comp.get("id","?"))
            at = f"{loc}.{component}"
            ids = comp.get("presents")
            if not isinstance(ids,list) or not ids or not all(isinstance(k,str) and owners.get(k)==section for k in ids):
                errors.append(at+"的主讲问题不属于本章，或尚未登记。跨章依据可在uses中引用。")
                continue
            uses = comp.get("uses", [])
            if not isinstance(uses,list) or not all(isinstance(k,str) and k in owners for k in uses):
                errors.append(at+"引用了未知问题。")
                continue
            ui = comp.get("ui", {})
            ui = ui if isinstance(ui,dict) else {}
            parallel = comp.get("parallel", {})
            clauses = comp.get("clauses",[])
            texts = [text_of(c,lexicon) for c in clauses if isinstance(c,dict)] if isinstance(clauses,list) else []
            screens.append({"component":component, "questions":[q["question"] for q in questions if q["key"] in ids],
                            "uses":uses, "labels":ui.get("labels",[]), "text":texts,
                            "parallel":parallel, "figure":ui.get("figure"), "tables":comp.get("tables",[])})
        if screens:
            covered.add(section)
        if tasks is not None and screens:
            tasks.append({"id":"chapter."+str(index),"kind":"章节归属","section":section,"title":page.get("title"),
                          "requirements":plan.get("materials",{}).get("requirements",[]) if isinstance(plan.get("materials"),dict) else [],
                          "headings":page.get("headings",[]),"components":screens,"speech":page.get("speech",""),
                          "evidence":page.get("evidence",[])})
    for section in sections:
        if section not in covered:
            errors.append("缺少本章的实质内容："+section)
    return errors
