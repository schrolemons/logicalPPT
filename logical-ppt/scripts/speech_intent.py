"""Check a spoken argument against a source-based outline written before the prose."""
import argparse
import hashlib
import json
import re
from pathlib import Path

from speech_logic import sentences
from transition_screen import InputError, norm, read, save, string

# Slot values are literal, paper-specific phrases or a list of equivalent phrases.
# No subject-specific vocabulary is built into the interpreter.
ARITY = {"explain": 2, "difference": 3, "cost": 2, "use": 3}
CLAUSE = re.compile(r"[，,。！？!?；;：:\n]+")
ASIDE = re.compile(r"^(?:另(?:一方面|外)|此外|与此同时|顺便|题外|且不论|至于)")
NEGATED = re.compile(r"(?:并非|并不|不能|不会|无需|并未|没有|未能|不曾|不必|不是|不靠|不)$")
CAUSAL = re.compile(r"因为|原因在于|之所以|因而|这使得")
INTRODUCE = re.compile(r"(?:因此|为此|所以).{0,12}(?:改用|引入专门|改为采用|转而采用)")
RESOURCE = re.compile(r"(?:额外|更多地?|越)(?:占用|消耗)|(?:占用|耗尽)(?:上下文|内存|带宽|存储空间|预算)")
EVALUATION = re.compile(r"检验.{0,6}误差|验证集|测试误差|测试通过率|评测得分")
CONSUMER = re.compile(r"(?:供|据此|依此|利用|依据).{0,24}(?:排序|选择|调度|比较|分配)")
CAUSAL_CUE = re.compile(r"是因为|这是由于|原因在于|之所以|源于|因为|由于|从而|因此|因而|所以|以致|才会|使得")
REASON_CUES = {"是因为","这是由于","原因在于","源于","因为","由于"}


def asserted(pattern,text):
    return any(not NEGATED.search(text[:m.start()]) for m in pattern.finditer(text))


def forms(slot):
    values = [slot] if isinstance(slot,str) else slot
    if (not isinstance(values,list) or not values or
            any(not string(s) or sum(c.isalnum() for c in s)<2 for s in values)):
        raise InputError("每个证据槽用具体词段或非空同义词段数组。")
    return [norm(s) for s in values]


def validate(plan):
    if not isinstance(plan,dict) or type(plan.get("version")) is not int or plan["version"]!=1:
        raise InputError("SPEECH_INTENT_SCHEMA: 预写卡使用version 1。")
    pages=plan.get("pages")
    if not isinstance(pages,list) or not pages:
        raise InputError("SPEECH_INTENT_SCHEMA: pages应为非空数组。")
    ids=set()
    for page in pages:
        if not isinstance(page,dict) or not string(page.get("id")) or page["id"] in ids:
            raise InputError("SPEECH_INTENT_SCHEMA: 每页需要唯一id。")
        pid=page["id"]; ids.add(pid)
        if not string(page.get("source")) or not isinstance(page.get("steps"),list) or not page["steps"]:
            raise InputError(f"SPEECH_INTENT_SCHEMA: {pid} 填写论据出处和逐句steps。")
        for i,step in enumerate(page["steps"],1):
            try:
                if not isinstance(step,dict) or not string(step.get("aim")) or "next" not in step:
                    raise InputError("填写本句目的aim和留给后文的问题next。")
                if step["next"] is not None and not string(step["next"]):
                    raise InputError("next须为具体问题，全文末句用null。")
                entry=step.get("entry")
                if not isinstance(entry,list) or len(entry)!=2 or entry[0] not in ("总起","回应"):
                    raise InputError("entry填写[总起或回应,本句用来作答的实质词段]。")
                forms(entry[1])
                rules=step.get("rules")
                if not isinstance(rules,list):
                    raise InputError("rules须为数组。")
                for rule in rules:
                    if (not isinstance(rule,list) or not rule or not isinstance(rule[0],str)
                            or len(rule)-1!=ARITY.get(rule[0],-1)):
                        raise InputError("用[explain,事实或机制,任务后果]、[difference,共同条件,特有机制,任务影响]、[cost,代价,后果]或[use,实际产物,用途,另一阶段的量]。")
                    slots=[forms(x) for x in rule[1:]]
                    if any(set(a)&set(b) for j,a in enumerate(slots) for b in slots[j+1:]):
                        raise InputError("同一规则的不同角色不能使用相同词段。")
                anchors=set(forms(entry[1]))
                for rule in rules:
                    anchors.update(f for slot in rule[1:] for f in forms(slot))
                support=step.get("support",[])
                if not isinstance(support,list):
                    raise InputError("support须为数组。")
                for item in support:
                    if not isinstance(item,list) or len(item)!=3 or item[0] not in ("条件","依据","例证","范围","释义"):
                        raise InputError("附属分句填[条件/依据/例证/范围/释义,分句词段,它修饰的已有词段]。")
                    child,parent=map(forms,item[1:])
                    if not set(parent)<=anchors or set(child)&set(parent):
                        raise InputError("附属分句须指向本句已登记的另一条实质词段。")
            except InputError as exc:
                raise InputError(f"SPEECH_INTENT_SCHEMA: {pid} 第{i}句 {exc}") from exc
    return pages


