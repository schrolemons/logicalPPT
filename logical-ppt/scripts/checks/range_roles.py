"""Audit explicit claims about the relationship between two displayed numeric intervals."""
import argparse
from decimal import Decimal, InvalidOperation
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import sys
import unicodedata


def clean(s):
    return unicodedata.normalize("NFKC", s).replace("−","-").replace("﹣","-")


def key(s):
    return "".join(clean(s).split()).casefold()


def text(x):
    return isinstance(x,str) and bool(x.strip())


def has(s, q):
    return text(s) and text(q) and key(q) in key(s)


NUM = r"[+\-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+\-]?\d+)?"
# Physical units are case-sensitive. Unknown/ad-hoc symbols can be declared on a range_link.
UNITS = (
    "%","‰","°","°C","°F","K","s","ms","μs","ns","min","h","d","m","mm","cm","km",
    "μm","nm","kg","g","mg","μg","L","mL","Hz","kHz","MHz","Pa","kPa","MPa","V","mV",
    "A","mA","J","W","kW","N","m/s","km/h","m/s²","m/s2","g/L","mg/L","mmol/L","rad","deg",
    "无量纲","摄氏度","华氏度","百分比","百分点","分钟","小时","毫秒","微秒","纳秒","秒","天",
    "小时","日","周","星期","个月","月","年","years","year","weeks","week","months","month",
    "千米","公里","厘米","毫米","微米","纳米","米","千克","公斤","毫克","克","毫升","升",
    "帕斯卡","千帕","赫兹","瓦特","安培","伏特","牛顿","焦耳","度","块","件","次","个")
ROLE = {
    "estimate":r"估计|估算|置信|可信|统计|概率区间|预测区间|测定|测得|实测|estimate|confidence|credible|observed",
    "scan":r"候选|搜索|扫描|遍历|试探|探查|试验范围|实验范围|候補|candidate|search|scan|sweep|tested",
}
REFERENCE = r"(?:上述|上(?:一)?页|前(?:一)?页|前述|先前|已知|原先|原有|原来|先前给出|该|这个|这一)"
REGION = r"(?:取值范围|估计范围|估计区间|范围|区间|边界|上下限)"
WITHIN = re.compile(r"(?:(?:仍|均|都|限定)?在|位于|落在|处于|保持在|限制在|属于)?"
                    +REFERENCE+r"(?P<object>[^，,。；;！？!?\[\]()]{0,28}?)"+REGION+r"(?:之?内|以内|中)"
                    +r"|(?:within|inside)\s+(?:the\s+)?(?:previous(?:ly\s+estimated)?|above|known|original|estimated|that|this)\b"
                     r"(?P<english>[^,.;!?\n]{0,50}?)\b(?:range|interval|bounds|limits|window)\b",re.I)
NARROW = re.compile(r"收窄|缩窄|缩小|收缩|\bnarrow(?:ed)?\b",re.I)
PURPOSE = re.compile(r"(?:为了?|旨在|意在|希望|目标是|计划|尝试|拟|要)(?:进一步|尽可能|显著|逐步|把|将|对|其|该|这一|[\u3400-\u9fff]{0,12})?$"
                     r"|\b(?:aim(?:s|ed)?|hopes?|plan(?:s|ned)?|seeks?|in order)\s+to\s*$",re.I)
TARGET = re.compile(r"\s*(?:(?:该|这个|原|的|the\s+)?(?:搜索|候选|扫描|测量)?(?:范围|区间|range|interval)\s*)?"
                    r"(?:到|至|为|成|从|to\b|from\b)\s*(?:约|大约)?\s*[\[(+\-\d.]",re.I)
RANGE_NOUN = re.compile(REGION+r"|窗口|端点|搜索域|取值域|\b(?:ranges?|intervals?|bounds?|windows?|limits?)\b",re.I)
EXPAND = re.compile(r"(?:(?:扩展|扩大|拓宽|加宽|拓展|放宽)(?:了|到|至|为|搜索|扫描|区间|范围|上下限|候选)|"
                    r"\b(?:widen(?:ed)?|expand(?:ed)?)\b)",re.I)
