"""Executable question vocabulary, typed dependencies and per-object answer tables."""
import json
import re
from pathlib import Path

SCHEMA = json.loads((Path(__file__).resolve().parents[1] / "references/question-schema.json").read_text("utf8"))
GROUPS = SCHEMA["groups"]
QUESTIONS = {q["key"]: q for q in SCHEMA["questions"]}
BY_PROMPT = {q["prompt"]: q for q in QUESTIONS.values()}
ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")


def validate_schema(schema):
    questions = schema["questions"]
    groups = schema["groups"]
    by_key = {q["key"]:q for q in questions}
    if len(by_key) != len(questions) or len({q["prompt"] for q in questions}) != len(questions):
        raise ValueError("问卷题目编号或题干重复。")
    for group in groups.values():
        cap = group.get("maxItems")
        if cap is not None and (type(cap) is not int or cap < 1):
            raise ValueError("对象清单的数量上限须为正整数。")
        if any(g not in groups or rule not in ("required","optional") for g,rule in group["links"].items()):
            raise ValueError("对象清单的关联规则无效。")
    fields = set()
    visited, active = set(), set()
    def visit(key):
        if key in active:
            raise ValueError("问卷依赖包含回路："+key)
        if key in visited:
            return
        active.add(key)
        q = by_key[key]
        if not q["terms"] or not q["actions"] or not q["fields"]:
            raise ValueError("每题需登记词元、动作、必答项："+key)
        for field,group in q["fields"].items():
            if field in fields or (group is not None and group not in groups):
                raise ValueError("必答项名称重复或引用未知对象："+field)
            fields.add(field)
        if any(field not in q["fields"] or kind not in ("keywords", "single_sentence")
               for field, kind in q.get("answerFormats", {}).items()):
            raise ValueError("答案格式引用未知必答项或格式："+key)
        if any(field not in q["fields"] or not meaningful(criterion)
               for field, criterion in q.get("answerCriteria", {}).items()):
            raise ValueError("作答要求须指向具体必答项："+key)
        predecessors = {f:[] for f in q["fields"]}
        for edge in q.get("within",[]):
            up,down = edge["upstream"],edge["downstream"]
            if up not in predecessors or down not in predecessors or not edge["relation"]:
                raise ValueError("题内依赖引用未知必答项："+key)
            predecessors[down].append(up)
        done = set()
        while len(done) < len(predecessors):
            ready = {f for f,p in predecessors.items() if f not in done and set(p)<=done}
            if not ready:
                raise ValueError("题内必答项依赖包含回路："+key)
            done.update(ready)
        for edge in q["parents"]:
            source = by_key.get(edge["source"])
            if not source or edge["upstream"] not in source["fields"] or edge["downstream"] not in q["fields"] or not edge["relation"]:
                raise ValueError("题间依赖没有指向正确的必答项："+key)
            visit(edge["source"])
        active.remove(key)
        visited.add(key)
    for key in by_key:
        visit(key)


def blank():
    return {"clauses": [], "evidence": []}


def slots(questions):
    return {q["id"]: {part: {"rows": {}} if group else blank()
                      for part, group in q["fields"].items()} for q in questions}


def objects():
    return {key: {"coverageEvidence": [], "items": {}} for key in GROUPS}


def expand(plan, questions):
    """Populate missing cells only. Unknown or obsolete rows survive for the validator."""
    if not isinstance(plan.get("answers"),dict) or not isinstance(plan.get("answerObjects"),dict):
        raise ValueError("先用init生成答题表与对象清单。")
    for group in GROUPS:
        if not isinstance(mapping(plan["answerObjects"].get(group)).get("items"),dict):
            raise ValueError("对象清单缺少有效items："+group)
    for q in questions:
        table = plan["answers"][q["id"]]
        for part, group in q["fields"].items():
            if group:
                rows = table.setdefault(part, {"rows": {}})["rows"]
                if not isinstance(rows,dict):
                    raise ValueError(f"{q['id']}.{part}的rows须为对象表。")
                for member in plan["answerObjects"][group]["items"]:
                    rows.setdefault(member, blank())
            else:
                table.setdefault(part, blank())


