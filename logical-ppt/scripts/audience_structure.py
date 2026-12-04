"""Check what connects prerequisite figures, paper challenges and named method components."""
from transition_screen import contains, present, string

RELATIONS = {"依赖", "并行", "分支", "替代", "反馈", "分层", "共同约束", "先后", "并列"}


def verify(plan, display):
    if plan["content_graph"]["mode"] != "full":
        return []
    spec = plan.get("audience_map")
    if not isinstance(spec, dict):
        return ["AUDIENCE_MAP: 请先写基础图的后续用途、困难与组件的可见对应、组件之间的联系。见references/audience-structure.md。"]
    errors = []
    pages = {p["id"]: p for p in plan["pages"]}
    order = {pid:i for i,pid in enumerate(pages)}
    graph = plan["content_graph"]
    foundation = {s["id"] for s in graph["sections"] if s.get("purpose") == "foundations"}
    basic = {pid for pid,m in graph["pages"].items() if m.get("section") in foundation and m.get("role") == "content"}
    q3 = plan["argument_map"]["Q3"]

    def witness(ref):
        if isinstance(ref,list) and len(ref)==2:
            pid, quote = ref
            if string(pid) and pid in display and string(quote) and present(display[pid],quote):
                return pid,quote
        elif isinstance(ref,dict):
            pid,edge = ref.get("page"),ref.get("edge")
            if string(pid) and pid in display and isinstance(edge,list) and len(edge)==2 and all(string(v) for v in edge):
                meta=graph["pages"][pid]
                nodes={n["id"]:pages[pid]["blocks"][n["block"]]["anchor"] for n in meta.get("nodes",[])}
                if all(n in nodes and present(display[pid],nodes[n]) for n in edge) and any(
                    [e["from"],e["to"]]==edge for e in meta.get("edges",[])):
                    return pid," ".join(nodes[n] for n in edge)
        return "", ""

    def items(key):
        result = spec.get(key)
        if not isinstance(result,list) or not all(isinstance(x,dict) for x in result):
            errors.append(f"AUDIENCE_SCHEMA: audience_map.{key}应为对象数组。")
            return []
        return result

    supported=set()
    for row in items("foundations"):
        term=row.get("term")
        pid,caption=witness(row.get("read"))
        follow,use=witness(row.get("used"))
        visual=pages.get(pid,{}).get("visual")
        if (not string(term) or pid not in basic or not follow or order[follow]<=order[pid]
                or not contains(caption,term) or not contains(use,term) or not isinstance(visual,dict)):
            errors.append(f"FOUNDATION_FIGURE: {pid or '?'}用一幅有读图任务的图解释「{term}」，引用图上可读的关系和后文使用该关系的原句。")
        else:
            supported.add(pid)
    for pid in sorted(basic-supported):
        errors.append(f"FOUNDATION_USE: {pid}缺少可跟读的基础图及后续用途。")

    names=set()
    bindings=set()
    details=set()
    addressed=set()
    for row in items("components"):
        name=row.get("name"); cases=row.get("answers",[])
        pid,text=witness(row.get("detail"))
        result=row.get("result")
        if not string(name) or (name,pid,text) in bindings or not string(result) or result==name or not contains(text,name) or not contains(text,result):
            errors.append(f"COMPONENT_ROLE: {pid or '?'}请在细讲页点名组件、写出它产生的具体结果。")
            continue
        names.add(name)
        bindings.add((name,pid,text))
        details.update((p,anchor) for p,anchor in q3["关键模块"] if p==pid and contains(text,anchor))
        if not isinstance(cases,list) or not cases or not all(isinstance(c,dict) for c in cases):
            errors.append(f"COMPONENT_CHALLENGE: {name}应指出它回答哪项困难。")
            continue
        for c in cases:
            issue, cue = c.get("challenge"),c.get("cue")
            source=[anchor for _,anchor,group in q3["技术挑战"] if group==issue]
            at,relation=witness(c.get("why"))
            if (not source or not at or order[at]>order[pid] or not string(cue)
                    or cue==name or not any(contains(x,cue) for x in source)
                    or not contains(relation,cue) or not contains(relation,name)):
                errors.append(f"COMPONENT_PAIR: 「{issue}」与「{name}」须在细讲前或同页建立可见对应，引用挑战中的具体词和对应组件。")
            else:addressed.add(issue)
    for challenge in sorted({group for _,_,group in q3["技术挑战"]}-addressed):
        errors.append(f"COMPONENT_UNANSWERED: 难点「{challenge}」未对应到可指认的组件。")
    for pid,anchor in q3["关键模块"]:
        if (pid,anchor) not in details:errors.append(f"COMPONENT_UNNAMED: {pid}「{anchor}」需要实名组件及其作用。")
    links={name:set() for name in names}
    for row in items("relations"):
        a,b,kind,via=(row.get(k) for k in ("from","to","kind","via"))
        pid,text=witness(row.get("shown"))
        if (not string(a) or not string(b) or a not in names or b not in names or a==b or kind not in RELATIONS
                or not string(via) or via in (a,b,kind) or not all(contains(text,v) for v in (a,b,via))):
            errors.append(f"COMPONENT_LINK: {a}与{b}的{kind}关系须上屏，via引用传递的量、共同约束、分支条件或职责。")
        else:
            links[a].add(b);links[b].add(a)
    if names:
        seen=set();pending=[next(iter(names))]
        while pending:
            n=pending.pop()
            if n not in seen:
                seen.add(n);pending.extend(links[n]-seen)
        if seen!=names:
            errors.append("COMPONENT_ISLAND: 总览中有孤立组件。用真实的输入输出或共同目标说明它们怎样构成整套解法。")
    return errors
