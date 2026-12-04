"""Check audience-facing content against the spoken explanation of a slide."""
import argparse
from collections import Counter
from difflib import SequenceMatcher
import hashlib
import json
from pathlib import Path
import re
from zipfile import BadZipFile

from transition_screen import InputError, array, norm, obj, pptx_lines, read, save, string
from speech_logic import logic_errors, purpose_errors, sentences, visible_pairs

PAGE_TYPES = {"cover", "agenda", "background", "problem", "method-comparison",
              "method-overview", "process", "method-recap", "evaluation",
              "result", "conclusion", "other"}

DETACHED_QUALIFIER = re.compile(
    r"[^，、；：,;:\s]{1,18}(?:没有|不具备|不具有|不适用于|不能用于)"
    r"(?:这个|这种|这类|那个|上述|该)(?:用途|作用|功能|场景|情况|过程)"
    r"|(?:当然[，,]|需要说明的是[，,]?)?(?:这|这一点|这种情况)(?:并)?"
    r"(?:不意味着|不代表|不等于)[^，、；：,;:。！？]{2,24}"
)


def detached_qualifiers(script):
    """Return short stand-alone statements whose references warrant a reread."""
    sentences = re.findall(r"[^。！？!?\n]+[。！？!?]?", script)
    return [line.strip() for line in sentences
            if DETACHED_QUALIFIER.fullmatch(line.strip().rstrip("。！？!?"))]


def repeated_judgments(script):
    """Flag literal restatements with a new discourse marker for editorial review."""
    previous = ""
    for sentence in sentences(script):
        body = re.sub(r"^(?:因此|所以|可见|也就是说|换句话说|这意味着|这说明|总的来说)[，,:：]?", "", norm(sentence))
        key = "".join(c for c in body if c.isalnum())
        if len(key)>=6 and key==previous:
            yield sentence
        previous=key


def inventory(deck):
    return pptx_lines(deck, include_graphics=True)


