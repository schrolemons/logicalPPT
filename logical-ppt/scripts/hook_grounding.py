"""Prefix-only evidence and target answers for directed presentation links."""
from collections import defaultdict


def prefix_ids(nodes, edges, source):
    """Only an ancestor on this logical path may introduce a prerequisite."""
    incoming = defaultdict(list)
    for edge in edges:
        incoming[edge["to"]].append(edge["from"])
    seen = {source}
    pending = [source]
    while pending:
        for prior in incoming[pending.pop()]:
            if prior not in seen:
                seen.add(prior)
                pending.append(prior)
    return [key for key in nodes if key in seen]


def forward_terms(question, available, unread, nouns):
    """Report registered terms used in a question but introduced only later."""
    return sorted({word for word in nouns if word and word in question
                   and word not in available and word in unread})


def bind_proofs(graph, proofs, nouns, scope, screens=None):
    """Anchor a declared reading to literal source and answer spans in the canvas."""
    if not proofs:
        return
    nodes = {row["id"]: row for row in graph["nodes"]}
    edges = {(e["from"], e["to"]): e for e in graph["edges"]}

    def visible(key):
        if screens is not None:
            return screens[key]
        node = nodes[key]
        return "\n".join([node["summaryTitle"], *node["description"]])

    for pair, proof in proofs.items():
        a, b = pair.split("~")
        label = f"{scope}/{pair}"
        if (a, b) not in edges:
            raise ValueError(f"{label} 没有这条数据流。")
        prefix = prefix_ids(nodes, graph["edges"], a)
        question = proof.get("question") or nodes[a]["hook"]
        if b in prefix:
            raise ValueError(f"{label} 的问题依赖后项，存在环。")
        sources = proof.get("prefix", [])
        if not sources or any(key not in prefix or not quote or quote not in visible(key) for key, quote in sources):
            raise ValueError(f"{label} 承接点的依据须引用本分支已读内容。")
        answer = proof.get("answer", "")
        if not answer or answer not in visible(b):
            raise ValueError(f"{label} 回答须直接引用目标卡的屏显原文。")
        available = "\n".join(visible(k) for k in prefix)
        unread = "\n".join(visible(k) for k in nodes if k not in prefix)
        late = forward_terms(question, available, unread, nouns)
        if late:
            raise ValueError(f"{label} 承接问题提前使用尚未引入的词：{'、'.join(late)}。")
        edges[a,b].update(hook=question, prefixEvidence=sources, answerQuote=answer,
                          answerGoal=nodes[b]["goal"])
