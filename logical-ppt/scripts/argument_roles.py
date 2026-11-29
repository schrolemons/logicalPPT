"""Verify where the four paper-reading questions are answered on a projection."""
from transition_screen import InputError, norm, string

ROLES = {
    "Q1": ("领域问题", "本文问题", "重要性"),
    "Q2": ("做法", "成效", "局限成因", "本文改进"),
    "Q3": ("一般思路", "技术挑战", "解决方法", "过程总览", "关键模块"),
    "Q4": ("判据及理由", "条件", "基线做法", "结果", "结论边界"),
}

CUES = {
    "领域问题": ("领域问题", "领域任务", "大问题", "领域难题", "共同问题"),
    "本文问题": ("本文问题", "本文要解", "论文问题", "具体问题", "本文目标", "小问题"),
    "重要性": ("重要性", "为什么重要", "为何重要", "研究价值", "为何值得", "实际代价", "为什么值得", "为什么值得做"),
    "一般思路": ("一般思路", "广泛思路", "总体思路", "设计思路", "总体方向", "基本思路"),
    "技术挑战": ("技术挑战", "技术难点", "关键难点", "难点", "挑战"),
    "解决方法": ("解决方法", "具体解法", "解法", "解决方案", "应对方法", "解决办法"),
}
SECTIONS = ("问题及其重要性", "思路与技术挑战")
PUNCTUATION = "｜|:：· /—，。？?、"
HEADINGS = {norm(heading) for heading in (*SECTIONS, *[r for roles in ROLES.values() for r in roles],
                                          *[cue for choices in CUES.values() for cue in choices])}


def entries(mapping):
    """Yield the question, role, page, quoted passage, and optional branch name."""
    if not isinstance(mapping, dict) or set(mapping) != set(ROLES):
        raise InputError("ARG_MAP: argument_map须登记Q1、Q2、Q3、Q4正文依据。见references/visible-arguments.md")
    for question, roles in ROLES.items():
        section = mapping[question]
        if not isinstance(section, dict):
            raise InputError(f"ARG_ROLE: {question}的角色应组成一个对象。")
        if set(section) != set(roles):
            missing = "、".join(sorted(set(roles) - set(section))) or "无"
            extra = "、".join(sorted(set(section) - set(roles))) or "无"
            raise InputError(f"ARG_ROLE: {question}缺少「{missing}」，无法识别「{extra}」。")
        for role in roles:
            name = f"{question}.{role}"
            rows = section[role]
            if not isinstance(rows, list) or not rows:
                raise InputError(f"ARG_ROLE: {name}缺少屏显依据。")
            grouped = question == "Q2" or role in ("技术挑战", "解决方法")
            for index, row in enumerate(rows):
                length = 3 if grouped else 2
                if not isinstance(row, list) or len(row) != length or not all(string(item) for item in row):
                    syntax = "[页ID,原句,路线或困难名]" if grouped else "[页ID,原句]"
                    raise InputError(f"ARG_REF: {name}[{index}]须写成{syntax}。")
                page, quote = row[:2]
                excerpt = norm(quote).strip(PUNCTUATION)
                if len(excerpt) < 5 or excerpt in HEADINGS:
                    raise InputError(f"ARG_EMPTY: {name}须引用实质表述。请摘录「{quote}」所指的具体内容。")
                yield question, role, page, quote, row[2] if grouped else None


def has_cue(lines, index, choices):
    line = lines[index]
    for section in SECTIONS:
        prefix = norm(section)
        if line.startswith(prefix) and line[len(prefix):len(prefix)+1] in ("|", ":", "·"):
            line = line[len(prefix)+1:]
    for cue in choices:
        label = norm(cue)
        if line.startswith(label):
            return True
        if index and lines[index-1].strip(PUNCTUATION) == label:
            return True
    return False