BEYOND = re.compile(r"(?:超出|越过|超越|跨出)(?:了)?(?:上述|该|原|前|上|已知)|"
                    r"\b(?:beyond|outside)\s+(?:the\s+)?(?:previous|original|estimated|known)\b",re.I)
NEGATED = re.compile(r"(?:不再|并非|并不|不是|并未|未曾|没有|不应|不必|不得|不能|尚待|能否|是否|若|如果|假如|例如|假设|"
                     r"\b(?:not|unless|whether|if|suppose)\b)",re.I)
ROLE_PATTERNS = {k:re.compile(v,re.I) for k,v in ROLE.items()}
LABEL = re.compile(r"([\w\u3400-\u9fff°μ/· -]{1,48}?)\s*(?:的)?\s*"
                   r"(?:统计估计|估计|置信|可信|测量|实测|读取|扫描|搜索|候选|测试|定标|取值|测得|估算|估计值|"
                   r"estimated?|confidence|credible|measured?|candidate|search|scan|sweep)\s*"
                   r"(?:的|取值|值|所在|扫描|搜索|范围|区间|上下限|interval|range|window|limits|bounds|is|was|from|为|是|约|设为|定为|在|为|[:=])"
                   r"[\w\u3400-\u9fff :是为=]{0,16}?\s*$",re.I)
LEVEL_LABEL = re.compile(r"([\w\u3400-\u9fff°μ/· -]{1,48}?)的?\s*\d+(?:\.\d+)?\s*%\s*(?:的)?"
                         r"(?:概率|置信|可信|覆盖)(?:区间|范围)[^。；;，,]{0,16}$")
GENERIC = {"","值","该","上述","上页","前页","结果","数值","已知","估计","原","的","统计","在","原有","其","参数","量","范围","实验","试验","样本","扫描","搜索","候选","the","this"}
SIGNS = {"within":WITHIN, "narrow":NARROW, "expand":EXPAND, "beyond":BEYOND}


@lru_cache(maxsize=48)
def interval_pattern(extra):
    units = {clean(x) for x in UNITS}
    if extra:
        units.add(clean(extra))
    unit = "(?:"+"|".join(re.escape(u) for u in sorted(units,key=len,reverse=True))+")"
    # The final negative lookahead guards against truncating an unsupported ASCII unit.
    unit += r"(?![A-Za-zμ°/])"
    return re.compile(r"(?<![\d.])(?P<open>\[|\()?\s*(?P<lo>"+NUM+r")\s*(?P<u1>"+unit+r")?\s*"
                      r"(?P<sep>至|到|[~–—-]|\bto\b|,)\s*(?P<hi>"+NUM+r")\s*"
                      r"(?P<u2>"+unit+r")?\s*(?P<close>\]|\))?\s*(?P<u3>"+unit+r")?")


def specific(raw):
    if not text(raw):
        return ""
    value=re.sub(r"^(?:(?:计划|希望|拟|要)?(?:把|将)|the\s+|a\s+|an\s+)","",raw.strip("的 \t:：()（）[]"),flags=re.I)
    value=re.sub(r"第[一二三四五六七八九十\d]+步","",value).strip("的 ")
    return value if key(value) not in GENERIC else ""


def same_quantity(first,second):
    """A distributive owner may qualify the same named measure; mere suffix overlap cannot."""
    if not text(first) or not text(second):
        return False
    a,b=key(first),key(second)
    if a==b:
        return True
    heads=[re.fullmatch(r"(.+?)(?:各自的|各自所用的|分别对应的)(.+)",v) for v in (a,b)]
    if all(heads):
        return False  # two explicitly different sets of owners
    return bool((heads[0] and heads[0][2]==b) or (heads[1] and heads[1][2]==a))


def stable_scope(plan,a,b):
    contexts=plan.get("transition_contract",{}).get("contexts",{})
    left,right=contexts.get(a,{}),contexts.get(b,{})
    return all(not (text(left.get(k)) and text(right.get(k))) or key(left[k])==key(right[k])
               for k in ("object","denominator"))


EARLIER = re.compile(r"(?:上一(?:页|步)|上页|前一步|前述|第一步|先前|上步)(?:给出|估计|得到|所示)?的?"
                     r"(?P<name>[^，,。；;！？!?\[\]()]{1,28}?)(?:的)?(?:估计区间|估计范围|概率区间|范围|区间)")