def identity(lines):
    data = json.dumps(lines, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def compact(text):
    return "".join(c for c in norm(text) if c.isalnum())


def copy_fraction(lines, script):
    screen = list(dict.fromkeys(compact(line) for line in lines))
    long_lines = [line for line in screen if len(line) >= 12]
    short_lines = [line for line in screen if 4 <= len(line) < 12]
    spoken = compact(script)
    if not spoken:
        return 0.0
    # Short common labels, names and technical terms are legitimate speech anchors.
    chunks = []
    for line in long_lines:
        matcher = SequenceMatcher(None, line, spoken, autojunk=False)
        chunks.extend((match.b, match.b + match.size) for match in matcher.get_matching_blocks()
                      if match.size >= 12)
    short_hits = [(spoken.find(line),len(line)) for line in short_lines]
    if sum(start >= 0 for start,_ in short_hits) >= 3:
        chunks.extend((start,start+length) for start,length in short_hits if start >= 0)
    used = set(index for start, end in chunks for index in range(start, end))
    return round(len(used) / len(spoken), 3)


def check_page(page, lines, script, *, require_opening=False, strict=False):
    pid = page["id"]
    page_type = page.get("type")
    if not isinstance(page_type, str) or page_type not in PAGE_TYPES:
        raise InputError(f"{pid}.type: 选择一个主要页型，可用other。详见references/speech-coverage.md。")
    errors, review, topics, quotes = [], [], {}, {}
    covered = Counter()
    speech = norm(script)
    if require_opening:
        opening = page.get("opening")
        first = next(iter(sentences(script)), "")
        if not string(opening) or not compact(first) or norm(opening) != norm(first):
            errors.append(f"SPEECH_OPENING: {pid} opening须与讲稿第一句一致，请用一句具体的承接或总起开场。")
    if page.get("screen_sha256") != identity(lines):
        return {"id": pid, "score": 0, "errors": [
            f"SPEECH_SCREEN_CHANGED: {pid} 可见组件有变动，重新导出inventory并核对映射。"
        ], "review": []}
    for optional in array(page.get("optional", []), f"{pid}.optional"):
        optional = obj(optional, f"{pid}.optional")
        allowed = {"attachment", "chrome"}
        if strict:
            allowed.add("screen-context")
        if page_type == "agenda":
            allowed.add("agenda-preview")
        role = optional.get("role")
        if not isinstance(role, str) or role not in allowed or not string(optional.get("reason")):
            raise InputError(f"{pid}.optional: 指明可略讲的角色及理由。agenda-preview仅用于目录页。")
        if role=="screen-context" and optional.get("purpose") not in {"阶段提示","读图辅助","备查背景"}:
            raise InputError(f"{pid}.optional: screen-context须注明用途（阶段提示、读图辅助或备查背景）及本页略讲的具体理由。")
        covered.update(indices(optional, lines, pid))
    required_lines = []
    for unit in array(page.get("units"), f"{pid}.units"):
        unit = obj(unit, f"{pid}.unit")
        uid, label = unit.get("id"), unit.get("label")
        if not string(uid) or uid in topics or not string(label):
            raise InputError(f"{pid}.units: 每个单元需要唯一id及可读标签。")
        refs = indices(unit, lines, pid)
        covered.update(refs)
        required_lines.extend(lines[n-1] for n in refs)
        said = array(unit.get("say"), f"{pid}.{uid}.say")
        if not said or any(not string(v) or len(compact(v)) < 4 for v in said):
            raise InputError(f"{pid}.{uid}.say: 列出一处或多处包含实际解释的讲稿短引。")
        witnesses = [speech.find(norm(quote)) for quote in said]
        quotes[uid] = said
        topics[uid] = min((index for index in witnesses if index >= 0), default=-1)
        for quote, index in zip(said, witnesses):
            if index < 0:
                errors.append(f"SPEECH_OMISSION: {pid}.{uid}「{label}」缺少讲解「{quote}」。可改用有同等含义的短引并重新核对。")
    if not topics:
        errors.append(f"SPEECH_EMPTY: {pid} 没有登记必讲组件。")
    for n, line in enumerate(lines, 1):
        if covered[n] == 0:
            errors.append(f"SPEECH_UNMAPPED: {pid} 屏显组件#{n}「{line}」未登记。")
        if covered[n] > 1:
            errors.append(f"SPEECH_DUPLICATE: {pid} 屏显组件#{n}被重复登记。")
    complex_page, order = page.get("complex"), array(page.get("order", []), f"{pid}.order")
    if type(complex_page) is not bool:
        raise InputError(f"{pid}.complex: 标明是否需分步读图或对照多个组件。")
    if complex_page:
        if (any(not string(uid) or uid not in topics for uid in order)
                or len(order) < 2 or len(set(order)) != len(order)):
            errors.append(f"SPEECH_ROUTE: {pid} 复杂页需要至少两个不同且已登记的观看步骤。")
        else:
            positions = [topics[uid] for uid in order]
            if min(positions) >= 0 and any(a >= b for a,b in zip(positions, positions[1:])):
                errors.append(f"SPEECH_ORDER: {pid} 讲稿未按预定观看顺序说明「{' → '.join(order)}」。")
    elif order:
        raise InputError(f"{pid}.order: 仅复杂页登记专门观看顺序。")
    if page_type == "method-comparison":
        tradeoffs = array(page.get("tradeoffs"), f"{pid}.tradeoffs")
        if not tradeoffs:
            errors.append(f"SPEECH_IMPACT: {pid} 方法取舍页需登记做法和主要负面影响。")
        for item in tradeoffs:
            item = obj(item, f"{pid}.tradeoff")
            uid, fact, impact = item.get("unit"), item.get("fact"), item.get("impact")
            if not string(uid) or uid not in quotes or any(q not in quotes[uid] for q in (fact,impact)) or fact == impact:
                raise InputError(f"{pid}.tradeoffs: unit应指向已登记词条，fact和impact引用该词条的两处讲稿短引。")
            a,b = speech.find(norm(fact)), speech.find(norm(impact))
            if a >= 0 and b >= 0 and a + len(norm(fact)) > b:
                errors.append(f"SPEECH_IMPACT_ORDER: {pid}.{uid} 说明「{fact}」之后接具体影响「{impact}」。")
    literal = copy_fraction(required_lines, script)
    score = 100
    for line in detached_qualifiers(script):
        review.append(f"SPEECH_SIDENOTE: {pid}「{line}」复读上下句，确认是否需要这条限定，以及它限定哪项结论。")
    for line in repeated_judgments(script):
        review.append(f"SPEECH_RESTATE: {pid}「{line}」与前句同义词段逐字重复，合并或补出新的条件、理由或任务影响。")
    if literal >= 0.70:
        score -= 30
        review.append(f"SPEECH_RECITATION: {pid} 约{literal:.0%}的讲稿为长片段逐字重合，请改为讲清联系或补充解读。")
    if len(topics) >= 9:
        review.append(f"SPEECH_DENSE_PAGE: {pid} 共{len(topics)}项必讲内容，检查是否需要合并重复信息或拆页。")
    if not complex_page and sum(line.startswith(("[pic ", "[graphicFrame ", "[contentPart "))
                                for line in required_lines) >= 2:
        review.append(f"SPEECH_ROUTE_REVIEW: {pid} 有多个图形组件，核对是否需要引导观看顺序。")
    for line in required_lines:
        if not re.match(r"^\[(pic|graphicFrame|contentPart) ", line) and any(
                len(compact(clause)) > 65 for clause in re.split(r"[。！？；.!?;]", line)):
            score -= 5
            review.append(f"SPEECH_DENSE_TEXT: {pid} 屏显句较长「{line[:45]}…」，检查能否拆句或提炼。")
    return {"id":pid, "type":page_type, "score":0 if errors else max(0, score), "literal_fraction":literal,
            "required":len(topics), "errors":errors, "review":review}


def indices(row, lines, pid):
    values = array(row.get("screen"), f"{pid}.screen")
    if not values or any(type(n) is not int or not 1 <= n <= len(lines) for n in values):
        raise InputError(f"{pid}.screen: 使用inventory中从1开始的组件编号。")
    return values


def verify(contract, lines, scripts, *, require_logic=False, require_purposes=False, intent=None, require_intent=False):
    if not isinstance(contract, dict) or type(contract.get("version")) is not int or contract["version"] not in (1,2,3):
        raise InputError("SPEECH_VERSION: 新稿使用version 3的核对表。")
    strict = contract["version"] >= 2
    if (require_purposes or require_intent or intent is not None) and contract["version"] < 3:
        raise InputError("SPEECH_VERSION: 新稿验收需要version 3，按句补moves，方法比较页补axis。旧稿可用--legacy复核。")
    if require_logic and not strict:
        raise InputError("SPEECH_VERSION: 成品验收需要version 2。请补入逐句links与屏显原名points。")
    pages = array(contract.get("pages"), "speech-map.pages")
    if not pages or len(pages) != len(lines) or len(pages) != len(scripts):
        raise InputError("SPEECH_PAGES: 核对表、可见页和讲稿须等长，并按放映顺序排列。")
    ids = [obj(page, "speech-map.page").get("id") for page in pages]
    if any(not string(pid) for pid in ids) or len(set(ids)) != len(ids):
        raise InputError("SPEECH_PAGES: 页id须非空且唯一。")
    planned = None
    if require_intent or intent is not None:
        from speech_intent import inspect, unpack
        planned = unpack(intent)
        if [p["id"] for p in planned] != ids:
            raise InputError("SPEECH_INTENT_PAGES: 预写卡页号与成品核对表须逐页同序。")
    require_opening = strict or any("opening" in page for page in pages)
    rows = [check_page(page, screen, script, require_opening=require_opening, strict=strict)
            for page, screen, script in zip(pages, lines, scripts)]
    if strict:
        for i,(page,screen,script,row) in enumerate(zip(pages,lines,scripts,rows)):
            if page.get("screen_sha256") == identity(screen):
                following=next(iter(sentences(scripts[i+1])),"") if i+1<len(scripts) else ""
                row["errors"].extend(logic_errors(page,screen,script,next_opening=following))
                if contract["version"]==3:
                    row["errors"].extend(purpose_errors(page,sentences(script),following))
                if planned is not None:
                    previous = pages[i-1].get("moves") if i else None
                    row["errors"].extend(inspect(planned[i],script,following,page,previous))
            row["links"] = max(0,len(sentences(script))-1)
            row["named_points"] = len(page["points"]) if isinstance(page.get("points"),list) else 0
            if row["errors"]:
                row["score"] = 0
    errors = [error for row in rows for error in row["errors"]]
    notes = [note for row in rows for note in row["review"]]
    return {"passed":not errors, "status":"failed" if errors else "needs_review" if notes else "passed",
            "score":round(sum(row["score"] for row in rows)/len(rows),1),
            "intent_sha256":intent["sha256"] if planned is not None else None,
            "scope":"coverage-and-declared-relations" if planned is not None else "coverage-only",
            "pages":rows, "errors":errors, "review":notes}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="cmd", required=True)
    index = commands.add_parser("inventory", help="列出每页实际屏显要点和插图编号")
    index.add_argument("pptx", type=Path)
    index.add_argument("-o", type=Path, required=True)
    check = commands.add_parser("check", help="对照讲述映射检查PPTX备注")
    check.add_argument("pptx", type=Path)
    check.add_argument("--speech-map", type=Path, required=True)
    check.add_argument("--receipt", type=Path, required=True)
    check.add_argument("--intent",type=Path,help="起草前冻结的预写卡，默认与核对表同目录")
    check.add_argument("--legacy",action="store_true",help="仅复查旧版结构与引文")
    args = parser.parse_args(argv)
    output = args.o if args.cmd=="inventory" else args.receipt
    inputs = [args.pptx] if args.cmd=="inventory" else [args.pptx,args.speech_map]
    if args.cmd=="check":
        if args.legacy and args.intent:
            parser.error("--legacy与--intent不能同时使用。")
        intent_path = args.intent or args.speech_map.with_name("speech_intent.json")
        inputs.append(intent_path)
    if output.resolve() in {x.resolve() for x in inputs}:
        parser.error("输出不得覆盖输入。")
    try:
        lines = inventory(args.pptx)
        if args.cmd == "inventory":
            save(output, {"version":1, "pages":[
                {"id":f"p{i:02}", "screen_sha256":identity(screen), "screen":dict(enumerate(screen,1)),
                 "point_candidates":visible_pairs(screen)}
                for i,screen in enumerate(lines,1)]})
            return 0
        from verify_run import presentations_notes
        intent = read(intent_path) if not args.legacy and intent_path.is_file() else None
        result = verify(read(args.speech_map), lines, presentations_notes(args.pptx,raw=True),
                        intent=intent,require_intent=not args.legacy)
        save(output, result)
        print(f"口播结构 | {result['scope']} | {result['status']} | {result['score']}分")
        for message in (result["errors"] + result["review"])[:8]:
            print(message)
        return 0 if result["passed"] else 1
    except (InputError, OSError, KeyError, BadZipFile, ValueError) as exc:
        parser.exit(2, f"SPEECH_INPUT: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
