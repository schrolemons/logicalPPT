"""Prepare independent, screen-only readings and join returned scores to real transitions."""
import argparse
import json
from pathlib import Path
import random
import re
from transition_screen import digest, present, read, save

def strip_page_number(text,number,footer=False):
    if not isinstance(text,str) or not number:return text
    if footer or re.match(r"^\s*(?:出处|来源|资料来源|Sources?|References?)\s*[:：|｜]",text,re.I):
        # A bare dot in a figure number (e.g. Fig. 2.3) is part of the citation.
        return re.sub(rf"\s*[｜|·•]\s*(?:第\s*)?0*{number}(?:\s*/\s*\d+)?\s*(?:页)?\s*$","",text)
    return text

def visible(page,number=None):
    """Whitelist display text. In a talk plan, anchors are the public face of blocks."""
    result = {}
    for key in ("section", "title"):
        if isinstance(page.get(key), str):
            result[key] = page[key]
    blocks = []
    for block in page.get("blocks", []):
        public = {k: block[k] for k in ("position", "heading", "text", "anchor", "caption", "labels")
                  if isinstance(block.get(k), str) or
                  (isinstance(block.get(k), list) and all(isinstance(v, str) for v in block[k]))}
        if public:
            for k,v in public.items():
                public[k]=[strip_page_number(s,number) for s in v] if isinstance(v,list) else strip_page_number(v,number)
            blocks.append(public)
    if blocks:
        result["blocks"] = blocks
    diagram=page.get("content",{})
    if isinstance(diagram,dict) and diagram.get("edges"):
        nodes={n["id"]:n["block"] for n in diagram.get("nodes",[])}
        # The type is an author-side constraint. Only the endpoints/order are visible here.
        result["图示连线"]=[f"组件{nodes[e['from']]+1} → 组件{nodes[e['to']]+1}" for e in diagram["edges"]]
    if not blocks and isinstance(page.get("screen"), list):
        if not all(isinstance(line, str) for line in page["screen"]):
            raise ValueError("Expected a list of printable lines")
        result["screen"] = [strip_page_number(s,number) for s in page["screen"]]
    if len(result.keys() - {"section", "title"}) == 0:
        raise ValueError("Page has no whitelisted visible body. Export printable text/labels to screen first.")
    if isinstance(page.get("footer"), str):
        result["footer"] = strip_page_number(page["footer"],number,footer=True)
    return result

def prepare(args):
    raw = read(args.screen)
    pages = [visible(p,n) for n,p in enumerate(raw if isinstance(raw,list) else raw["pages"],1)]
    n = len(pages)
    if n < 4:
        raise ValueError("Need four pages to form non-neighbour controls")
    genuine = [(i,i+1) for i in range(n-1)]
    rng = random.Random(args.seed)
    controls = rng.sample([(i,j) for i in range(n) for j in range(n) if abs(j-i)>=2], 3)
    mixed = genuine + controls
    rng.shuffle(mixed)
    for name, pairs in [("A", genuine), ("B", mixed)]:
        packet, key = [], []
        for i,(a,b) in enumerate(pairs,1):
            token = f"{name}{i:02}"
            packet.append({"item":token,"前页":pages[a],"后页":pages[b]})
            key.append({"item":token,"from":a+1,"to":b+1,"adjacent":(a,b) in genuine})
        save(args.out/"packets"/f"{name}.json",packet)
        save(args.out/"keys"/f"{name}.json",key)
    save(args.out/"binding.json",{"screen_sha256":digest(args.screen),"seed":args.seed,
         "files":{f"{d}/{p}.json":digest(args.out/d/f"{p}.json") for d in ("keys","packets") for p in ("A","B")}})

def score(args):
    binding = read(args.out/"binding.json")
    for rel, expected in binding["files"].items():
        if digest(args.out/rel) != expected:
            raise ValueError(f"Packet or key changed: {rel}")
    combined, controls = {}, []
    for name, file in [("A",args.a),("B",args.b)]:
        keys = {k["item"]:k for k in read(args.out/"keys"/f"{name}.json")}
        packets = {k["item"]:k for k in read(args.out/"packets"/f"{name}.json")}
        raw = read(file)
        rows = raw if isinstance(raw,list) else raw["scores"]
        if len(rows)!=len(keys) or {r["item"] for r in rows}!=set(keys):
            raise ValueError(f"Missing, duplicate, or extra items from reader {name}")
        for row in rows:
            if type(row["score"])!=int or row["score"] not in (0,1,2) or not all(isinstance(row.get(f), str) and row[f].strip() for f in ("prior","next","why")):
                raise ValueError(f"Score must have two item-specific excerpts and a rationale: {row['item']}")
            def leaves(x):
                if isinstance(x,str):yield x
                elif isinstance(x,list):
                    for v in x:yield from leaves(v)
                elif isinstance(x,dict):
                    for v in x.values():yield from leaves(v)
            for field, side in (("prior","前页"),("next","后页")):
                if not present(leaves(packets[row["item"]][side]), row[field]):
                    raise ValueError(f"{row['item']}: {field} is not an excerpt from its side")
            key = keys[row["item"]]
            edge = (key["from"],key["to"])
            if key["adjacent"]:
                combined.setdefault(edge,{})[name]=row
            else:
                controls.append({**key,**row})
    real = [{"from":a,"to":b,"min":min(x["score"] for x in readers.values()),"readers":readers}
            for (a,b),readers in sorted(combined.items())]
    save(args.out/"comparison.json",{"screen_sha256":binding["screen_sha256"],"real":real,"controls":controls,
         "reader_files":{name:digest(p) for name,p in (("A",args.a),("B",args.b))},
         "counts":{str(i):sum(r["min"]==i for r in real) for i in (0,1,2)}})

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    subs=parser.add_subparsers(dest="command", required=True)
    p=subs.add_parser("prepare")
    p.add_argument("screen",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--seed",type=int,default=41)
    s=subs.add_parser("score")
    for key in ("out","a","b"):
        s.add_argument(key,type=Path)
    args=parser.parse_args()
    (prepare if args.command=="prepare" else score)(args)