def named_repeat(old,receiver,plan,a,b):
    if not stable_scope(plan,a,b):
        return "",None
    names={}
    for line in receiver:
        for m in EARLIER.finditer(clean(line)):
            name=specific(m["name"])
            if name and ((old["quantity"] and same_quantity(old["quantity"],name)) or
                         (not old["quantity"] and has(old["quote"],name))):
                names.setdefault(name,line)
    return next(iter(names.items())) if len(names)==1 else ("",None)


def intervals(line, extra=""):
    clean_line=clean(line)
    result=[]
    for m in interval_pattern(extra).finditer(clean_line):
        if (m["sep"]=="-" and not any(m[k] for k in ("u1","u2","u3","open")) and m.start()>0
                and re.match(r"[A-Za-z_]",clean_line[m.start()-1])):
            continue  # Version, part and sample IDs such as D4-12 are not measurements.
        if m["sep"]=="," and not (m["open"] and m["close"]):
            continue  # ordinary enumerations are not intervals
        try:
            lo,hi=Decimal(m["lo"]),Decimal(m["hi"])
        except InvalidOperation:
            continue
        units={u for u in (m["u1"],m["u2"],m["u3"]) if u}
        prefix=re.split(r"[。；;，,！？!?]",clean_line[:m.start()])[-1].strip(" :")
        label_match=LEVEL_LABEL.search(prefix) or LABEL.search(prefix)
        label=specific(label_match[1]) if label_match else ""
        roles=[k for k,rx in ROLE_PATTERNS.items() if rx.search(prefix)]
        if not roles:
            suffix=re.split(r"[。；;，,！？!?]",clean_line[m.end():])[0]
            roles=[k for k,rx in ROLE_PATTERNS.items() if rx.search(prefix+suffix)]
        result.append({"lo":str(lo),"hi":str(hi),"unit":next(iter(units)) if len(units)==1 else None,
                       "quantity":label,"role":roles[0] if len(roles)==1 else None,"quote":line,
                       "literal":m[0].strip(),"span":[m.start(),m.end()],"mixed_units":len(units)>1,
                       "endpoint_sensitive":bool(m["open"]=="(" or m["close"]==")") and m["sep"]==","})
    return result


def signals(line):
    found = []
    for part in re.finditer(r"[^。；;！!]+",clean(line)):
        clause=part.group()
        if NEGATED.search(clause) or any(q in clause for q in ("?","？")):
            continue
        for relation, rx in SIGNS.items():
            for match in rx.finditer(clause):
                if relation in ("narrow","expand"):
                    prefix=re.split(r"[,，|｜]",clause[:match.start()])[-1]
                    # EXPAND also consumes words like “至”; inspect the suffix starting at the verb.
                    verb_end=re.match(r"\w+?(?:ed)?\b" if match[0].isascii() else r"..",match[0]).end()
                    suffix=clause[match.start()+verb_end:]
                    if PURPOSE.search(prefix) and not TARGET.match(suffix):
                        continue
                    local_tail=re.split(r"[,，|｜]",suffix,maxsplit=1)[0]
                    if not RANGE_NOUN.search(prefix+local_tail) and not TARGET.match(suffix):
                        continue
                obj=specific(match.groupdict().get("object") or match.groupdict().get("english"))
                found.append({"relation":relation,"object":obj,"quote":line,
                              "predicate_end":part.start()+match.end(),"clause_end":part.end()})
    return found


def screen(plan):
    result={}
    for i,p in enumerate(plan.get("pages",[])):
        if not isinstance(p,dict) or not text(p.get("id")) or p["id"] in result:
            raise ValueError(f"invalid page id at index {i}")
        lines=[p.get("title"),*(b.get("anchor") for b in p.get("blocks",[]) if isinstance(b,dict))]
        result[p["id"]]=list(dict.fromkeys(x for x in lines if text(x)))
    return result


def inventory(lines, extra=""):
    return [r for line in lines for r in intervals(line,extra)]