def fingerprint(plan):
    data=json.dumps(plan,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)
    return hashlib.sha256(data.encode("utf8")).hexdigest()


def freeze(plan):
    validate(plan)
    return {"plan":plan,"sha256":fingerprint(plan)}


def unpack(record):
    if not isinstance(record,dict) or not isinstance(record.get("plan"),dict):
        raise InputError("SPEECH_INTENT_MISSING: 请在起草前用speech_intent.py freeze保存预写卡。")
    pages=validate(record["plan"])
    if record.get("sha256")!=fingerprint(record["plan"]):
        raise InputError("SPEECH_INTENT_CHANGED: 卡片内容与指纹不符，请核对变更原因后重新冻结。")
    return pages


def occurrences(clauses,slot):
    hits=[]
    for i,clause in enumerate(clauses):
        for phrase in forms(slot):
            for match in re.finditer(re.escape(phrase),clause):
                if not NEGATED.search(clause[:match.start()]):
                    hits.append((i,match.start(),match.end()))
    return hits


def distance(a,b,clauses):
    """Prefer explicit same-clause operands; a change of subject breaks a local link."""
    if abs(a[0]-b[0])>1: return None
    if a[0]==b[0]:
        if max(a[1],b[1])<min(a[2],b[2]): return None  # overlapping terms are not a relation
        return (0,max(0,b[1]-a[2],a[1]-b[2]))
    left,right=sorted([a,b])
    if ASIDE.match(clauses[right[0]]): return None
    return (1,len(clauses[left[0]])-left[2]+right[1])


def nearest(token,options,clauses):
    gaps=[gap for other in options if (gap:=distance(token,other,clauses)) is not None]
    return min(gaps) if gaps else None


def explains(cause,effects,clauses):
    """A stated cause may follow its effect. An explicit causal reversal may not."""
    for effect in effects:
        if distance(cause,effect,clauses) is None:
            continue
        left,right=sorted((cause,effect))
        between=(clauses[right[0]][:right[1]] if left[0]!=right[0]
                 else clauses[left[0]][left[2]:right[1]])
        cues=CAUSAL_CUE.findall(between)
        if cues:
            right_is_cause=cues[-1] in REASON_CUES
            if right_is_cause!=(right==cause):
                continue
        else:
            prefix=CAUSAL_CUE.findall(clauses[left[0]][:left[1]])
            if prefix and prefix[-1] in REASON_CUES and left!=cause:
                continue
        return True
    return False


