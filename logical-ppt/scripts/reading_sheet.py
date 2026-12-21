"""Render the answered questionnaire for readers independently of slide selection."""
from html import escape

from tree_check import Check, questionnaire, surface


def cell(value):
    return escape(str(value),quote=False).replace("|",r"\|").replace("\r\n","\n").replace("\n","<br>")


def reading_sheet(plan, path):
    check = Check(plan,path.parent)
    result = check.run("answers")
    if not result["ok"]:
        raise ValueError("解构表尚有缺项或无效引用。\n" + "\n".join(
            f"{e['at']}　{e['message']}" for e in result["errors"]))
    _, questions = questionnaire()
    sources = plan["paper"]["sources"]
    inventory = plan["answerObjects"]
    lines = ["# "+plan["paper"]["title"]+" · 论文解构表", "",
             "按原题整理，供阅读论文、回查证据和准备答问。", ""]
    last = None
    for q in questions:
        if q["section"] != last:
            lines.extend(["## "+q["section"],""])
            last = q["section"]
        lines.extend(["### "+q["question"],"", "| 要点 | 回答 | 依据 |","|---|---|---|"])
        for part,group in q["fields"].items():
            field = plan["answers"][q["id"]][part]
            if group and not inventory[group]["items"]:
                absence = inventory[group]["absence"]
                entries = [(part, absence["reason"], absence["evidence"])]
            else:
                answers = ((inventory[group]["items"][i]["name"]+" · "+part,field["rows"][i])
                           for i in inventory[group]["items"]) if group else [(part,field)]
                entries = [(label,"".join(surface(c,check.lexicon) for c in row["clauses"]),row["evidence"])
                           for label,row in answers]
            for label,answer,refs in entries:
                locations = "、".join(dict.fromkeys(sources[r]["locator"] for r in refs))
                lines.append("| "+" | ".join(("**"+cell(label)+"**",cell(answer),cell(locations)))+" |")
        lines.append("")
    return "\n".join(lines)
