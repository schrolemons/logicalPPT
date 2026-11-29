"""Distinguish a general rule from a worked example and its local notation."""
import re
from provenance import units
from transition_screen import string, present


def occurrences(text, literal):
    left = r"(?<![A-Za-z0-9_])" if literal[0].isascii() and literal[0].isalnum() else ""
    right = r"(?![A-Za-z0-9_])" if literal[-1].isascii() and literal[-1].isalnum() else ""
    return re.finditer(left+re.escape(literal)+right,text)


def check(pages,spec,display):
    if not isinstance(spec,list):
        return ["EXAMPLE_INVENTORY: 从原文登记讲解算例及示例专用取值；确无算例时填写空列表。"]
    errors=[]
    all_units={p["id"]:units(p) for p in pages}
    for idx,case in enumerate(spec):
        if (not isinstance(case,dict) or case.get("origin") not in ("paper","adapted","supplement")
            or not all(string(case.get(k)) for k in ("name","locator","source_example"))
            or not isinstance(case.get("literals"),dict) or not case["literals"]
            or not all(string(k) and string(v) for k,v in case["literals"].items())
            or not isinstance(case.get("pages"),dict) or not case["pages"]):
            errors.append(f"EXAMPLE_SCHEMA: cases[{idx}]须登记原例、原文位置、类型、示例专用取值及它代表的一般概念、使用页。")
            continue
        if case["origin"]!="paper" and not all(string(case.get(k)) for k in ("gap","added")):
            errors.append(f"EXAMPLE_NEED: {case['name']}请说明原例缺少或过于复杂的哪一步，以及讲者只补了哪些内容。")
        for pid,row in case["pages"].items():
            if (pid not in all_units or not isinstance(row,dict) or not string(row.get("cue"))
                or not isinstance(row.get("example"),list) or not row["example"]
                or not isinstance(row.get("general",[]),list)):
                errors.append(f"EXAMPLE_PAGE: {case['name']}.{pid}需绑定示例单元、可见的示例提示和同页一般性判断。")
                continue
            ex=row["example"]; gen=row.get("general",[])
            if not all(string(k) and k in all_units[pid] for k in [*ex,*gen]) or set(ex)&set(gen):
                errors.append(f"EXAMPLE_SCOPE: {pid}示例和通则不能同时绑定同一单元，且必须引用已有单元。")
                continue
            if not present(display.get(pid,[]),row["cue"]):
                errors.append(f"EXAMPLE_CUE: {pid}请在屏显标明算例适用范围「{row['cue']}」。")
        for pid,items in all_units.items():
            row=case["pages"].get(pid,{})
            examples=row["example"] if isinstance(row,dict) and isinstance(row.get("example"),list) else []
            visible_items=dict(items)
            legend=next((p.get("provenance",{}).get("legend") for p in pages if p["id"]==pid),None)
            for index,line in enumerate(display.get(pid,[])):
                if line!=legend and not any(line in source for source in items.values()):
                    visible_items[f"screen{index}"]=line
            for uid,line in visible_items.items():
                if uid in examples:continue
                for literal,concept in case["literals"].items():
                    # A local value may illustrate the named concept if the mapping is explicit.
                    plain=re.sub(re.escape(concept)+r"[（(](?:例|如|例如|本例取|本例为)\s*"+re.escape(literal)+r"[）)]","",line)
                    if next(occurrences(plain,literal),None):
                        errors.append(f"EXAMPLE_LEAK: {pid}.{uid}「{literal}」是算例取值。通则写「{concept}」或「{concept}（如{literal}）」，具体运算归入有图注的算例。")
    if not spec and any(re.search(r"讲者(?:构造|自拟|设定)的?(?:算例|示例|例子)",t) for items in all_units.values() for t in items.values()):
        errors.append("EXAMPLE_INVENTORY: 正文出现讲者补例，请登记来源与补例理由。")
    return list(dict.fromkeys(errors))
