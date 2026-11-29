"""Attribute displayed material and spoken sentences independently of slide layout."""
import re
from urllib.parse import urlsplit
from transition_screen import contains, norm, string

LABELS = {"paper":"论文原意", "synthesis":"讲者归纳", "external":"外部补充", "guide":"讲解安排"}


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[。！？])|(?<=[.!?])\s+(?=[A-Z])",text or "") if s.strip()]


def units(page):
    items = {"title":page["title"]}
    items.update((f"b{i}",b["anchor"]) for i,b in enumerate(page["blocks"]))
    items.update((f"s{i}",s) for i,s in enumerate(sentences(page.get("script",""))))
    return items


def check(page, role=None):
    pid = page["id"]
    ledger = page.get("provenance")
    if not isinstance(ledger,dict) or not isinstance(ledger.get("entries"),list) or not string(ledger.get("legend")):
        return [f"ORIGIN_MISSING: {pid}需登记每项内容的来源，并给出听众可见的简明出处。"]
    content, seen, errors = units(page),set(),[]
    for i,e in enumerate(ledger["entries"]):
        where = f"{pid}.provenance.entries[{i}]"
        if not isinstance(e,dict) or not string(e.get("kind")) or e["kind"] not in LABELS or not string(e.get("basis")):
            errors.append(f"ORIGIN_KIND: {where}需要正确的来源类别和具体依据。")
            continue
        kind = e["kind"]
        if kind!="guide" and not string(e.get("locator")):
            errors.append(f"ORIGIN_LOCATOR: {where}请给章节、图表、页码或外部资料中的位置。")
        if kind=="external":
            try:
                url = urlsplit(e.get("url","")) if string(e.get("url")) else None
            except ValueError:
                url = None
            if not url or url.scheme not in ("http","https") or not url.hostname or not string(e.get("work")):
                errors.append(f"ORIGIN_EXTERNAL: {where}需要外部资料的作者或机构、题名及可查的原始链接。")
        keys = e.get("units")
        if not isinstance(keys,list) or not keys or not all(string(k) for k in keys):
            errors.append(f"ORIGIN_UNITS: {where}需列出title、正文组件b序号或讲稿句s序号。")
            continue
        for key in keys:
            if key not in content or key in seen:
                errors.append(f"ORIGIN_UNIT: {where}的{key}重复或不在本页。混合来源的判断应拆为独立句或组件。")
            seen.add(key)
        if kind!="guide" and not contains(ledger["legend"],LABELS[kind]):
            errors.append(f"ORIGIN_LEGEND: {pid}的可见出处未说明「{LABELS[kind]}」。")
    if role in ("content","conclusion") and not any(isinstance(e,dict) and e.get("kind") in ("paper","synthesis","external") and any(isinstance(k,str) and k.startswith("b") for k in (e.get("units") or [])) for e in ledger["entries"]):
        errors.append(f"ORIGIN_BASIS: {pid}正文论点需要可以回查的依据。")
    if missing := sorted(set(content)-seen):
        errors.append(f"ORIGIN_COVERAGE: {pid}缺少{', '.join(missing)}的来源。")
    return errors


def lines(page):
    content = units(page)
    out = []
    for entry in page["provenance"]["entries"]:
        if entry["kind"]=="guide":
            continue
        keys = entry["units"]
        label = LABELS[entry["kind"]]
        source = " ".join(str(entry[k]) for k in ("work","locator","url") if entry.get(k))
        out.append(f"〔{label}〕{source}　{entry['basis']}")
        for key in keys:
            out.append(f"{key}　{content[key]}")
    return out


def speech_sources(page):
    rows = []
    for e in page["provenance"]["entries"]:
        indices = sorted(int(k[1:])+1 for k in e["units"] if k.startswith("s"))
        if not indices or e["kind"]=="guide":
            continue
        ranges = []
        for index in indices:
            if ranges and ranges[-1][1]==index-1:
                ranges[-1][1]=index
            else:
                ranges.append([index,index])
        numbered = "、".join(str(a) if a==b else f"{a}–{b}" for a,b in ranges)
        rows.append(f"第{numbered}句 · {LABELS[e['kind']]}　"+"　".join(
            str(e[k]) for k in ("work","locator","basis","url") if e.get(k)))
    return rows
