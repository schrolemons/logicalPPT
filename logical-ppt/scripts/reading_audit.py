"""Audit question coverage and produce line-addressed review tasks for a Markdown reading sheet."""
import re

from question_logic import answer_format_error, meaningful


HEADING = re.compile(r"^ {0,3}(#{1,3})\s+(.+?)\s*$")
FENCE = re.compile(r"^ {0,3}(?:\x60{3,}|~{3,})")
LABEL = re.compile(r"^(?:[-*+] |\d+[.)] )?\*\*(.+?)\*\*\s*(.*)$")


POINT = re.compile(r"(?:^(?:[-*+] |\d+[.)] |\|\s*)?|(?<=[。！？])\s*)\*\*([^*]+)\*\*")


def answer_points(units):
    return [
        {"line": unit["line"], "point": match[1].strip().rstrip("。．：:")}
        for unit in units
        for match in POINT.finditer(unit["text"])
    ]


def answer_units(body):
    heading_or_rule = re.compile(r"^#{1,6}\s|^\|\s*[-: ]+(?:\|[-: ]+)+\|$")
    return [
        {"line": line, "text": value}
        for line, value in body
        if meaningful(value)
        and not heading_or_rule.match(value)
        and value != "| 要点 | 回答 | 依据 |"
        and not value.startswith(("依据：", "<!--", "**依据。**"))
    ]


def named_answer(units, part):
    for unit in units:
        line = unit["text"]
        if line.startswith("|"):
            cells = line.strip("|").split("|", 2)
            if len(cells) == 3 and cells[0].strip().removeprefix("**").removesuffix("**") == part:
                return unit["line"], cells[1].strip()
        match = LABEL.match(line)
        if match and match[1].rstrip("。．：:") == part:
            return unit["line"], match[2]
    return None


def audit_markdown(text, questions):
    by_prompt = {q["question"]: q for q in questions}
    inventory = {}
    supplemental = 0
    tasks = []
    issues = []
    unverified_formats = []
    current = None
    fence = None

    def finish():
        if current is None:
            return
        task, body = current
        units = answer_units(body)
        task["answerUnits"] = units
        task["answerPoints"] = answer_points(units)
        if not units:
            issues.append({"line": task["line"], "message": "本题缺少实际回答。"})
        for part, form in task.pop("formats").items():
            located = named_answer(units, part)
            if located is None:
                unverified_formats.append({"line": task["line"], "part": part})
                continue
            line, value = located
            error = "本子问缺少实际回答。" if not meaningful(value) else answer_format_error(value, form)
            if error:
                issues.append({"line": line, "message": f"{part}：{error}"})
        tasks.append(task)

    for line, raw in enumerate(text.splitlines(), 1):
        delimiter = FENCE.match(raw)
        if delimiter:
            token = delimiter.group().lstrip()
            if fence is None:
                fence = token
            elif token.startswith(fence):
                fence = None
            continue
        heading = HEADING.match(raw) if fence is None else None
        if heading is None:
            if current is not None:
                current[1].append((line, raw.strip()))
            continue
        finish()
        current = None
        level, label = heading.groups()
        if level != "###":
            continue
        prompt = label.replace("**", "")
        spec = by_prompt.get(prompt)
        if spec is not None:
            if spec["id"] in inventory:
                issues.append({"line": line, "message": f"原题重复：{prompt}"})
                continue
            inventory[spec["id"]] = line
            current = ({
                "id": spec["id"], "kind": "解构表整题", "question": prompt, "line": line,
                "parts": spec["parts"], "criteria": spec.get("answerCriteria", {}),
                "formats": spec.get("answerFormats", {}),
            }, [])
        elif prompt.startswith("【"):
            issues.append({"line": line, "message": f"题干与当前问卷不一致：{prompt}"})
        elif "？" in prompt or "?" in prompt:
            supplemental += 1
            current = ({
                "id": f"extra{supplemental:02}", "kind": "解构表整题", "question": prompt,
                "line": line, "parts": [], "formats": {},
            }, [])
    finish()

    missing = [q["question"] for q in questions if q["id"] not in inventory]
    expected_order = [q["id"] for q in questions if q["id"] in inventory]
    if list(inventory) != expected_order:
        issues.append({"line": min(inventory.values()), "message": "原题顺序与当前问卷不一致。"})
    return {
        "ok": not missing and not issues,
        "canonical": len(inventory),
        "supplemental": supplemental,
        "missing": missing,
        "issues": issues,
        "unverifiedFormats": unverified_formats,
        "checks": tasks,
    }