def quantity(old,new,signal,plan,a,b):
    x,y=old["quantity"],new["quantity"]
    contexts=plan.get("transition_contract",{}).get("contexts",{})
    c0,c1=contexts.get(a,{}),contexts.get(b,{})
    if not stable_scope(plan,a,b):
        return ""
    cue=signal["object"]
    if cue and any(label and not same_quantity(label,cue) for label in (x,y)):
        return ""
    if x and y:
        return (cue or x) if same_quantity(x,y) else ""
    if cue and (not x or same_quantity(x,cue)) and (not y or same_quantity(y,cue)):
        if has(old["quote"],cue) and (has(new["quote"],cue) or has(signal["quote"],cue)):
            return cue
    candidates=[x,y,cue]
    for axis in ("metric","object"):
        v=c0.get(axis)
        if text(v) and text(c1.get(axis)) and key(v)==key(c1[axis]):
            candidates.append(v)
    candidates.extend(t.get("name") for t in plan.get("terms",{}).values() if isinstance(t,dict))
    shared={specific(n) for n in candidates if specific(n) and has(old["quote"],n) and has(new["quote"],n)}
    if x or y:
        label=x or y
        return label if label in shared else ""
    return next(iter(shared)) if len(shared)==1 else ""


def judge(a,b,old,new,relation,obj,cue,origin):
    base={"from":a,"to":b,"origin":origin,"relation":relation,"object":obj,"claim":cue,
          "before":old,"after":new}
    def outcome(status,why):
        return dict(base,status=status,reason=why)
    if not obj:
        return outcome("needs_review","屏显未唯一绑定同一个被比较的量。")
    if old["mixed_units"] or new["mixed_units"] or not old["unit"] or old["unit"]!=new["unit"]:
        return outcome("needs_review","单位缺失、不一致或混用；未做单位换算。")
    l,h=Decimal(old["lo"]),Decimal(old["hi"])
    x,y=Decimal(new["lo"]),Decimal(new["hi"])
    if l>h or x>y:
        return outcome("needs_review","端点次序不是从小到大，需辨认区间或方向。")
    if (old["endpoint_sensitive"] or new["endpoint_sensitive"]) and ({l,h}&{x,y}):
        return outcome("needs_review","端点相等且括号可能表示开边界，需核对端点是否计入。")
    within=l<=x and y<=h
    covers=x<=l and h<=y
    same=l==x and h==y
    ok={"within":within,"narrow":within and not same,"expand":covers and not same,"beyond":not within}[relation]
    formula={"within":"旧下界≤新下界，且新上界≤旧上界","narrow":"新范围是原范围的真子区间",
             "expand":"新范围完整覆盖原范围，且至少一端向外延伸","beyond":"新范围至少有一端越出原范围"}[relation]
    return outcome("verified" if ok else "contradiction",
                   f"旧[{l}, {h}]，新[{x}, {y}]，单位{old['unit']}。{formula}：{'成立' if ok else '不成立'}。")


def hint(a,b,cue,olds,news,why):
    return {"from":a,"to":b,"origin":"screen_lexical","status":"needs_review",
            "claim":cue,"before_candidates":olds,"after_candidates":news,"reason":why}