def check(mapping, graph, display):
    page_order = {page: i for i, page in enumerate(display)}
    problems = []
    used = {}
    locations = {}
    branches = {}
    for question, role, page, quote, group in entries(mapping):
        name = f"{question}.{role}" + (f"[{group}]" if group else "")
        meta = graph["pages"].get(page, {})
        if meta.get("role") != "content" or question not in meta.get("frames", []) or page not in display:
            problems.append(f"ARG_BODY: {name} {page}需绑定到本小节正文。目录、封面及备注不能充当依据。")
            continue
        lines = [norm(line) for line in display[page]]
        excerpt = norm(quote)
        hits = [i for i, line in enumerate(lines) if excerpt in line]
        if not hits:
            problems.append(f"ARG_VISIBLE: {name} {page}投影缺少「{quote}」。")
            continue
        cues = CUES.get(role)
        if cues:
            # A substantive sentence or a diagram caption may carry its role naturally.
            # An explicit section-heading prefix alone still cannot attest a body role.
            hits = [i for i in hits if has_cue(lines,i,cues) or not any(
                lines[i].startswith(norm(s)+sep) for s in SECTIONS for sep in ("|",":","·"))]
            if not hits:
                problems.append(f"ARG_CUE: {name} {page}「{quote}」需要相邻小标题或句首角色提示，可用「{cues[0]}」。")
                continue
        if len(hits) != 1:
            problems.append(f"ARG_AMBIGUOUS: {name} {page}「{quote}」出现多处，请选更长引文。")
            continue
        loc = (page_order[page], hits[0], lines[hits[0]].index(excerpt))
        binding = (page, excerpt)
        previous = used.get(binding)
        if previous and previous != (question, role):
            problems.append(f"ARG_DISTINCT: {name}与{previous[0]}.{previous[1]}重复引用同一句。")
        used[binding] = (question, role)
        locations.setdefault((question, role), []).append(loc)
        if group:
            branch = branches.setdefault((question, group), {})
            branch.setdefault(role, []).append((loc, page, quote))

    for question, sequence in (("Q1", ("领域问题", "本文问题", "重要性")),
                               ("Q3", ("一般思路", "技术挑战", "解决方法")),
                               ("Q3", ("技术挑战", "过程总览", "关键模块")),
                               *(("Q4", (role, "结果")) for role in ("判据及理由", "条件", "基线做法"))):
        for first, second in zip(sequence, sequence[1:]):
            a, b = locations.get((question, first)), locations.get((question, second))
            if a and b and min(b) < min(a):
                problems.append(f"ARG_ORDER: {question}首次「{first}」应先于「{second}」。")
    for (question, group), branch in branches.items():
        required = ROLES["Q2"] if question == "Q2" else ("技术挑战", "解决方法")
        missing = [role for role in required if role not in branch]
        if missing:
            problems.append(f"ARG_PAIR: {question}「{group}」缺少{'、'.join(missing)}。")
            continue
        if question == "Q3":
            for loc, page, quote in branch["解决方法"]:
                earlier = [old for start, _, old in branch["技术挑战"] if start <= loc]
                if not earlier:
                    problems.append(f"ARG_ORDER: {page}「{group}」的解法出现在对应挑战之前。")
                # The route ID pairs these quotes. The method-branch checks additionally
                # verify the concrete factor and outcome on the subsequent detail page.
    return list(dict.fromkeys(problems))


def screen_mapping(talk, graph):
    from design_rules import load_design
    mapping = talk.get("argument_map")
    if mapping is None:
        if graph["mode"] != "full" or not load_design(talk.get("design", {}))["argument.visible_roles"]["value"]:
            return None
        raise InputError("ARG_MAP: 完整报告需要argument_map。请将四问各子项绑定到实际正文。见references/visible-arguments.md")
    display = {p["id"]: [p["title"], *[b["anchor"] for b in p["blocks"]]] for p in talk["pages"]}
    problems = check(mapping, graph, display)
    if problems:
        raise InputError("\n".join(problems))
    return mapping
