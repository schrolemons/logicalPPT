"""Sentence boundaries and identity-preserving migration of indexed presentation text."""
import re

# A line break is typographic. Structural labels and diagram operations have their own identity.
STOP = re.compile(r"[。；;]|(?<![A-Za-z]\.)(?<!\.)\.(?![\w.])")
CLOSE = '”’」』）)]】》'
SPACE = re.compile(r"[\r\n\v]+")


STRUCTURAL = {"要点名","清单主题","图签","图式","表格值","结构摘录"}


def phrase_grammars(tokens, phrases, grammar):
    if not isinstance(phrases,list) or len(phrases)<2:
        return False
    start=0
    for part in phrases:
        if not isinstance(part,dict):
            return False
        end=part.get("end")
        if type(end) is not int or not start<end<=len(tokens):
            return False
        signature=" ".join(next(iter(t)) for t in tokens[start:end] if isinstance(t,dict) and len(t)==1)
        if not isinstance(part.get("grammar"),str) or signature not in grammar.get(part["grammar"],()):
            return False
        start=end
    return start==len(tokens)


def flatten(text):
    def join(m):
        left = text[m.start()-1:m.start()]
        right = text[m.end():m.end()+1]
        return " " if left.isascii() and left.isalnum() and right.isascii() and right.isalnum() else ""
    return SPACE.sub(join, text).strip()


def source_units(text):
    """Offsets in one textbox or cell. Individually printed diagram rows are structural units."""
    lines = list(re.finditer(r"[^\r\n\v]+", text))
    if len(lines) > 1 and all("→" in m.group() or "＝" in m.group() for m in lines):
        return [(m.start(),m.end(),"图式") for m in lines]
    result = []
    start = 0
    for match in STOP.finditer(text):
        # Common abbreviations do not terminate an explanation.
        if match.group()=="." and re.search(r"\b(?:e\.g|i\.e|Fig|Eq|Dr|vs|et al)$",text[:match.start()],re.I):
            continue
        end = match.end()
        while end < len(text) and text[end] in CLOSE:
            end += 1
        if text[start:end].strip():
            result.append((start,end,"分句"))
        start = end
    if text[start:].strip():
        result.append((start,len(text),"分句"))
    return result


def merge_units(comp, notes, key, lex):
    """Keep the first historical id so existing citations can resolve after punctuation repair."""
    clauses=comp.get("clauses",[])
    mapped={}
    kept=[]
    for s in clauses:
        tag=s.pop("_unit",None)
        original=s.pop("_whole",None)
        if tag is not None and kept and kept[-1][0]==tag:
            keep=kept[-1][1]
            mapped[s["id"]]=keep["id"]
            continue
        mapped[s["id"]]=s["id"]
        if original is not None:
            s["text"]=original
            s["tokens"]=lex(original)
        kept.append((tag,s))
    comp["clauses"]=[s for _,s in kept]
    def pairs(edges):
        output={}
        for edge in edges:
            a=mapped.get(edge["from"],edge["from"])
            b=mapped.get(edge["to"],edge["to"])
            if a!=b:
                output.setdefault((a,b),{**edge,"from":a,"to":b})
        return list(output.values())
    comp["edges"]=pairs(comp.get("edges",[]))
    for g in comp.get("peerGroups",[]):
        g["members"]=list(dict.fromkeys(mapped.get(n,n) for n in g["members"]))
    for group in notes.get("patterns",{}).get(key,[]):
        bindings={}
        for b in group["bindings"]:
            n=mapped.get(b["node"],b["node"])
            if n in bindings and bindings[n]["role"]!=b["role"]:
                raise ValueError(f"{key}的一整句同时被当作两个菱形角色，请在句内标注成分或修改归属。")
            bindings[n]={**b,"node":n}
        group["bindings"]=list(bindings.values())
        if "paths" in group:
            group["paths"]=[[e["from"],e["to"]] for e in pairs([{"from":a,"to":b} for a,b in group["paths"]])]
    for name in ("edges","handoffs"):
        table=notes.get(name,{}) if name=="edges" else notes.get(name,{}).get(key,{})
        for k in list(table):
            tail=k.rsplit("/",1)[-1]
            if "~" not in tail:continue
            a,b=tail.split("~")
            if a not in mapped or b not in mapped:continue
            a,b=mapped[a],mapped[b]
            dest=k[:-len(tail)]+a+"~"+b
            if dest!=k:
                value=table.pop(k)
                if a!=b:table.setdefault(dest,value)
    entries=notes.get("scopeInputs",{}).get(key,{}).get("entries",{})
    for n in list(entries):
        if mapped.get(n,n)!=n:
            entries.setdefault(mapped[n],entries.pop(n))
    for old,new in mapped.items():
        if old==new:continue
        # A fragment's syntax remains visible only when its spans occur in the merged sentence.
        table=notes.get("nodes",{})
        prior=table.pop(old,{})
        if prior.get("constituents"):
            target=table.setdefault(new,{})
            target["constituents"]=[*target.get("constituents",[]),*prior["constituents"]]
    return mapped