def mapping(value):
    return value if isinstance(value, dict) else {}


def meaningful(value):
    if not isinstance(value, str):
        return False
    value = value.strip().rstrip("。；;！？!? .").strip()
    return value.lower() not in {"", "待填", "待定", "待补", "todo", "tbd", "待填写", "…", "...", "xxx"} and not re.fullmatch(r"[_＿\s]+", value)


def answer_format_error(value, answer_format):
    if answer_format == "keywords" and ("\n" in value or re.search(r"[。！？!?；;：:]", value)):
        return "只列关键词或名词短语，用顿号分隔。"
    if answer_format == "single_sentence":
        from discourse_units import source_units
        sentences = re.split(r"[！？!?]", value.rstrip().rstrip("！？!?"))
        if len(sentences) > 1 or len(source_units(value)) > 1:
            return "本项只用一句话。例子放在对应子问。"
    return ""


def check_objects(check):
    registry = mapping(check.plan.get("answerObjects"))
    check.require(set(registry) == set(GROUPS), "answerObjects", "按问卷登记对象清单。")
    members = {g: mapping(mapping(registry.get(g)).get("items")) for g in GROUPS}
    targeted, covered = set(), set()
    for group, spec in GROUPS.items():
        entry = mapping(registry.get(group))
        loc = "answerObjects." + group
        check.require(isinstance(entry.get("items"), dict), loc, "items须按对象编号登记。")
        manifest, names = [], set()
        cap = spec.get("maxItems")
        if cap is not None:
            check.require(len(members[group]) <= cap, loc, f"{spec['label']}最多展开{cap}项。")
        evidence = check.refs(entry.get("coverageEvidence"),loc+".coverageEvidence")
        scope_refs = list(evidence)
        if not members[group]:
            if group == "goals":
                check.require(False, loc, "至少登记本文尝试回答的一个研究问题。")
            absence = mapping(entry.get("absence"))
            check.require(meaningful(absence.get("reason")), loc, "清单为空，请列出对象或说明原文不适用的依据。")
            evidence.extend(check.refs(absence.get("evidence"), loc + ".absence.evidence"))
        else:
            check.require(not entry.get("absence"), loc, "有成员时不能同时声明整类缺失。")
        for ident, raw in members[group].items():
            row = mapping(raw)
            at = f"{loc}.{ident}"
            title = row.get("name")
            check.require(bool(ID.fullmatch(ident)) and meaningful(title), at, "填入对象编号和具体名称。")
            if isinstance(title, str):
                check.require(title.strip() not in names, at, "同类下的对象名称重复。")
                names.add(title.strip())
            refs = check.refs(row.get("evidence"), at + ".evidence")
            evidence.extend(refs)
            links = mapping(row.get("links", {}))
            check.require(isinstance(row.get("links", {}), dict) and not (links.keys()-spec["links"].keys()), at, "对象关系类型未登记。")
            for upstream, rule in spec["links"].items():
                ids = links.get(upstream, [])
                valid = isinstance(ids, list) and all(isinstance(i,str) and i in members[upstream] for i in ids)
                check.require(valid and len(ids)==len(set(ids)), at+"."+upstream, "引用了未知或重复的对象编号。")
                if rule == "required":
                    check.require(bool(ids), at+"."+upstream, "请指出具体对应的上游对象。")
                if group == "changes" and upstream == "limits" and valid:
                    covered.update(ids)
            if group == "limits":
                check.require(type(row.get("selected")) is bool, at, "明确本文是否选取该限制作为改进目标。")
                if row.get("selected") is True:
                    targeted.add(ident)
            manifest.append({"id": ident, "name": title, "links":links, "evidence":refs})
            if group == "limits":
                manifest[-1]["selected"] = row.get("selected")
        task = {"id":loc, "kind":"问答", "part":spec["label"]+"清单",
                "question":"对照引文清点应有的对象，核对遗漏、归属和连向的上游对象。", "members":manifest,"coverageEvidence":scope_refs,
                "evidence":list(dict.fromkeys(evidence))}
        if not manifest:
            task["absence"] = mapping(entry.get("absence")).get("reason")
        # Include the names behind referenced IDs so review can verify their meaning.
        task["context"] = []
        for upstream in spec["links"]:
            for ident, raw in members[upstream].items():
                row = mapping(raw)
                task["context"].append({"part":GROUPS[upstream]["label"], "member":ident,
                                        "answer":row.get("name"), "evidence":row.get("evidence",[]) if isinstance(row.get("evidence"),list) else []})
        check.tasks.append(task)
    for ident in sorted(targeted-covered):
        check.require(False, "answerObjects.limits."+ident, "已选限制没有任何改动对应。")
    for ident in sorted(covered-targeted):
        check.require(False, "answerObjects.changes", "改动指向了未选取的限制："+ident)
    return members