def relation_errors(rule,clauses,local_count):
    op,*slots=rule
    hits=[occurrences(clauses,slot) for slot in slots]
    local=lambda group:[hit for hit in group if hit[0]<local_count]
    label=lambda s:"／".join(forms(s))
    if op=="explain":
        mechanism,effect=hits
        if not any(explains(h,effect,clauses) for h in local(mechanism)):
            return [f"SPEECH_EXPLANATION_LINK: 找到「{label(slots[0])}」并在相连分句说明它怎样影响「{label(slots[1])}」。"]
    elif op=="difference":
        shared,mechanism,effect=hits
        if not local(mechanism):
            note="只找到了同类方法也有的条件" if local(shared) else "没有找到能够区分这两种方法的机制"
            return [f"SPEECH_DISTINCTION: {note}。按出处说明「{label(slots[1])}」怎样改变「{label(slots[2])}」。"]
        if not any(explains(h,effect,clauses) for h in local(mechanism)):
            return [f"SPEECH_MECHANISM_EFFECT: 已有机制，未在相连分句解释它对「{label(slots[2])}」的作用。"]
    elif op=="cost":
        cost,effect=hits
        if any(not explains(h,effect,clauses) for h in local(cost)):
            return [f"SPEECH_COST_EFFECT: 提到「{label(slots[0])}」却没有就近说明「{label(slots[1])}」。写清谁的什么选择受限，或删去这项代价。"]
    else:
        product,consumer,other=hits
        # Require the product or its use in the sentence being audited; later text
        # may finish the link, but cannot supply an unrelated, complete new pipeline.
        uses=local(consumer) or [h for h in consumer if nearest(h,local(product),clauses) is not None]
        if not uses:
            return [f"SPEECH_DATAFLOW: 说明谁利用「{label(slots[0])}」来「{label(slots[1])}」。"]
        for use in uses:
            valid=nearest(use,product,clauses)
            wrong=nearest(use,other,clauses)
            if valid is None or (wrong is not None and wrong<=valid):
                return [f"SPEECH_DATAFLOW: 「{label(slots[1])}」的依据须能就近指回「{label(slots[0])}」。请区分它与「{label(slots[2])}」各自的使用阶段。"]
    return []


def ungrounded(step,clauses):
    if len(clauses)<2:
        return []
    entry=occurrences(clauses,step["entry"][1])
    # Repeating the same subject in an unrelated clause cannot ground it twice.
    bound={min(t[0] for t in entry)} if entry else set()
    for rule in step["rules"]:
        for slot in rule[1:]:
            bound.update(t[0] for t in occurrences(clauses,slot))
    for _,child,parent in step.get("support",[]):
        parents=occurrences(clauses,parent)
        for hit in occurrences(clauses,child):
            if nearest(hit,parents,clauses) is not None:
                bound.add(hit[0])
    return [c for i,c in enumerate(clauses) if i not in bound and len(c)>=4 and
            not re.fullmatch(r"(?:总体来说|总的来看|综合来看|换句话说|也就是说|在此基础上|更进一步地)",c)]


