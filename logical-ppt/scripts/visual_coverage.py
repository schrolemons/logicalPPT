"""Compare the reading plan with independently verified slide witnesses."""
from transition_screen import contains, norm, string

FORMS = {"original", "flow", "sequence", "graph", "comparison", "chart"}


def forms(visual):
    raw=visual.get("form")
    return raw if isinstance(raw,list) else [raw]


def figure_atoms(review, pages, topology):
    library = review.get("atoms")
    gaps = review.get("gaps", {})
    if not isinstance(library,dict) or not isinstance(gaps,dict):
        return ["FIG_ATOMS: source_figures.atoms登记独立原图或子图，gaps说明原文在哪些环节没有适用原图。"]
    errors, done, roles, originals = [], set(), set(), set()
    for key,atom in library.items():
        if (not string(key) or not isinstance(atom,dict) or type(atom.get("page"))!=int or atom["page"]<1
            or not string(atom.get("reference")) or atom.get("role") not in ("方法","结果","基础")):
            errors.append(f"FIG_ATOM: {key}需给PDF页码、原图号及用途role（方法、结果或基础）。")
            continue
        identity = (atom["page"],norm(atom["reference"]))
        if identity in originals:
            errors.append(f"FIG_DUPLICATE: {key}重复登记了同一原图。多次引用请沿用同一个原子ID。")
        originals.add(identity)
        roles.add(atom["role"])
        for use in review["selected"]:
            if not isinstance(use,dict) or use.get("atom") != key:
                continue
            pid = use.get("on")
            page = pages.get(pid, {}) if string(pid) else {}
            if use.get("page")!=atom["page"] or use.get("reference")!=atom["reference"]:
                errors.append(f"FIG_IDENTITY: {pid}引用的{key}与登记的PDF页码或原图号不符。")
            if not any(contains(b["anchor"],use.get("claim")) for b in page.get("blocks",[])):
                errors.append(f"FIG_CLAIM: {pid}须指出{key}支撑的可见正文论断。")
            frame = {"方法":"Q3","结果":"Q4"}.get(atom["role"])
            if page and topology.get(pid,{}).get("role")=="content" and (not frame or frame in page["questions"]):
                done.add(key)
    for role in ("方法","结果"):
        if role not in roles and not string(gaps.get(role)):
            errors.append(f"FIG_REVIEW_ROLE: 请从原文选出支撑「{role}」的关键插图或表格；原文无适用图时在gaps说明出处及理由。")
    for key in sorted(set(library)-done):
        errors.append(f"FIG_UNUSED: 原文的关键图{key}尚未引用到对应正文。")
    for use in review["selected"]:
        if not isinstance(use,dict) or not string(use.get("atom")) or use["atom"] not in library:
            errors.append("FIG_UNKNOWN: 选图须通过atom引用已登记的原图。")
    return errors


def assigned(plan, question, role):
    return {row[0] for row in plan.get("argument_map", {}).get(question, {}).get(role, [])}