def related(members, group, member, other, candidate):
    if not group or not other:
        return True
    if group == other:
        return member == candidate
    if other in GROUPS[group]["links"]:
        links = mapping(mapping(members[group][member]).get("links")).get(other)
        return isinstance(links,list) and candidate in links
    if group in GROUPS[other]["links"]:
        links = mapping(mapping(members[other][candidate]).get("links")).get(group)
        return isinstance(links,list) and member in links
    return True


def check_answers(check, questions):
    members = check_objects(check)
    answers = mapping(check.plan.get("answers"))
    check.require(set(answers)=={q["id"] for q in questions},"answers","题目编号须与本版问卷一致。")
    tasks = {}
    for q in questions:
        provided = mapping(answers.get(q["id"]))
        check.require(set(provided)==set(q["parts"]), q["id"], "逐一回答本题的必填项。")
        for part, group in q["fields"].items():
            where = f"{q['id']}.{part}"
            cell = mapping(provided.get(part))
            expected = members[group] if group else {None:None}
            rows = mapping(cell.get("rows")) if group else {None:cell}
            if group:
                check.require(set(cell)=={"rows"} and isinstance(cell.get("rows"),dict), where, "列举题须按对象编号逐项填写。")
                for ident in sorted(rows.keys()-expected.keys()):
                    check.require(False, where+"."+ident, "多出未登记的对象行。")
            tasks[part] = []
            for ident in expected:
                at = where if ident is None else where+"."+ident
                row = mapping(rows.get(ident))
                clauses = row.get("clauses")
                if not isinstance(clauses,list) or not clauses:
                    check.require(False, at, "本子问缺少回答。")
                    continue
                words = [check.clause(c, f"{at}.clauses[{i}]") for i,c in enumerate(clauses,1)]
                check.require(all(meaningful(w) for w in words),at,"填写实际内容，不能保留占位符。")
                refs = check.refs(row.get("evidence"),at+".evidence")
                answer = "".join(words)
                error = answer_format_error(answer, q.get("answerFormats", {}).get(part))
                check.require(not error, at, error)
                task = {"id":at,"kind":"问答","question":q["question"],"part":part,
                        "otherParts":[field for field in q["parts"] if field != part],
                        "actions":q["actions"],"answer":answer,
                        "answerUnits":[{"id": f"{at}.clauses[{i}]", "text": word}
                                       for i, word in enumerate(words, 1)],
                        "evidence":refs}
                criterion = q.get("answerCriteria", {}).get(part)
                if criterion:
                    task["criterion"] = criterion
                if group:
                    obj = mapping(expected[ident])
                    objrefs = obj.get("evidence",[])
                    task.update(member=ident,subject=obj.get("name"),group=group)
                    if isinstance(objrefs,list):
                        task["evidence"] = list(dict.fromkeys(refs+[i for i in objrefs if isinstance(i,str) and i in check.sources]))
                tasks[part].append(task)
                check.tasks.append(task)
    for q in questions:
        for edge in [*q["parents"],*q.get("within",[])]:
            for target in tasks[edge["downstream"]]:
                for source in tasks[edge["upstream"]]:
                    if related(members,target.get("group"),target.get("member"),source.get("group"),source.get("member")):
                        ctx = {k:source[k] for k in ("id","part","member","subject","answer","evidence") if k in source}
                        ctx["relation"] = edge["relation"]
                        target.setdefault("context",[]).append(ctx)
