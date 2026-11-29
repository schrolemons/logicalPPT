"""Paper-specific vocabulary, finite sentence patterns and local reference resolution."""
import re
from provenance import sentences, units
from transition_screen import present, string

# Slot order sets direction. Additional scope and context are optional, explicit witnesses.
PATTERNS = {
    "action": ("actor", "verb", "object"),
    "transfer": ("sender", "verb", "payload", "receiver"),
    "transform": ("input", "verb", "output"),
    "comparison": ("subject", "criterion", "reference"),
    "condition": ("condition", "operation", "effect"),
    "definition": ("term", "property"),
    "evidence": ("subject", "measurement", "result"),
}
GENERIC = re.compile(r"(?:该方法|本方法|该系统|本方案)(?:能够|可以|有效地?|显著地?)?(?:提高效率|提升性能|优化效果|解决问题|进行处理)(?:[。！？.!?]|$)")
TWO_PARTS = (("foundations", "基础知识补充"), ("paper_reading", "论文精读"))


def parts(graph):
    sections = graph.get("sections", [])
    if len(sections) != 2 or any(s.get("purpose") != key or name not in s.get("title", "")
                                 for s, (key, name) in zip(sections, TWO_PARTS)):
        return ["SECTION_PURPOSE: 完整报告的两个章节依次为基础知识补充、论文精读。可追加本篇副标题。"]
    return []


def phrases(value):
    return isinstance(value, list) and bool(value) and all(string(x) for x in value)


