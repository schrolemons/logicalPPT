"""Verify local, recoverable evidence for a spoken transition and a projected list."""
import re
from transition_screen import norm

CLOSING_PREFIX = "主要贡献在于"
SUMMARY_LEAD = re.compile(r"^(?:总体(?:来[说看讲]|而言|上|说来)|总(?:的来[说看讲]|的说来|而言之)|"
                          r"综合(?:来看|而言|上述|以上)|综上(?:所述|可见)?|整体(?:来[看说]|而言)|概括(?:来说|而言))")

# A bridge may instead be an explicitly quoted subject present on both sides.
CUES = {
    "展开":"具体|其中|首先|第一|从.+?来看|就.+?而言|例如|以.+?为例|对于|分别|训练时|计算时|从训练|在训练|一方面|图中",
    "并列":"另外|此外|另一方面|其次|第二|第三|第四|第五|二是|另一|同时|同样|再看|相应地|在规划|规划方面|至于|也|同一",
    "对比":"相比|相对|相反|则|却|而|对照|换到|换成|相比之下",
    "因果":"因此|因而|所以|正因|由于|由此|为了|为此|要做到|为避免|得益于|使得|这样|原因",
    "步骤":"随后|然后|接着|再|据此|接下来|训练完成|训练结束|进入规划|按这个|选定|有了|得到|执行后|按此",
    "证据":"实验|结果|测得|数据显示|表明|验证|对照显示|观察到|成功率|研究发现|在.+?任务中",
    "限定":"但是|但|不过|只在|仅在|前提|范围|如果|若|仍需|限于|目前|取决于",
    "归纳":"因此|可见|这说明|由此|综合|总的来看|合起来|共同|概括|归纳|总体|也就是说|两者|这两|这些|"+CLOSING_PREFIX,
    "递进":"进一步|在此基础上|还要|还需要|更重要|除了|不仅|进而|还可以|要从",
}
BOUNDARY = re.compile(r'[。！？!?；;]+[”’」』）)]*|(?<![.])\.(?=\s|$)', re.U)
PENDING = re.compile(
    r"(?:可(?:以)?|将(?:会)?|需要|有待|还须|还需|值得|能)(?:再|进一步|随后|在后文)?"
    r"(?:(?:通过|用|由|进行|做)(?:后续|相应|有关|进一步的?)?(?:实验|测试|分析|研究|讨论)(?:来|加以)?)?"
    r"(?:检查|检验|核对|验证|确认|研究|探讨|讨论|说明|展开)[。！？.!?；;]*$"
)
GENERIC = {"这些信息","哪些信息","这种情况","这个问题","这一问题","这一结果","这一现象","这个方面","后续实验","相关实验"}


def sentences(text):
    """Keep original punctuation and decimal/abbreviation-internal periods."""
    result = []
    start = 0
    for mark in BOUNDARY.finditer(text):
        part = text[start:mark.end()].strip()
        if any(c.isalnum() for c in part):
            result.append(part)
        start = mark.end()
    if text[start:].strip():
        result.append(text[start:].strip())
    return result


def content_size(text):
    return sum(c.isalnum() for c in text)


def purpose_errors(page, spoken, next_opening):
    """Bind each private question to evidence in the very next spoken sentence."""
    pid = page["id"]
    moves = page.get("moves")
    if not isinstance(moves, list) or len(moves) != len(spoken) or not spoken:
        return [f"SPEECH_PURPOSE_COUNT: {pid} 每句登记[具体目的,留给后文的问题,下一句回答的原文短引]，逐项对应实际讲稿。"]
    errors = []
    for i, move in enumerate(moves):
        where = f"{pid} 第{i+1}句"
        if not isinstance(move,list) or len(move)!=3 or not isinstance(move[0],str) or content_size(move[0])<4:
            errors.append(f"SPEECH_PURPOSE: {where} 指明本句向听众说明哪个对象的什么问题。")
            continue
        _, question, answer = move
        following = spoken[i+1] if i+1<len(spoken) else next_opening
        if not following:
            if question is not None or answer is not None:
                errors.append(f"SPEECH_FINAL_HANDOFF: {where} 是全文末句，后两项填null以收束。")
        elif (not isinstance(question,str) or content_size(question)<4 or
              not isinstance(answer,str) or content_size(answer)<4 or norm(answer) not in norm(following)):
            errors.append(f"SPEECH_HANDOFF: {where} 写清留下的具体问题，从紧接的一句（含下一页首句）摘出实质回答。")
    script = norm("".join(spoken))
    groups = page.get("explanations",[])
    if not isinstance(groups,list):
        errors.append(f"SPEECH_EXPLANATION: {pid} explanations应为数组。")
    else:
        for group in groups:
            at = 0
            if isinstance(group,list) and len(group)==3 and all(isinstance(s,str) and content_size(s)>=4 for s in group):
                for quote in group:
                    quote=norm(quote)
                    index=script.find(quote,at)
                    if index<0:
                        break
                    at=index+len(quote)
                else:
                    continue
            errors.append(f"SPEECH_EXPLANATION: {pid} 依次短引回答、理由、回到任务的判断，可在同一句中完成。")
    if page["type"]=="method-comparison":
        axis=page.get("axis")
        if not isinstance(axis,str) or content_size(axis)<4 or norm(axis) not in norm(spoken[0]):
            errors.append(f"SPEECH_AXIS: {pid} 从首句摘出正文实际使用的比较口径。")
        for trade in page.get("tradeoffs",[]):
            decision=trade.get("decision")
            unit=next((u for u in page["units"] if u["id"]==trade["unit"]),{})
            if (not isinstance(decision,str) or content_size(decision)<4 or decision==trade["fact"]
                    or not any(norm(decision) in norm(q) for q in unit.get("say",[]))):
                errors.append(f"SPEECH_DECISION: {pid}.{trade['unit']} 引用本路线对任务的判断或具体得失，登记在同一单元的say中；可复用impact。")
    return errors


