"""Validate directed inputs without requiring a continuation from every member."""
from collections import defaultdict, deque

ORDER_ONLY = {"原页序", "播放顺序", "放映顺序", "时间先后", "仅按时间先后"}


def checked_inputs(nodes, edges, spec, scope):
    """Return witnessed parent-to-child entries and check directed reachability."""
    if not nodes:
        return []
    question = spec.get("question") if isinstance(spec, dict) else None
    if not isinstance(question, str) or not question.strip():
        raise ValueError(f"{scope} 缺少上位问题，无法核对各成员的逻辑入边。")
    children = defaultdict(list)
    for e in edges:
        if e["type"] in ORDER_ONLY:
            continue
        children[e["from"]].append(e["to"])
    result = []
    seen = set()
    entries = spec.get("entries")
    if not isinstance(entries, dict):
        raise ValueError(f"{scope} 的entries须为按成员编号登记的对象。")
    for target, row in entries.items():
        if target not in nodes or not isinstance(row, dict):
            raise ValueError(f"{scope}/{target} 入口没有对应的成员。")
        quote = row.get("answer")
        reason = row.get("reason")
        if not isinstance(quote,str) or not quote.strip() or quote not in nodes[target]:
            raise ValueError(f"{scope}/{target} 入边依据必须摘自目标成员的可见内容。")
        if not isinstance(reason,str) or not reason.strip() or reason.strip() in ORDER_ONLY:
            raise ValueError(f"{scope}/{target} 须说明该成员怎样回答上位问题。")
        result.append({"id": "entry."+target, "from":"@scope","to":target,
                       "type":"上位问题展开","reason":reason,"hook":question,
                       "fromPort":"hook","toPort":"goal","answerQuote":quote})
        seen.add(target)
    queue=deque(seen)
    while queue:
        for target in children[queue.popleft()]:
            if target not in seen:
                seen.add(target)
                queue.append(target)
    missing=set(nodes)-seen
    if missing:
        raise ValueError(f"{scope} 缺少可从上位问题追溯的逻辑入边：{'、'.join(sorted(missing))}。可在此收束，无需补出边。")
    return result
