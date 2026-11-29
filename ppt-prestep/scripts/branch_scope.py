"""Replay a source-derived inventory against the visible overview and its branches."""
from transition_screen import InputError, contains, norm, obj, string


def branches(inventory, groups, argument_map, graph, display):
    errors = []
    order = {pid: i for i, pid in enumerate(display)}
    body = {p for p, row in graph["pages"].items() if row["role"] == "content"}

    def locate(ref, path):
        if not isinstance(ref, list) or len(ref) != 2 or not all(string(v) for v in ref):
            raise InputError(f"BRANCH_REF: {path}须写成[页ID,正文引文]。")
        pid, quote = ref
        if len(norm(quote)) < 5 or pid not in body:
            raise InputError(f"BRANCH_BODY: {path}须引用正文的具体判断。")
        hits = [(order[pid], i, norm(line).index(norm(quote))) for i,line in enumerate(display.get(pid, []))
                if contains(line, quote)]
        if not hits:
            errors.append(f"BRANCH_VISIBLE: {path}在{pid}找不到「{quote}」。")
            return None
        return min(hits)

    expected = obj(inventory, "SCOPE_SOURCE: scope_inventory")
    routes = obj(groups, "SCOPE_GROUPS: branch_groups")
    if not expected or set(expected) != set(routes):
        raise InputError(f"SCOPE_AXES: 比较原文范围与讲解范围。缺少{sorted(set(expected)-set(routes))}，多出{sorted(set(routes)-set(expected))}。")
    used_challenges = set()
    solutions = (argument_map or {}).get("Q3", {}).get("解决方法", [])
    challenges = (argument_map or {}).get("Q3", {}).get("技术挑战", [])
    witnesses = []
    for axis, members in expected.items():
        obj(members, f"SCOPE_MEMBERS: {axis}")
        group = obj(routes[axis], f"SCOPE_GROUP: {axis}")
        relation = group.get("relation")
        if not members or relation not in ("并列", "先总后分", "单项") or (len(members)==1) != (relation=="单项"):
            raise InputError(f"SCOPE_RELATION: {axis}需给出成员；一项写单项，多项写并列或先总后分。")
        assigned = obj(group.get("branches"), f"SCOPE_BRANCHES: {axis}")
        if set(members) != set(assigned):
            errors.append(f"SCOPE_COVERAGE: {axis}缺少{sorted(set(members)-set(assigned))}，多出{sorted(set(assigned)-set(members))}。")
        overview = group.get("overview")
        top = locate(overview, f"{axis}.overview") if relation=="先总后分" or overview is not None else None
        details, cues = set(), set()
        for key, source in members.items():
            path = f"{axis}/{key}"
            obj(source, f"SCOPE_SOURCE: {path}")
            if type(source.get("page")) != int or source["page"] < 1 or not all(string(source.get(k)) for k in ("section","quote","factor")):
                raise InputError(f"SCOPE_SOURCE: {path}需给PDF页码page、章节section、原文短引quote与可追踪因素factor。")
            if key not in assigned:
                continue
            item = obj(assigned[key], path)
            detail = item.get("detail")
            end = locate(detail, path+".detail")
            factor = source["factor"]
            specific = item.get("specific", factor)
            if not string(specific):
                raise InputError(f"BRANCH_FACTOR: {path}.specific需给具体实现名。")
            if norm(specific) != norm(factor):
                bridge = item.get("bridge")
                link = locate(bridge, path+".bridge")
                if (bridge[0] != detail[0] or not all(contains(bridge[1], token) for token in (factor,specific)) or
                    (end is not None and link is not None and link > end)):
                    errors.append(f"BRANCH_MAPPING: {path}需在细讲页先交代「{factor}」如何落实为「{specific}」。")
            if not contains(detail[1],specific):
                errors.append(f"BRANCH_FACTOR: {path}在{detail[0]}的具体解法须解释「{specific}」。")
            signature = (detail[0],norm(detail[1]))
            if signature in details:
                errors.append(f"BRANCH_DISTINCT: {path}与另一支重复使用同一具体解释。")
            details.add(signature)
            if overview is not None:
                cue = source.get("cue", key)
                if not string(cue) or not contains(overview[1],cue) or norm(cue) in cues:
                    errors.append(f"BRANCH_PREVIEW: {path}需要总述中该支独有的预告。")
                else:
                    cues.add(norm(cue))
                if top is not None and end is not None and top >= end:
                    errors.append(f"BRANCH_ORDER: {path}须先展示总述，再展示具体做法。")
            problem = item.get("challenge")
            problems = problem if isinstance(problem,list) else [problem] if problem is not None else []
            if "challenge" in item:
                if not problems or not all(string(p) for p in problems):
                    raise InputError(f"BRANCH_CHALLENGE: {path}.challenge需引用一个或多个Q3困难名。")
                trace = obj(item.get("trace"), f"BRANCH_TRACE: {path}.trace")
                stages = [trace.get(k) for k in ("when", "do", "result")]
                if not all(string(v) for v in stages) or len({norm(v) for v in stages})!=3:
                    raise InputError(f"BRANCH_TRACE: {path}分别给出具体条件when、操作do和后果result的屏显引文。")
                lines = display.get(detail[0], [])
                if (not contains(detail[1],stages[1]) or not all(any(contains(line,v) for line in lines) for v in stages)
                    or not string(source.get("effect")) or not contains(stages[2],source["effect"])):
                    errors.append(f"BRANCH_TRACE: {path}在{detail[0]}需展示成立条件、具体操作及符合原文的结果「{source.get('effect','')}」。")
            for problem in problems:
                used_challenges.add(problem)
                roots = [(p,q) for p,q,c in solutions if c==problem and contains(q, factor)]
                if not roots or not any(c==problem for _,_,c in challenges):
                    errors.append(f"BRANCH_DERIVATION: {path}找不到同时回应「{problem}」并给出「{factor}」的上位解法。")
                else:
                    positions = [locate([p,q],path+".solution") for p,q in roots]
                    if end is not None and not any(pos is not None and pos < end for pos in positions):
                        errors.append(f"BRANCH_ORDER: {path}应在具体解释前给出对应的上位解法。")
                    if any(norm(q) == norm(detail[1]) for _,q in roots):
                        errors.append(f"BRANCH_DETAIL: {path}重复了上位解法。请指出机制、操作、条件或可检验的中间结果。")
            witnesses.append(dict(axis=axis, member=key, factor=factor, detail=detail, challenges=problems))
    for missing in sorted({c for _,_,c in challenges} - used_challenges):
        errors.append(f"BRANCH_CHALLENGE: Q3困难「{missing}」还没有连接到解释具体做法的分支。")
    return list(dict.fromkeys(errors)), witnesses