def choose(olds,news,sig,plan,a,b,receiver):
    """Prefer compatible named quantities. An unrelated count/index is not a rival interval."""
    right=[n for n in news if n["quote"]==sig["quote"]] or news
    direct=False
    if sig["relation"] in ("narrow","expand"):
        operands=[n for n in right if n["quote"]==sig["quote"] and sig["predicate_end"]<=n["span"][0]<sig["clause_end"]]
        if operands:
            gap=clean(sig["quote"])[sig["predicate_end"]:operands[0]["span"][0]].strip()
            if re.fullmatch(r"(?:至|到|为|成|从|至约|取值|搜索|候选|扫描|的|范围|区间|to|range|values?|[:=\s])*",gap,re.I):
                if len(operands)>1:
                    return None
                right=operands
                direct=True
    pairs=[(o,n) for o in olds for n in right
           if o["unit"] and o["unit"]==n["unit"] and not o["mixed_units"] and not n["mixed_units"]]
    matches={}
    for o,n in pairs:
        q=quantity(o,n,sig,plan,a,b)
        witnesses=[]
        if not q and direct:
            # An explicitly governed new range can refer to the old named estimate
            # reprinted on this page. Numeric coincidence alone does not bind a subject.
            for repeat in news:
                if repeat is n or repeat["unit"]!=o["unit"] or (Decimal(repeat["lo"]),Decimal(repeat["hi"]))!=(Decimal(o["lo"]),Decimal(o["hi"])):
                    continue
                if repeat["role"]!="estimate":
                    continue
                ref=quantity(o,repeat,{"object":"","quote":repeat["quote"]},plan,a,b)
                named_line=None
                if not ref:
                    ref,named_line=named_repeat(o,receiver,plan,a,b)
                if ref and not n["quantity"]:
                    q=ref
                    witnesses=[{"page":b,"quote":repeat["quote"],"purpose":"接收页重列估计区间"}]
                    if named_line:
                        witnesses.append({"page":b,"quote":named_line,"purpose":"同页面具名回指上一估计量"})
                    break
        if q:
            comparable=(key(q),key(o["quantity"]),o["unit"],Decimal(o["lo"]),Decimal(o["hi"]),Decimal(n["lo"]),Decimal(n["hi"]),
                        o["endpoint_sensitive"],n["endpoint_sensitive"])
            matches.setdefault(comparable,(o,n,q,witnesses))
    if len(matches)==1:
        return next(iter(matches.values()))
    if not matches and len(olds)==1 and len(right)==1:
        o,n=olds[0],right[0]
        return o,n,quantity(o,n,sig,plan,a,b),[]
    return None


def explicit(link,rows,source):
    if not isinstance(link,dict):
        raise ValueError("range_links entries must be objects")
    a,b=link.get("from"),link.get("to")
    order=list(source)
    if not text(a) or not text(b) or a not in source or b not in source or order.index(b)!=order.index(a)+1:
        raise ValueError("range_links needs two adjacent page IDs")
    obj,unit,relation=link.get("object"),link.get("unit"),link.get("relation")
    if not text(obj) or not text(unit) or len(unit)>40 or not text(relation) or relation not in SIGNS:
        raise ValueError(f"{a}→{b}: invalid object, unit or relation")
    quotes=[link.get(k) for k in ("before","after","claim")]
    for pid,q in zip((a,b,b),quotes):
        if not text(q) or not any(has(s,q) for s in source[pid]):
            raise ValueError(f"{a}→{b}: missing {pid} screen quote {q!r}")
    before,after,claim=quotes
    selected=[intervals(q,unit) for q in (before,after)]
    if any(len(rs)!=1 for rs in selected):
        raise ValueError(f"{a}→{b}: select one interval in each numeric quote")
    old,new=selected[0][0],selected[1][0]
    if not all(has(q,obj) for q in (before,after)):
        raise ValueError(f"{a}→{b}: both numeric quotes must bind the declared quantity")
    if old["unit"]!=clean(unit) or new["unit"]!=clean(unit) or old["mixed_units"] or new["mixed_units"]:
        raise ValueError(f"{a}→{b}: declared unit does not match both numeric quotes")
    kinds={s["relation"] for s in signals(claim)}
    if kinds!={relation}:
        raise ValueError(f"{a}→{b}: claimed relation is not uniquely supported by the on-screen predicate")
    rows.append(judge(a,b,old,new,relation,obj,claim,"explicit_range_link"))
    return a,b,key(claim)


