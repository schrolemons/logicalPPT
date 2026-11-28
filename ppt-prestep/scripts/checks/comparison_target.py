"""Check which operands a displayed comparison actually relates to its declared target."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import unicodedata


def text(value):
    return isinstance(value,str) and bool(value.strip())


def norm(value):
    return "".join(unicodedata.normalize("NFKC",value).casefold().split())


def has(line,quote):
    return text(line) and text(quote) and norm(quote) in norm(line)


def screen(plan):
    pages={}
    for p in plan.get("pages",[]):
        if not isinstance(p,dict) or not text(p.get("id")) or p["id"] in pages:
            raise ValueError("pages need unique nonempty IDs")
        lines=[p.get("title"),*(v.get("anchor") for v in p.get("blocks",[]) if isinstance(v,dict))]
        pages[p["id"]]=list(dict.fromkeys(x for x in lines if text(x)))
    return pages


AIM=re.compile(r"核对|核验|复核|核查|检验|校验|验证|检查|确认|对照|验证|cross.check|validat|verif|check",re.I)
NO_AIM=re.compile(r"无需|不用|并非要|不能据此|未能|尚未|不涉及|not\s+(?:to|yet)",re.I)
REFERENCE=re.compile(r"整体|总体|总估计|合并(?:值|估计|结果)|综合(?:值|估计|结果)|联合(?:值|估计|结果)|"
                     r"全样本|全量|全程(?:记录|数据|测量|拟合)|整(?:段|条)(?:记录|数据|测量|曲线|拟合)|"
                     r"完整(?:的)?(?:测量|记录|曲线|数据|轨迹|样本|拟合)|"
                     r"完整[^，,。；;！？!?\n]{0,20}?(?:拟合|换算|估计|推断|推算|计算|回归)|"
                     r"整(?:段|条)[^，,。；;！？!?\n]{0,20}?(?:换算|折算|拟合|估算|估计|推断|推算|计算|给出|得到)|"
                     r"参照(?:值|量)|标称|标准值|认证值|基准值|上(?:一)?页|上述|前述|上一步|这一(?:值|结果|估计)|"
                     r"global|overall|pooled|combined|reference|preceding|previous",re.I)
SPLIT=re.compile(r"拆(?:开|分)|分(?:组|开|项|途径|两路)|独立|分别|各自|两(?:个|项|种|条|组|路|套|次)|"
                 r"二者|两者|两份|两段|片段|分段|拆段|早段|晚段|前段|后段|前后阶段|"
                 r"split|independent|two\s+(?:methods|estimates|groups|segments)",re.I)
COMPAT=re.compile(r"相容|兼容|相符|一致|吻合|重叠|相交|接近|相近|重合|不符|冲突|相差|差值|相减|差异|"
                  r"compatible|consisten|agree|overlap|difference|differ\b|match(?:ed)?\b",re.I)
OUTCOME=r"(?:相容|兼容|相符|一致|吻合|重叠|相交|接近|相近|重合|不符|冲突|相差|相减|差异为|差值为|偏差为|之差为|差为|差了|高出|低于|高于|大于|小于|相等|差距为|compatible|consistent|agree|overlap|differ|match)"
PROPOSED=re.compile(r"是否|能否|待(?:比|查|核)|若|假设|将(?:比较|检验)|计划|尚未|有待|仍待|未报告|"
                    r"尚不清楚|未知|无法(?:判断|确定)|可能会|[?？]|"
                    r"\b(?:whether|might|intend|if|will)\b",re.I)
BOUNDARY=re.compile(r"[。；;！？!?\n]|(?<!\d)\.(?!\d)")
JOIN=r"(?:与|和|同|及|对|跟|相对于|相比于?|对照|vs\.?|versus|and|with|to|,|、)"
MOD=r"(?:的|两者|二者|两种|这两组|两组|结果|估计|读数|值|数值|区间|置信区间|测量值|相互|彼此|基本|大致|高度|完全|部分|明显|并不|不|未|无|约|均|均有|的确|有|可|are|were|is|both|mutually|do|not|their|intervals|estimates){0,8}"
REVERSE=r"(?:相较于|相对于|相比于?|较|比)"
EN_JOIN=r"(?:agrees?with|iscompatiblewith|overlapswith|overlaps|differsfrom|matches|differsby)"


def lex_parts(line):
    return [p.strip() for p in BOUNDARY.split(line) if p.strip()]


def substitute(line,names):
    """Replace registered operand names longest first, preserving distinct overlapping names."""
    ordered=sorted({norm(x) for x in names},key=lambda v:(-len(v),v))
    tokens={n:f"⟦{i}⟧" for i,n in enumerate(ordered)}
    def pattern(n):
        literal=re.escape(n)
        # Keep a single Latin variable from matching another ASCII identifier.
        if re.fullmatch(r"[a-z0-9_]+",n):
            before=r"(?<![a-z0-9_])" if len(n)==1 else ""
            after=r"(?![a-z0-9_])" if len(n)==1 else ""
            return before+literal+after
        return literal
    rx=re.compile("|".join(pattern(n) for n in ordered))
    # Preserve spaces when matching a single Latin name, remove them after replacement.
    raw=" ".join(unicodedata.normalize("NFKC",line).casefold().split())
    for n in ordered:
        if re.search(r"[a-z]",n) and len(n)>1:
            # Match a registered multi-word English name regardless of interword whitespace.
            for name in names:
                if norm(name)==n and " " in name.strip():
                    raw=raw.replace(" ".join(name.casefold().split()),n)
    return "".join(rx.sub(lambda m:tokens[m[0]],raw).split()),tokens


def comparative(line,left,right,names):
    """Require an asserted comparison with left and right in operand position."""
    for clause in lex_parts(line):
        if PROPOSED.search(clause):
            continue
        s,tokens=substitute(clause,names)
        for first,second in ((left,right),(right,left)):
            a,b=(re.escape(tokens[norm(k)]) for k in (first,second))
            if re.search(a+MOD+JOIN+MOD+b+r"(?:[,，](?:两者|二者))?"+MOD+OUTCOME+r"(?!性)",s):
                return True
            if re.search(a+REVERSE+b+r"(?:高|低|多|少|大|小|长|短)",s):
                return True
            if re.search(a+EN_JOIN+b,s):
                return True
            if re.search(a+r"(?:-|−|减去|减)"+b+r"(?:=|等于|为)",s):
                return True
    return False


def located(lines,q):
    return any(has(s,q) for s in lines)


def row(a,b,origin,intent,targets,before,claim,comparisons,status,reason):
    return dict(**{"from":a,"to":b},origin=origin,intent=intent,targets=targets,before=before,claim=claim,
                comparisons=comparisons,actual_operands=[[c["left"],c["right"]] for c in comparisons if c.get("left") and c.get("right")],
                status=status,reason=reason)


def undeclared_reference(lines,claim,targets,names,ops):
    """A different observable contrast can prevent a definitive mismatch judgment."""
    for line in lines:
        for clause in lex_parts(line):
            if not any(has(clause,t) for t in targets) or PROPOSED.search(clause):
                continue
            if len(targets)==2:
                if comparative(clause,*targets,names):
                    return line
                if not all(has(clause,t) for t in targets):
                    continue
                if COMPAT.search(clause) and not any(comparative(clause,c["left"],c["right"],names) for c in ops):
                    return line
                continue
            if any(comparative(clause,t,other,names) for t in targets for other in names if norm(t)!=norm(other)):
                return line
            # A claim or background listing does not place the target in an operation.
            # Separate comma-clauses prevent an incidental target from inheriting A/B's result.
            for part in re.split(r"[,，]",clause):
                if not any(has(part,t) for t in targets) or not COMPAT.search(part):
                    continue
                if any(comparative(part,c["left"],c["right"],names) for c in ops):
                    continue
                if not (has(claim,part) and AIM.search(part)):
                    return line
    return None


def explicit(link,pages):
    if not isinstance(link,dict):
        raise ValueError("comparison link must be an object")
    a,b=link.get("from"),link.get("to")
    order=list(pages)
    if not text(a) or not text(b) or a not in pages or b not in pages or order.index(b)!=order.index(a)+1:
        raise ValueError("need an adjacent from/to page pair")
    intent,targets=link.get("intent"),link.get("targets")
    want={"reference":1,"agreement":2}
    if not text(intent) or intent not in want or not isinstance(targets,list) or len(targets)!=want[intent]:
        raise ValueError("reference needs one target; agreement needs two targets")
    if not all(text(t) for t in targets) or len(set(map(norm,targets)))!=len(targets):
        raise ValueError("declared targets need distinct nonempty names")
    before,claim=link.get("before"),link.get("claim")
    if not located(pages[a],before) or not located(pages[b],claim):
        raise ValueError("before/claim excerpt cannot be located on its declared page")
    if not all(has(claim,t) for t in targets):
        raise ValueError("claim omits a named target")
    if intent=="reference" and (not has(before,targets[0]) or not AIM.search(claim) or NO_AIM.search(claim)):
        raise ValueError("prior excerpt and stated checking aim must identify the reference")
    if intent=="agreement" and not (COMPAT.search(claim) or "比较" in claim or "对比" in claim):
        raise ValueError("claim must identify the comparison of the two named targets")
    ops=link.get("comparisons")
    if not isinstance(ops,list) or not ops:
        raise ValueError("declare at least one actual comparison")
    names=set(targets)
    for c in ops:
        if not isinstance(c,dict) or not all(text(c.get(k)) for k in ("left","right","result")):
            raise ValueError("comparison needs left/right/result")
        if norm(c["left"])==norm(c["right"]):
            raise ValueError("comparison operands must be distinct")
        if not located(pages[b],c["result"]) or not all(has(c["result"],c[k]) for k in ("left","right")):
            raise ValueError("declared operands and result must be locatable in the recipient's result excerpt")
        names.update((c["left"],c["right"]))
    bound=[c for c in ops if comparative(c["result"],c["left"],c["right"],names)]
    expected=set(map(norm,targets))
    matches=any(expected <= {norm(c["left"]),norm(c["right"])} for c in bound)
    def output(status,reason):
        r=row(a,b,"explicit_comparison_link",intent,targets,before,claim,ops,status,reason)
        r["actual_operands"]=[[c["left"],c["right"]] for c in bound]
        return r
    if matches:
        return output("verified","结果句把所声称的目标放在了实际比较的操作数位置。")
    if len(bound)!=len(ops):
        return output("needs_review","引文能定位，尚未从已陈述的结果中确定每一对操作数；请核对图、表或句法。")
    if intent=="reference":
        possible_aliases={v for c in bound for v in (c["left"],c["right"])
                          if (re.match(r"^[+−-]?\d",v) and has(before,v)) or
                          re.search(r"^(?:上页|上一页|上述|前述|原|该|这[个一])(?:参照|基准|估计|数值|读数|结果)",v)}
        if possible_aliases:
            return output("needs_review","实际操作数可能用数值或代称指回前页参照；需把两种写法的对应关系显示出来。")
    alternate=undeclared_reference(pages[b],claim,targets,names,ops)
    if alternate:
        r=output("needs_review","接收页还有涉及目标的潜在对照，当前登记可能漏掉了证据。")
        r["additional_evidence"]=alternate
        return r
    return output("contradiction","已登记并定位的比较仅连接"+ "、".join(c["left"]+"与"+c["right"] for c in bound)+
                  "；这份操作数记录不能兑现所声称的目标"+ "、".join(targets)+"。")


def implicit(a,b,pages):
    prior=next((s for s in pages[a] if REFERENCE.search(s)),None)
    if not prior:
        return []
    cues=[s for s in pages[b] if AIM.search(s) and not NO_AIM.search(s) and REFERENCE.search(s)]
    if not cues:
        return []
    split=next((s for s in pages[b] if SPLIT.search(s)),None)
    result=next((s for s in pages[b] if COMPAT.search(s) and not PROPOSED.search(s) and s not in cues),None)
    if not split or not result:
        return []
    rows=[]
    for cue in cues:
        # A clearly phrased agreement objective on its own does not promise to check the aggregate.
        aim_clause=next((part for part in re.split(r"[，,。；;！？!?]",cue)
                         if (m:=AIM.search(part)) and REFERENCE.search(part,m.end())),None)
        if not aim_clause:
            continue
        r=row(a,b,"screen_lexical","reference",[],prior,cue,[{"left":None,"right":None,"result":result}],
              "needs_review","前页给出整体或参照结果，后页声称核对并报告分路相容；需确认参照量是否直接参加了对照。")
        r["decomposition"]=split
        rows.append(r)
    return rows


def audit(plan):
    pages=screen(plan)
    links=plan.get("comparison_links",[])
    if not isinstance(links,list):
        raise ValueError("comparison_links must be an array")
    rows=[]
    covered=[]
    for i,link in enumerate(links):
        try:
            r=explicit(link,pages)
            r["link_index"]=i
            rows.append(r)
            covered.append((r["from"],r["to"],r["claim"]))
        except ValueError as exc:
            loc={k:link[k] for k in ("from","to","claim") if isinstance(link,dict) and text(link.get(k))}
            rows.append(dict(loc,status="invalid_link",origin="explicit_comparison_link",link_index=i,reason=str(exc)))
    ids=list(pages)
    for a,b in zip(ids,ids[1:]):
        for r in implicit(a,b,pages):
            if not any(a==x and b==y and has(r["claim"],q) for x,y,q in covered):
                rows.append(r)
    return rows


def errors(rows):
    return [f"COMPARISON_TARGET: {r['from']}→{r['to']}「{r['claim']}」{r['reason']}"
            if r["status"]=="contradiction" else f"COMPARISON_LINK: {r['reason']}"
            for r in rows if r["status"] in ("contradiction","invalid_link")]


def check(plan,profile):
    try:
        rows=audit(plan)
    except (TypeError,ValueError,AttributeError) as exc:
        return [f"COMPARISON_LINK: {exc}"]
    for r in rows:
        if r["status"]=="needs_review":
            print(f"COMPARISON_REVIEW {r['from']}→{r['to']} {r['reason']}「{r['claim']}」",file=sys.stderr)
    return errors(rows)


def check_display(plan,slides):
    if slides is None:
        return []
    try:
        rows=audit(plan)
        ids=list(screen(plan))
    except (TypeError,ValueError,AttributeError):
        return []
    missing=[]
    for r in rows:
        if r["status"] not in ("verified","contradiction"):
            continue
        witnesses=[(r["from"],r["before"]),(r["to"],r["claim"])]
        witnesses.extend((r["to"],c["result"]) for c in r["comparisons"])
        for pid,q in witnesses:
            i=ids.index(pid)
            if i>=len(slides) or not has(slides[i],q):
                missing.append(f"COMPARISON_VISIBLE: {pid} 成品缺少比较依据「{q}」")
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
        report={"checks":rows,"errors":errors(rows),"input_sha256":hashlib.sha256(data).hexdigest()}
    except (OSError,ValueError,TypeError,AttributeError) as exc:
        report={"checks":[],"errors":[f"COMPARISON_LINK: {exc}"]}
    report["status"]=("failed" if report["errors"] else "needs_review" if any(r["status"]=="needs_review" for r in report["checks"])
                      else "verified" if report["checks"] else "no_claims")
    s=json.dumps(report,indent=2,ensure_ascii=False)
    if args.report:
        args.report.parent.mkdir(parents=True,exist_ok=True)
        args.report.write_text(s+"\n",encoding="utf8")
    else:
        print(s)
    return int(bool(report["errors"]))


if __name__=="__main__":
    sys.exit(main())