def audit(inventory, groups, argument_map, graph, display, required):
    if inventory is None and groups is None and not required:
        return {"status":"unassessed","errors":[],"witnesses":[]}
    try:
        errors, rows = branches(inventory, groups, argument_map, graph, display)
    except InputError as exc:
        errors, rows = [str(exc)], []
    return {"status":"failed" if errors else "passed","errors":errors,"witnesses":rows}


def overview_labels(pages, groups):
    """A declared overview relation must actually be represented by a checked group."""
    pairs = [(g["overview"], branch["detail"]) for g in (groups or {}).values()
             if g.get("relation") == "先总后分" for branch in g["branches"].values()]
    errors = []
    for page in pages:
        pid = page["id"]
        if page.get("relation")=="先总后分" and not any(a[0]==pid for a,b in pairs):
            errors.append(f"BRANCH_GROUP: {pid}标为先总后分，需绑定这一页的总述和对应分支。")
        incoming = page.get("incoming",{})
        if incoming.get("type")=="先总后分" and not any(a[0]==incoming.get("from") and b[0]==pid for a,b in pairs):
            errors.append(f"BRANCH_GROUP: {pid}的翻页需绑定前页总述与本页的具体展开。")
        for edge in page.get("component_edges",[]):
            if edge["type"]=="先总后分":
                left,right = (page["blocks"][edge[k]]["anchor"] for k in ("from","to"))
                if not any(a[0]==b[0]==pid and contains(left,a[1]) and contains(right,b[1]) for a,b in pairs):
                    errors.append(f"BRANCH_GROUP: {pid}组件{edge['from']}→{edge['to']}须对应总述与具体解释。")
    return errors