def audit(plan):
    source=screen(plan)
    rows,linked=[],set()
    links=plan.get("range_links",[])
    if not isinstance(links,list):
        raise ValueError("range_links must be an array")
    for index,link in enumerate(links):
        try:
            linked.add(explicit(link,rows,source))
        except ValueError as error:
            loc={k:link.get(k) for k in ("from","to","claim") if isinstance(link,dict) and text(link.get(k))}
            rows.append({"status":"invalid_link","reason":str(error),"origin":"explicit_range_link","link_index":index,**loc})
    ids=list(source)
    values={p:inventory(lines) for p,lines in source.items()}
    for a,b in zip(ids,ids[1:]):
        olds,news=values[a],values[b]
        if not olds or not news:
            continue
        cues=[s for line in source[b] for s in signals(line)]
        if not cues and len(olds)==len(news)==1 and olds[0]["role"]=="estimate" and news[0]["role"]=="scan":
            q=quantity(olds[0],news[0],{"object":"","quote":news[0]["quote"]},plan,a,b)
            probe=judge(a,b,olds[0],news[0],"within",q,news[0]["quote"],"screen_lexical")
            if probe["status"]=="contradiction":
                rows.append(hint(a,b,news[0]["quote"],olds,news,"估计区间与扫描区间作用不同，数值越过上一范围；未找到明确包含/扩大断言，请核对说明。"))
        for sig in cues:
            cue=sig["quote"]
            if any(pa==a and pb==b and (key(cue)==cq or cq in key(cue)) for pa,pb,cq in linked):
                continue
            pair=choose(olds,news,sig,plan,a,b,source[b])
            if not pair:
                rows.append(hint(a,b,cue,olds,news,"按同单位、被比较的量筛选后仍不能唯一定位；可用range_links指定屏显引文。"))
                continue
            if len({s["relation"] for s in cues if s["quote"]==cue})!=1:
                rows.append(hint(a,b,cue,olds,news,"同一屏显单元出现多个关系词，需明确哪一项约束哪个区间。"))
                continue
            old,new,obj,witnesses=pair
            if cue!=new["quote"] and obj and not has(cue,obj):
                rows.append(hint(a,b,cue,olds,news,"范围谓词与区间位于不同屏显单元，未能绑定同一个量。"))
                continue
            result=judge(a,b,old,new,sig["relation"],obj,cue,"screen_lexical")
            result["binding_witnesses"]=witnesses
            rows.append(result)
    return rows


def errors(rows):
    return [f"RANGE_CONTRADICTION: {r['from']}→{r['to']}「{r['claim']}」{r['reason']}"
            if r["status"]=="contradiction" else "RANGE_LINK: "+r["reason"]
            for r in rows if r["status"] in ("contradiction","invalid_link")]


def check(plan, profile):
    try:
        rows=audit(plan)
    except (TypeError,ValueError,AttributeError) as exc:
        return [f"RANGE_LINK: {exc}"]
    for r in rows:
        if r["status"]=="needs_review":
            print(f"RANGE_REVIEW {r['from']}→{r['to']} {r['reason']} 「{r['claim']}」",file=sys.stderr)
    return errors(rows)


def check_display(plan, slides):
    if slides is None:
        return []
    try:
        rows=audit(plan)
        ids=list(screen(plan))
    except (TypeError,ValueError,AttributeError):
        return []  # The storyboard hook already emits the input diagnostic.
    missing=[]
    for r in rows:
        if r["status"] not in ("verified","contradiction"):
            continue
        needed=[(r["from"],r["before"]["quote"]),(r["to"],r["after"]["quote"]),(r["to"],r["claim"])]
        needed.extend((v["page"],v["quote"]) for v in r.get("binding_witnesses",[]))
        for pid,q in needed:
            i=ids.index(pid)
            if i>=len(slides) or not has(slides[i],q):
                missing.append(f"RANGE_VISIBLE: {pid} 成品没有对应区间审读引文「{q}」")
    return list(dict.fromkeys(missing))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("plan",type=Path)
    ap.add_argument("--report",type=Path)
    args=ap.parse_args()
    if args.report and args.plan.resolve()==args.report.resolve():
        ap.error("report must not overwrite the input")
    try:
        data=args.plan.read_bytes()
        rows=audit(json.loads(data.decode("utf-8-sig")))
        report={"input_sha256":hashlib.sha256(data).hexdigest(),"checks":rows,"errors":errors(rows)}
    except (OSError,ValueError,TypeError,AttributeError) as exc:
        report={"checks":[],"errors":[f"RANGE_LINK: {exc}"]}
    report["status"]=("failed" if report["errors"] else "needs_review" if any(r["status"]=="needs_review" for r in report["checks"])
                      else "verified" if report["checks"] else "no_claims")
    output=json.dumps(report,indent=2,ensure_ascii=False)
    if args.report:
        args.report.parent.mkdir(parents=True,exist_ok=True)
        args.report.write_text(output+"\n",encoding="utf8")
    else:
        print(output)
    return int(bool(report["errors"]))


if __name__=="__main__":
    sys.exit(main())