def inspect(page,script,following="",coverage=None,previous_moves=None):
    pid=page["id"]; parts=sentences(script); steps=page["steps"]
    if len(parts)!=len(steps):
        return [f"SPEECH_INTENT_COUNT: {pid} 预写卡{len(steps)}句，讲稿{len(parts)}句。核对合句或拆句的原因。"]
    issues=[]
    for i,(sentence,step) in enumerate(zip(parts,steps)):
        where=f"{pid} 第{i+1}句"
        own=[c for c in CLAUSE.split(norm(sentence)) if c]
        if not occurrences(own,step["entry"][1]):
            issues.append(f"SPEECH_ENTRY: {where} 未落实预先选定的{step['entry'][0]}方式「{'／'.join(forms(step['entry'][1]))}」。")
        next_sentence=parts[i+1] if i+1<len(parts) else following
        if bool(next_sentence)!=bool(step["next"]):
            issues.append(f"SPEECH_INTENT_HANDOFF: {where} 全文末句收束，其余句留下具体问题。")
        if coverage is not None:
            moves=coverage.get("moves")
            move=moves[i] if isinstance(moves,list) and i<len(moves) else None
            if not isinstance(move,list) or len(move)!=3 or move[:2]!=[step["aim"],step["next"]]:
                issues.append(f"SPEECH_INTENT_DRIFT: {where} 成稿核对表改写了预先登记的目的或承接问题。")
            prev = moves[i-1] if i and isinstance(moves,list) and len(moves)>=i else (
                previous_moves[-1] if not i and isinstance(previous_moves,list) and previous_moves else None)
            if step["entry"][0]=="回应" and isinstance(prev,list) and len(prev)==3 and isinstance(prev[2],str):
                if not occurrences([norm(prev[2])],step["entry"][1]):
                    issues.append(f"SPEECH_INTENT_ANSWER: {where} 前句登记的回答短引没有包含本句预定的实质回答。")
        # Only the first clause of the next sentence can complete the current relation.
        following_clauses=[c for c in CLAUSE.split(norm(next_sentence)) if c]
        clauses=own+following_clauses[:1]
        rules=step["rules"]
        kinds={r[0] for r in rules}
        if asserted(INTRODUCE,sentence) and "difference" not in kinds:
            issues.append(f"SPEECH_RULE_REQUIRED: {where} 句中用新方案解释方法选择，请登记difference。")
        for clause in own:
            if asserted(RESOURCE,clause) and not any(r[0]=="cost" and occurrences([clause],r[1]) for r in rules):
                issues.append(f"SPEECH_RULE_REQUIRED: {where} 「{clause}」提出资源代价，请用cost登记这一具体代价。")
        if CAUSAL.search(sentence) and not rules:
            issues.append(f"SPEECH_RULE_REQUIRED: {where} 句中给出了理由，请登记机制及其可检验的后果。")
        if EVALUATION.search(sentence) and CONSUMER.search(sentence) and "use" not in kinds:
            issues.append(f"SPEECH_RULE_REQUIRED: {where} 评测量和使用环节出现在同一句，登记use说明实际输入。")
        for rule in rules:
            for error in relation_errors(rule,clauses,len(own)):
                code,message=error.split(": ",1)
                issues.append(f"{code}: {where} {message}")
        for clause in ungrounded(step,own):
            issues.append(f"SPEECH_CLAUSE_PURPOSE: {where} 分句「{clause}」没有对应本句判断、理由或用途。删去旁枝；若确有必要，在预写卡注明它修饰的条件或依据。")
    return issues


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    make=sub.add_parser("freeze",help="在写讲稿前保存可追溯的语义预写卡")
    make.add_argument("outline",type=Path)
    make.add_argument("-o",type=Path,required=True)
    check=sub.add_parser("check",help="直接检查底稿，支持只复读一页")
    check.add_argument("intent",type=Path)
    check.add_argument("talk",type=Path,help="含pages及各页id、script的JSON")
    check.add_argument("--page",help="只查指定页；不代表全篇已验收")
    args=parser.parse_args()
    try:
        if args.action=="freeze":
            if args.o.resolve()==args.outline.resolve(): raise InputError("输出路径不能覆盖输入卡。")
            record=freeze(read(args.outline)); save(args.o,record); print(record["sha256"])
            return 0
        planned=unpack(read(args.intent)); draft=read(args.talk)
        raw=draft.get("pages") if isinstance(draft,dict) else None
        if (not isinstance(raw,list) or not raw or any(not isinstance(p,dict) or not string(p.get("id"))
                or not string(p.get("script")) for p in raw) or len({p["id"] for p in raw})!=len(raw)):
            raise InputError("SPEECH_INTENT_PAGES: 底稿需有唯一页id和非空script。")
        ids=[p["id"] for p in raw]
        if args.page:
            selected=[p for p in planned if p["id"]==args.page]
            if not selected or args.page not in ids:raise InputError("SPEECH_INTENT_PAGES: 指定页须同时在预写卡和底稿中。")
        else:
            selected=planned
            if [p["id"] for p in planned]!=ids:raise InputError("SPEECH_INTENT_PAGES: 预写页与讲稿须等长同序。")
        errors=[]
        for page in selected:
            i=ids.index(page["id"])
            following=sentences(raw[i+1]["script"]) if i+1<len(raw) else []
            errors.extend(inspect(page,raw[i]["script"],following[0] if following else ""))
        print(f"核对{len(selected)}页，{len(errors)}项问题。")
        for e in errors: print(e)
        return int(bool(errors))
    except (OSError,ValueError) as e:
        parser.exit(2,f"{e}\n")


if __name__=="__main__":
    raise SystemExit(main())