def check(pages, graph, spec, display):
    if not isinstance(spec, dict) or not isinstance(spec.get("patterns"), list):
        return ["SENTENCE_SPEC: 完整报告需要sentence_design.vocabulary、families和patterns。"]
    vocab = spec.get("vocabulary")
    families = spec.get("families")
    if (not isinstance(vocab, dict) or not vocab or
        not all(string(k) and isinstance(v, dict) and phrases(v.get("forms")) and string(v.get("source"))
                for k, v in vocab.items()) or not isinstance(families, list)):
        return ["SENTENCE_VOCAB: 每个成分需有稳定ID、可见词段forms和原文或归纳依据source。families须为列表。"]
    errors, covered, contexts = [], set(), {}
    by_page = {p["id"]: units(p) for p in pages}
    for idx, f in enumerate(families):
        if (not isinstance(f, dict) or not phrases(f.get("heads")) or not phrases(f.get("members"))
            or any(m not in vocab for m in f["members"]) or len(set(f["members"])) != len(f["members"])
            or ("bare" in f and not phrases(f["bare"]))):
            return [f"SENTENCE_FAMILY: families[{idx}]需要简称heads和可能所指的已登记成员ID。"]
    for i, row in enumerate(spec["patterns"]):
        if isinstance(row,list) and len(row)>=3 and all(string(v) for v in row):
            page,unit,kind,*words=row
            roles=PATTERNS.get(kind,())
            if not roles or kind=="transfer" or len(words)!=len(roles):
                errors.append(f"SENTENCE_SCHEMA: patterns[{i}]简写格式为[页,单元,范式,按顺序排列的词段]。交接请注明端点与语序。")
                continue
            slots={}
            vocab=dict(vocab)
            for j,(role,word) in enumerate(zip(roles,words)):
                key=f"#{i}.{j}"
                vocab[key]={"forms":[word]}
                slots[role]=key
            row={"page":page,"unit":unit,"kind":kind,"slots":slots}
        if not isinstance(row, dict):
            errors.append(f"SENTENCE_SCHEMA: patterns[{i}]需要一条语句范式。")
            continue
        pid, uid, kind = (row.get(k) for k in ("page", "unit", "kind"))
        slots, context = row.get("slots"), row.get("context", [])
        if (not all(string(x) for x in (pid, uid, kind)) or uid not in by_page.get(pid, {})
            or kind not in PATTERNS or not isinstance(slots, dict) or set(slots) != set(PATTERNS[kind])
            or not all(string(v) and v in vocab for v in slots.values())
            or not isinstance(context, list) or not all(isinstance(k,str) and k in by_page[pid] and k.startswith("b") and k!=uid for k in context)):
            errors.append(f"SENTENCE_SCHEMA: patterns[{i}]({pid}.{uid})请核对范式名称、必需槽位、成分ID与同页上下文。")
            continue
        where = f"{pid}.{uid}"
        def text_for(key):
            value = by_page[pid][key]
            return value if key.startswith("s") or present(display.get(pid, []), value) else ""
        target = text_for(uid)
        evidence = [text_for(k) for k in context]
        if uid in context or len(context)!=len(set(context)):
            errors.append(f"SENTENCE_CONTEXT: {where}不可重复引用本句或同一端点。")
        if context and not all(evidence):
            errors.append(f"SENTENCE_CONTEXT: {where}声明的图题、列标题或端点在屏幕上缺失。")
        contexts.setdefault((pid,uid), []).extend(evidence)
        # All roles may reside in a single statement. A diagram can bind endpoints in adjacent labels.
        # The action always belongs to the assertion itself; a slide elsewhere cannot supply it.
        if not target:
            errors.append(f"SENTENCE_VISIBLE: {where}缺少原句。请在实际投影保留该关系，或重新绑定改写后的句子。")
        else:
            def fit(sentence,role):
                nearby = [sentence] if role in ("verb","operation","measurement","property","criterion") else [sentence,*evidence]
                return any(w in text for w in vocab[slots[role]]["forms"] for text in nearby)
            if not any(all(fit(sentence,role) for role in PATTERNS[kind]) for sentence in sentences(target)):
                errors.append(f"SENTENCE_BINDING: {where}需要在同一句或明确相连的图元中读出全部角色。")
            for role in PATTERNS[kind]:
                options = vocab[slots[role]]["forms"]
                hay = [target] if role in ("verb","operation","measurement","property","criterion") else [target,*evidence]
                if not any(word in part for word in options for part in hay):
                    errors.append(f"SENTENCE_SLOT: {where}「{target}」的{kind}.{role}缺少「{'／'.join(options)}」。请写明该角色，或绑定同图的可见端点。")
            # A single-sentence transfer is directional. A reordered or negated assertion must not pass by matching a bag of nouns.
            if kind=="transfer":
                sequence=row.get("sequence")
                if not isinstance(sequence, list) or len(sequence)!=4 or not all(isinstance(x,str) for x in sequence) or set(sequence)!=set(PATTERNS[kind]):
                    errors.append(f"SENTENCE_ORDER: {where}为transfer声明四个槽位在本句的实际语序。")
                elif context:
                    topology=graph["pages"][pid]
                    def endpoints(role):
                        words=vocab[slots[role]]["forms"]
                        return {n["id"] for n in topology.get("nodes",[])
                                if f"b{n['block']}" in context and any(word in n["anchor"] for word in words)}
                    starts,ends=endpoints("sender"),endpoints("receiver")
                    if not any(e["from"] in starts and e["to"] in ends for e in topology.get("edges",[])):
                        errors.append(f"SENTENCE_DIRECTION: {where}绑定的图元没有按所声明的发送方→接收方连接。请检查方向和载荷。")
                else:
                    pos=0
                    for role in sequence:
                        ends=[target.find(w,pos)+len(w) for w in vocab[slots[role]]["forms"] if target.find(w,pos)>=0]
                        if not ends:
                            errors.append(f"SENTENCE_ORDER: {where}的发送方、接收方、动作或载荷次序与登记的语义不符。")
                            break
                        pos=min(ends)
        if uid.startswith("b"):
            covered.add(pid)
    qualifiers = sorted({w for f in families for m in f["members"] for w in vocab[m]["forms"]},
                        key=lambda w:(-len(w),w))
    bare = {h for f in families for h in f.get("bare",[])}
    for p in pages:
        pid=p["id"]
        if graph["pages"][pid]["role"] in ("content","conclusion") and pid not in covered:
            errors.append(f"SENTENCE_COVERAGE: {pid}的正文主张缺少语句范式。选择本篇的定义、交接、变换、条件、对照或结果。")
        all_units=dict(by_page[pid])
        authored=set(all_units.values())
        for line_index,line in enumerate(display.get(pid,[])):
            if line not in authored and not any(line in a for a in authored):
                all_units[f"screen{line_index}"]=line
        for uid, value in all_units.items():
            for sent in sentences(value):
                stripped = sent
                for phrase in qualifiers:
                    stripped = stripped.replace(phrase," ")
                # Generic subject + generic payload in a transfer can remain ambiguous even when every word is technical.
                if any(re.search(r"(?:^|[，。；])"+re.escape(subject)+r"(?:将|把|向|给)"+re.escape(obj),stripped)
                       for subject in bare for obj in bare if subject!=obj):
                    errors.append(f"SENTENCE_REFERENT: {pid}.{uid}「{sent}」同时省略了动作两端的成员身份。请写明具体的发送方及对象。")
                if GENERIC.search(sent):
                    errors.append(f"SENTENCE_VAGUE: {pid}.{uid}「{sent}」请说明哪种操作改变了什么结果，并给出成立条件或比较口径。")
                for f in families:
                    # A free-standing node label also needs a qualifier unless its declared context identifies it.
                    free=[word for word in f.get("bare",[]) if sent.strip(" 。！？：:") == word]
                    for head in [*f["heads"],*free]:
                        # Use literal forms only; authors may register longer ambiguous phrases.
                        for hit in re.finditer(re.escape(head), sent):
                            if any(start <= hit.start() and hit.end() <= start+len(word)
                                   for member in f["members"] for word in vocab[member]["forms"]
                                   for start in (m.start() for m in re.finditer(re.escape(word),sent))):
                                continue
                            nearby=[sent,*contexts.get((pid,uid),[])]
                            matches=[m for m in f["members"] if any(w in t for w in vocab[m]["forms"] for t in nearby)]
                            if len(matches)!=1:
                                errors.append(f"SENTENCE_REFERENT: {pid}.{uid}「{head}」在本句或绑定的图题中无法唯一指向成员。可选「{'／'.join(vocab[m]['forms'][0] for m in f['members'])}」。")
    return list(dict.fromkeys(errors))