def point_name(line):
    # Only remove attribution or optionality outside the actual heading.
    return re.sub(r"\s*(?:[｜|]\s*(?:笔记解读|讲者解读|讲者归纳|论文原意)|[（(]可选[）)])\s*$", "", line).strip()


def visible_pairs(lines, chrome=()):
    """Conservative independent check for consecutive heading/description pairs."""
    candidates = set()
    for idx in range(len(lines)-1):
        name, detail = point_name(lines[idx]), lines[idx+1]
        if (re.fullmatch(r"[\w\-、与]{2,10}", name) and not name[0].isdigit()
                and not (idx+1 in chrome and idx in chrome)
                and len(detail) >= max(9,len(name)+3)
                and re.search(r"[。！？]$",detail) and not detail.startswith("[")):
            candidates.add(idx+1)
    return sorted(n for n in candidates if n-2 in candidates or n+2 in candidates)


def pending_claim_errors(page, parts, next_opening):
    errors=[]
    evidence=page.get("followups",[])
    if not isinstance(evidence,list):
        return [f"SPEECH_FOLLOWUP: {page['id']} followups须为数组。"]
    proofs={}
    for row in evidence:
        if (not isinstance(row,list) or len(row)!=3 or type(row[0]) is not int or not 1<=row[0]<=len(parts)
                or row[0] in proofs or not all(isinstance(q,str) and q.strip() for q in row[1:])):
            errors.append(f"SPEECH_FOLLOWUP: {page['id']} 使用[句号序数,具体检查对象,紧接说明的方法或后果]。")
            continue
        proofs[row[0]]=tuple(norm(q) for q in row[1:])
    for i,part in enumerate(parts,1):
        if not PENDING.search(part):
            if i in proofs:
                errors.append(f"SPEECH_FOLLOWUP: {page['id']} 第{i}句的旧说明须随讲稿更新。")
            continue
        subject,detail=proofs.get(i,("",""))
        following=parts[i] if i<len(parts) else norm(next_opening)
        if not (content_size(subject)>=3 and subject not in GENERIC and subject in part and subject in following
                and content_size(detail)>=4 and detail!=subject and detail in following):
            errors.append(f"SPEECH_ORPHAN: {page['id']} 第{i}句「{part}」只预告核验或讨论。"
                          "删去，或在紧接的讲解中点明同一对象及具体方法，并登记followups。")
    return errors


