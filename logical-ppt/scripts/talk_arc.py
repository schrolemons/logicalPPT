"""Read the preparatory background question without prescribing slide order or layout."""
from transition_screen import norm, present, string

BACKGROUNDS = ("大背景痛点", "领域内的背景痛点")


def answers(plan):
    if "background_question" in plan:
        return plan["background_question"]
    # Earlier drafts stored the same two answers beside additional speaking notes.
    legacy = plan.get("talk_arc")
    return {key:legacy[key] for key in BACKGROUNDS if isinstance(legacy,dict) and key in legacy}


def resolve(plan, display):
    spec = answers(plan)
    if not isinstance(spec,dict):
        return {}, ["BACKGROUND_FORMAT: background_question须分别回答大背景痛点和领域内的背景痛点。"]
    pages = {p["id"]:p for p in plan["pages"]}
    records, errors = {}, []
    for role in BACKGROUNDS:
        value = spec.get(role)
        if isinstance(value,list) and len(value)==2:
            pid,quote=value
            if string(pid) and pid in pages and string(quote) and present(display.get(pid,[]),quote):
                records[role] = (quote,pages[pid].get("source",""),pid)
                continue
            errors.append(f"BACKGROUND_ANCHOR: {role}引用的背景证据与实际投影不符。改用真实引文或备课回答和出处。")
        elif isinstance(value,dict) and string(value.get("回答")) and string(value.get("依据")):
            records[role]=(value["回答"],value["依据"],None)
        else:
            errors.append(f"BACKGROUND_ANSWER: 回答「{role}」并给出来源，或引用既有页的可见短句。参见references/research-sharing.md。")
    if len(records)==2 and len({norm(v[0]) for v in records.values()})==1:
        errors.append("BACKGROUND_LEVELS: 两层背景重复了同一判断。分别说明现实任务中的代价和最接近路线仍未解决的瓶颈。")
    return records, errors


def check(plan, display):
    if plan.get("content_graph",{}).get("mode") != "full":
        return []
    return resolve(plan,display)[1]
