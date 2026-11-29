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


def reverse_methods(inventory, groups, mapping, graph, display, support=None):
    """Start at the downstream method pages, independently of the declared challenges."""
    if not isinstance(mapping,dict) or not isinstance(groups,dict) or not isinstance(inventory,dict):
        return ["REVERSE_INPUT: 请先登记四问及原文分支。"]
    errors, linked = [], set()
    positions = {pid:i for i,pid in enumerate(display)}
    q3 = mapping["Q3"]
    roots = q3["解决方法"]
    cases = {key for _,_,key in q3["技术挑战"]}
    def visible(pid,quote):
        return any(contains(line,quote) for line in display.get(pid,[]))
    def reference(ref):
        return isinstance(ref,list) and len(ref)==2 and all(string(s) for s in ref)
    module_pages = {pid for pid,_ in q3["关键模块"]}
    for axis,g in groups.items():
        routes = g["branches"]
        if not (g.get("kind")=="method" or any(b.get("challenge") for b in routes.values())):
            continue
        for member,b in routes.items():
            pid = b["detail"][0]
            names = b.get("challenge",[])
            names = [names] if isinstance(names,str) else names
            source = inventory.get(axis,{}).get(member,{})
            if not isinstance(names,list) or not names or not all(string(n) and n in cases for n in names):
                errors.append(f"REVERSE_METHOD: {pid}展开「{member}」，上位正文须说明对应困难和处理方法。目录或页底提名不足以充当解释。")
                continue
            linked.add(pid)
            factors = source.get("prerequisites",[])
            if not isinstance(factors,list) or not all(string(f) for f in factors):
                errors.append(f"REVERSE_FACTOR: {axis}/{member}.prerequisites需列出后文依赖的因素。")
                continue
            for factor in factors:
                above = [(p,q) for p,q,k in roots if k in names and contains(q,factor) and visible(p,q)]
                def earlier(p,q):
                    if p != pid:
                        return positions.get(p,float("inf")) < positions.get(pid,-1)
                    lines = display.get(pid,[])
                    start = next((i for i,line in enumerate(lines) if contains(line,q)),len(lines))
                    finish = next((i for i,line in enumerate(lines) if contains(line,b["detail"][1])),-1)
                    return start<finish
                if not any(earlier(p,q) for p,q in above) or not visible(pid,factor):
                    errors.append(f"REVERSE_FACTOR: {pid}的「{member}」需在对应上位解法和本页正文都解释「{factor}」。")
    q3pages = [p for p,row in graph["pages"].items() if row["role"]=="content" and "Q3" in row.get("frames",[])]
    start = min((positions[p] for p in linked|module_pages if p in positions),default=len(display))
    for pid in q3pages:
        if positions.get(pid,-1)<start or pid in linked:
            continue
        proof = (support or {}).get(pid,{})
        ref = proof.get("from") if isinstance(proof,dict) else None
        if (reference(ref) and ref[0] in linked and positions[ref[0]]<positions[pid] and visible(*ref)
            and string(proof.get("factor")) and contains(ref[1],proof["factor"])
            and contains(proof.get("explanation"),proof["factor"]) and visible(pid,proof["explanation"])):
            continue
        errors.append(f"REVERSE_PAGE: Q3正文{pid}缺少回指。具体机制需连接到前面的困难与解法；证明或算例需登记其所解释的前页因素。")
    return errors


def factor_flow(pages, names, display):
    """Match independently declared offers and needs in projected reading order."""
    if not isinstance(names,dict) or not names:
        return ["FACTOR_INVENTORY: 从各章分别登记需要交给后文的因素，以及后文实际依赖的因素。"]
    errors, events = [], {}
    for ordinal,page in enumerate(pages):
        pid = page["id"]
        io = page.get("factor_io") or {}
        if not isinstance(io,dict) or set(io)-{"provides","requires"}:
            return [f"FACTOR_SYNTAX: {pid}.factor_io含provides和requires两个可选映射。"]
        for kind,group in io.items():
            if not isinstance(group,dict):
                return [f"FACTOR_SYNTAX: {pid}.{kind}须将因素ID映射到正文原句。"]
            for key,quote in group.items():
                words = names.get(key)
                if not isinstance(words,list) or not words or not all(string(w) for w in words):
                    errors.append(f"FACTOR_NAME: {pid}的{key}需在factor_names登记术语或等义说法。")
                    continue
                if not string(quote) or norm(quote) in {norm(w) for w in words} or not any(contains(quote,w) for w in words):
                    errors.append(f"FACTOR_EXPLAIN: {pid}需给出说明{key}作用的完整正文，不得只列词名。")
                    continue
                matches = [(ordinal,i,norm(line).index(norm(quote))) for i,line in enumerate(display.get(pid,[])) if contains(line,quote)]
                if not matches:
                    errors.append(f"FACTOR_VISIBLE: {pid}.{kind}.{key}在投影中缺少「{quote}」。")
                    continue
                events.setdefault(key,[]).append((min(matches),kind,pid))
    for key in names:
        active = None
        used = False
        for _,kind,pid in sorted(events.get(key,[]),key=lambda item:(item[0],item[1]=="provides")):
            if kind=="provides":
                if active and not used:
                    errors.append(f"FACTOR_UNUSED: {active}解释的{key}在下一次介绍前没有实际用途。")
                active,used=pid,False
            elif active is None:
                errors.append(f"FACTOR_PREREQUISITE: {pid}用到了{key}，前文未给出对应解释。")
            else:
                used=True
        if not active or not used:
            errors.append(f"FACTOR_UNUSED: {key}缺少完整的前置解释与后续使用。")
    return errors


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