def logic_errors(page, lines, script, *, next_opening=""):
    pid = page["id"]
    errors = []
    spoken = sentences(script)
    parts = [norm(s) for s in spoken]
    errors.extend(pending_claim_errors(page,parts,next_opening))
    edges = page.get("links")
    if not isinstance(edges,list) or len(edges) != max(0,len(parts)-1):
        errors.append(f"SPEECH_LINK_COUNT: {pid} 有{len(parts)}句，每对相邻句须依次登记一条links。")
    else:
        for i,edge in enumerate(edges):
            where = f"{pid} 第{i+1}→{i+2}句"
            if (not isinstance(edge,list) or len(edge) not in (3,4)
                    or not all(isinstance(v,str) and v.strip() for v in edge)
                    or edge[0] not in CUES):
                errors.append(f"SPEECH_LINK_SYNTAX: {where} 使用[关系,前句短引,后句短引,可选的共指词]。")
                continue
            rel, left, right = edge[0],norm(edge[1]),norm(edge[2])
            if min(content_size(left),content_size(right))<4 or left not in parts[i] or right not in parts[i+1]:
                errors.append(f"SPEECH_LINK_SPAN: {where} 两段实质短引须分别落在相邻原句。")
                continue
            if len(edge)==4:
                term=norm(edge[3])
                valid=content_size(term)>=2 and term in left and term in right and term not in {
                    "这种","这个","这个问题","这类","方案","方法","情况","结果","因此","所述","这些","进一步"}
            else:
                cue=re.search(CUES[rel],right)
                valid=bool(cue and content_size(right[:cue.start()]+right[cue.end():])>=4)
            if not valid:
                errors.append(f"SPEECH_LINK_BRIDGE: {where}「{rel}」缺少相符的关系提示和具体内容，或两侧短引未包含同一具体对象。")
    points=page.get("points")
    if not isinstance(points,list):
        return errors+[f"SPEECH_POINT_SCHEMA: {pid} 按实际阅读顺序登记points；无列点页填[]。"]
    registered=[]
    speech=norm(script)
    at=0
    for point_index,spec in enumerate(points):
        if (not isinstance(spec,list) or len(spec)!=2 or type(spec[0]) is not int
                or not 1<=spec[0]<=len(lines) or not isinstance(spec[1],str) or content_size(spec[1])<4):
            errors.append(f"SPEECH_POINT_SCHEMA: {pid} 每项使用[原小标题的屏显编号,该项解释短引]。")
            continue
        idx, quote=spec
        name=norm(point_name(lines[idx-1]))
        quote=norm(quote)
        if (idx in registered or not name or name==quote or
                not any(idx in u["screen"] and any(quote in norm(s) for s in u["say"]) for u in page["units"])):
            errors.append(f"SPEECH_POINT_SOURCE: {pid} #{idx} 小标题和独立的解释短引须落在同一必讲组件，且不可重复。")
            continue
        registered.append(idx)
        # Search for a local name/explanation pair. Reject reciting all headings
        # up front and then relying on a remote mention for each explanation.
        pos=speech.find(name,at)
        passed=False
        while pos>=0:
            end=speech.find(quote,pos+len(name))
            next_names = [
                norm(point_name(lines[item[0]-1])) for item in points[point_index+1:]
                if isinstance(item,list) and len(item)==2 and type(item[0]) is int and 1<=item[0]<=len(lines)
            ]
            if end>=0 and len(sentences(speech[pos:end+len(quote)]))<=2 and not any(
                    other in speech[pos+len(name):end] for other in next_names):
                at=end+len(quote)
                passed=True
                break
            pos=speech.find(name,pos+len(name))
        if not passed:
            errors.append(f"SPEECH_POINT_NAME_ORDER: {pid} #{idx}「{point_name(lines[idx-1])}」须按屏显顺序说出原名，再就近说明「{spec[1]}」。")
    chrome={n for unit in page.get("optional",[]) if unit["role"]=="chrome" for n in unit["screen"]}
    expected=visible_pairs(lines,chrome) if page["type"]!="agenda" else []
    if [n for n in registered if n in expected]!=expected:
        errors.append(f"SPEECH_POINT_ROSTER: {pid} 成组的屏显小标题应按顺序登记{expected}，请对照实际画面。")
    if page["type"]=="method-recap" and not points:
        errors.append(f"SPEECH_POINT_ROSTER: {pid} 词条总结需登记原词条。")
    if page["type"]=="conclusion":
        display=[lines[n-1] for u in page["units"] for n in u["screen"]]
        separate_chart=(any(re.match(r"^(?:图|表|Fig\.?|Table)\s*\d",v,re.I) for v in display)
                        and sum(bool(re.fullmatch(r"[\d.]+\s*(?:%|秒|ms|s)?",v)) for v in display)>=2)
        if separate_chart or any(u.get("role") not in {"answer","synthesis","scope","limitation","future"} for u in page["units"]):
            errors.append(f"SPEECH_CONCLUSION: {pid} 结论可概括回答、意义、范围及原文的局限和未来方向；详细实验读图另页。")
        last_paragraph = next((p.strip() for p in reversed(script.splitlines()) if p.strip()), "")
        if not SUMMARY_LEAD.match(last_paragraph):
            errors.append(f"SPEECH_CLOSING_LEAD: {pid} 最后一段须以“总体来说”等总括语起笔，随后交代论文的整体判断。")
        ending = spoken[-1] if spoken else ""
        if not ending.startswith(CLOSING_PREFIX):
            errors.append(f"SPEECH_CLOSING_PREFIX: {pid} 口播末句须直接以“{CLOSING_PREFIX}”开头。")
        claim = norm(ending.removeprefix(CLOSING_PREFIX))
        answers = [norm(q).removeprefix(CLOSING_PREFIX).lstrip(",:") for u in page["units"]
                   if u.get("role") == "answer" for q in u["say"]]
        if not any(content_size(q)>=4 and q in claim for q in answers):
            errors.append(f"SPEECH_CLOSING: {pid} 末句应含answer单元登记的全篇贡献短引，收回核心问题及整体意义。")
    return errors