def visual_plan(plan):
    errors = []
    pages = {p["id"]: p for p in plan["pages"]}
    planned = {pid for pid,p in pages.items() if p.get("visual")}
    for pid in sorted(planned | assigned(plan, "Q3", "关键模块")):
        visual = pages.get(pid, {}).get("visual")
        if not isinstance(visual, dict) or not all(isinstance(visual.get(k), str) and visual[k].strip() for k in ("purpose", "trace")):
            errors.append(f"FIG_READING: {pid}需在visual.purpose写明读图任务，在trace交代顺图能读出的关系。")
        elif not forms(visual) or not all(string(f) and f in FORMS for f in forms(visual)):
            errors.append(f"FIG_FORM: {pid}需为读图任务选择图形类型form，可选{', '.join(sorted(FORMS))}。")
    if not (planned & assigned(plan, "Q4", "结果")):
        errors.append("FIG_RESULT_PLAN: 请在至少一页主要结果正文登记图表及其读法。")

    review = plan.get("source_figures")
    if not isinstance(review, dict) or not isinstance(review.get("selected"), list):
        errors.append("FIG_SOURCE_REVIEW: 请先在底稿source_figures.selected登记从PDF选出的核心原图及目标页。没有适用原图时填空数组，并说明依据。")
    elif not review["selected"]:
        reason = review.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            errors.append("FIG_SOURCE_REASON: 原图清单为空。请注明核对过的原文位置、为何需要重绘。")
    else:
        for original in review["selected"]:
            if not isinstance(original, dict) or not isinstance(original.get("on"), str) or type(original.get("page")) is not int or original["page"] < 1 or not isinstance(original.get("reference"), str) or not original["reference"].strip():
                errors.append("FIG_SOURCE_ENTRY: 每项选图需给出目标页on、从1起算的PDF页码page和原图号reference。")
                continue
            pid, pdf_page, ref = original["on"], original["page"], original["reference"]
            if pid not in planned:
                errors.append(f"FIG_SOURCE_TARGET: PDF第{pdf_page}页「{ref}」的目标页{pid}需存在并登记读图任务。")
    if isinstance(review, dict) and isinstance(review.get("selected"),list):
        errors.extend(figure_atoms(review,pages,plan.get("content_graph",{}).get("pages",{})))
    return errors


def coverage(plan, pages, slide_numbers, pdf_hash=None):
    errors = visual_plan(plan)
    if errors:
        return errors
    by_number = {p["slide"]: p for p in pages}
    witnesses = {p["id"]: by_number.get(n, {}) for p, n in zip(plan["pages"], slide_numbers)}
    roles = plan.get("content_graph", {}).get("pages", {})
    method = {p["id"] for p in plan["pages"] if "Q3" in p.get("questions", [])
              and roles.get(p["id"], {}).get("role") == "content"}
    def illustrated(pid):
        row = witnesses.get(pid, {})
        return any(row.get(k) for k in ("figures", "diagrams", "comparisons", "charts"))
    selected = plan["source_figures"]["selected"]
    if not selected and not any(f.get("kind") == "redraw" for pid in method for f in witnesses.get(pid, {}).get("figures", [])):
        errors.append("FIG_SOURCE_REDRAW: 无合适原图时，请在方法正文按原文给出的步骤制作并核验带出处的机制图。")
    for original in selected:
        pid, pdf_page, ref = original["on"], original["page"], original["reference"]
        if not any(f.get("kind") == "original" and f.get("page") == pdf_page and norm(f["reference"]) == norm(ref)
                   and (pdf_hash is None or f.get("pdf_sha256","").lower()==pdf_hash)
                   for f in witnesses.get(pid, {}).get("figures", [])):
            errors.append(f"FIG_ORIGINAL: {pid}应展示已选PDF第{pdf_page}页「{ref}」。将对应原图及来源登记到本页并核验。")
    if not any(witnesses.get(p, {}).get("figures") for p in method):
        errors.append("FIG_METHOD: 请把原图或有来源的重绘放在讲解方法的Q3正文。")
    required = assigned(plan, "Q3", "关键模块") | {p["id"] for p in plan["pages"] if p.get("visual")}
    for pid in sorted(required):
        if not illustrated(pid):
            errors.append(f"FIG_RELATION: {pid}承担关键模块或已规划读图任务。请用可核验的原图、带边关系图、对照表或数据图呈现本页关系。")
    for page in plan["pages"]:
        if not page.get("visual"):
            continue
        pid, options = page["id"],forms(page["visual"])
        row = witnesses.get(pid,{})
        actual = {d["kind"] for d in row.get("diagrams",[])} | {f["kind"] for f in row.get("figures",[])}
        actual.update(k for k in ("comparison","chart") if row.get(k+"s"))
        if actual.isdisjoint(options):
            errors.append(f"FIG_FORM: {pid}应使用能表达相应关系的图形{options}，实际证据类型为{sorted(actual)}。")
    if not any(illustrated(pid) for pid in assigned(plan, "Q4", "结果")):
        errors.append("FIG_RESULT: 请在Q4实际呈现主要结果的页上核验关键图表。理论结果可用推导图或同一计数口径的对照表。")
    return errors
