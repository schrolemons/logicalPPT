"""Deterministic parsing and validation of a presentation's nested logic tree."""
import hashlib
import json
import re
from pathlib import Path
import question_logic as qlogic
from tree_catalog import (CANVAS_RULES, PATTERNS, VAGUE_ACTIONS,
                          VERB_CLASSES, required_edges, role_regex)

QUESTIONNAIRE=Path(__file__).resolve().parents[1]/"references"/"论文解构问卷.md"
IDENTIFIER=re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")

def questionnaire():
    source=QUESTIONNAIRE.read_text(encoding="utf-8-sig")
    # Supplemental writing areas do not change the canonical questions or saved-answer revision.
    source=re.sub(r"^<!-- reading-form-note:start -->\n.*?^<!-- reading-form-note:end -->\n", "", source, flags=re.M | re.S)
    questions=[]
    seen=set()
    heading=""
    for line in source.splitlines():
        if line.startswith("## "):
            heading=line[3:].strip()
        elif line.startswith("- "):
            question=line[2:].replace("**","").strip()
            if question not in qlogic.BY_PROMPT:
                raise ValueError(f"未登记子问，请核对「{heading}」中的题干：{question}")
            if question in seen:
                raise ValueError(f"问卷中的题干重复：{question}")
            seen.add(question)
            spec=qlogic.BY_PROMPT[question]
            questions.append({**spec, "id":f"q{len(questions)+1:02}", "section":heading,
                              "question":question, "parts":list(spec["fields"])})
    missing=qlogic.BY_PROMPT.keys()-seen
    if missing:
        raise ValueError("子问库仍含问卷未使用的题干："+"、".join(sorted(missing)))
    qlogic.validate_schema(qlogic.SCHEMA)
    return digest({"form":source,"schema":qlogic.SCHEMA}),questions

def load(path):
    return json.loads(Path(path).read_text("utf-8-sig"))

def digest(plan):
    return hashlib.sha256(json.dumps(plan,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def template():
    revision,questions=questionnaire()
    return {"questionnaire":revision,"paper":{"title":"","file":"","sources":{}},
            "materials":{"requirements":[],"background":[],"inferences":[],"bold_headings":[]},
            "lexicon":{"nouns":{},"verbs":{},"figures":{}},
            "answerObjects":qlogic.objects(), "answers":qlogic.slots(questions),
            "deck":{"pages":[],"diamonds":[]}}

def record(value):
    return value if isinstance(value,dict) else {}

def items(value):
    return value if isinstance(value,list) else []

def text(value):
    return isinstance(value,str) and value.strip() and value.strip().casefold() not in ("待补","待填","待定","todo","tbd","…")

def name(value):
    return isinstance(value,str) and IDENTIFIER.fullmatch(value) is not None

def spans(tokens,lexicon):
    for token in items(tokens):
        if isinstance(token,str):
            yield {"text":token}
        elif isinstance(token,dict) and len(token)==1:
            kind,identifier=next(iter(token.items()))
            if kind in ("n","v") and name(identifier):
                entry=record(lexicon.get("nouns" if kind=="n" else "verbs")).get(identifier)
                if isinstance(entry,dict) and text(entry.get("word")):
                    yield {"text":entry["word"],"tag":kind,"id":identifier,
                           "subscript":identifier if kind=="n" else str(entry.get("type",""))}

def surface(clause,lexicon):
    return clause["text"] if isinstance(clause.get("text"),str) else "".join(s["text"] for s in spans(clause.get("tokens"),lexicon))

class Check:
    def __init__(self,plan,base):
        self.plan=record(plan)
        self.base=base
        self.lexicon=record(self.plan.get("lexicon"))
        self.sources=record(record(self.plan.get("paper")).get("sources"))
        self.nouns=record(self.lexicon.get("nouns"))
        self.verbs=record(self.lexicon.get("verbs"))
        self.figures=record(self.lexicon.get("figures"))
        self.issues=[]
        self.tasks=[]
        self.readbacks=[]

    def require(self,value,where,message):
        if not value:
            self.issues.append({"at":where,"message":message})
        return bool(value)

    def fields(self,row,keys,where):
        for key in keys:
            self.require(text(row.get(key)),f"{where}.{key}","填写具体内容。")

    def refs(self,ids,where):
        self.require(isinstance(ids,list) and ids and all(name(i) and i in self.sources for i in ids),
                     where,"至少引用一条已登记原文或说明依据。")
        return [i for i in items(ids) if name(i) and i in self.sources]

    def source_check(self):
        paper=record(self.plan.get("paper"))
        self.fields(paper,("title","file"),"paper")
        if text(paper.get("file")):
            path=self.base/paper["file"]
            try:
                with path.open("rb") as f:
                    found=b"%PDF-" in f.read(1024)
            except (OSError,ValueError):
                found=False
            self.require(found and path.suffix.lower()==".pdf","paper.file",f"找不到可读的论文PDF：{path}")
        for key,values in record(self.plan.get("materials")).items():
            self.require(key in ("requirements","background","inferences","bold_headings")
                         and isinstance(values,list) and all(text(s) for s in values),
                         f"materials.{key}","材料填写为文字列表，可在不适用时留空。")
        for id_,entry in self.sources.items():
            self.require(name(id_) and isinstance(entry,dict),f"paper.sources.{id_}","来源使用稳定编号。")
            self.fields(record(entry),("locator","quote"),f"paper.sources.{id_}")
        for key,entries in (("nouns",self.nouns),("verbs",self.verbs),("figures",self.figures)):
            self.require(isinstance(self.lexicon.get(key),dict),f"lexicon.{key}","填写字典。")
            seen=set()
            for id_,row in entries.items():
                n=f"lexicon.{key}.{id_}"
                self.require(name(id_) and isinstance(row,dict),n,"成员需要有效编号。")
                e=record(row)
                self.fields(e,("word","meaning") if key!="figures" else ("locator","purpose"),n)
                word=e.get("word")
                if text(word):
                    self.require(word not in seen,n,"相同词段只登记一次。")
                    seen.add(word)
                if key=="verbs":
                    self.require(e.get("type") in VERB_CLASSES,n,"动词类型须为精确或广泛。")
                    self.require(text(word) and word not in VAGUE_ACTIONS,n,"换成能指明具体行为或宏观机制的动词。")

    def clause(self,row,where):
        c=record(row)
        # Legacy drafts may carry explicit terms. Raw screen text needs no annotations.
        for i,word in enumerate(items(c.get("tokens"))):
            if isinstance(word,str):
                continue
            if self.require(isinstance(word,dict) and len(word)==1,where,f"tokens[{i}] 需要词库引用或文字。"):
                role,identifier=next(iter(word.items()))
                bank={"n":self.nouns,"v":self.verbs}.get(role,{})
                self.require(name(identifier) and identifier in bank,where,f"tokens[{i}] 引用了不存在的词元。")
        result=surface(c,self.lexicon)
        self.require(text(result),where,"填写完整分句。")
        from reading_aids import is_aid
        self.require(not is_aid(result,c.get("unitKind")),where,"页码、角标和来源行属于排版辅助信息，不作为论证成员。")
        from discourse_units import source_units
        self.require(len(source_units(result))<=1 and not result.rstrip().endswith(("，",",","、")),
                     where,"分句以句号或分号为界，逗号内的条件、动作和结果保留在同一句。")
        return result

    def answers(self):
        revision,questions=questionnaire()
        if self.require(self.plan.get("questionnaire")==revision, "questionnaire",
                        "问卷版本变更，请用init新建本版底稿，将旧答案按对象编号迁入。"):
            qlogic.check_answers(self,questions)

    def node(self,value,level,where):
        row=record(value)
        self.require(name(row.get("id")),where,"每个元需要编号。")
        self.fields(row,("goal",),where)
        refs=self.refs(row.get("evidence"),where+".evidence")
        positions=record(row.get("position"))
        self.require(isinstance(row.get("position"),dict)
                     and all(name(k) and (text(v) or (isinstance(v,dict) and text(v.get("role"))))
                             for k,v in positions.items()),where+".position","为每个菱形声明逻辑位置。")
        opens=record(row.get("opens"))
        self.require(isinstance(row.get("opens"),dict),where+".opens","承接点使用字典。")
        takes=items(row.get("takes"))
        self.require(isinstance(row.get("takes"),list) and all(isinstance(k,str) for k in takes),where+".takes","列出本节点接住的上游承接点。")
        for key,val in opens.items():
            point=record(val)
            self.require(name(key) and text(point.get("need")),where+".opens","承接点需有编号和听众尚待回答的问题。")
            term_ids=items(point.get("nouns"))
            self.require(term_ids and all(name(n) and n in self.nouns for n in term_ids),where+".opens",
                         "承接对象必须来自名词库。")
        from discourse_labels import echo_goal
        self.require(not echo_goal(row.get("goal"),[record(v).get("need") for v in opens.values()]),where+".goal","目标须写本项要建立的判断，承接点写仍待解决的问题。")
        if level=="clause":
            self.require(bool(positions),where+".position","独立分句也填写 self 的逻辑位置。")
            screen=self.clause(row,where)
            self.tasks.append({"id":where,"kind":"分句","goal":row.get("goal"),"text":screen,"mode":row.get("mode"),
                               "tokens":list(spans(row.get("tokens"),self.lexicon)),"evidence":refs})
            return screen
        child_key,next_level=("components","component") if level=="page" else ("clauses","clause")
        children=self.group(row,child_key,next_level,"page" if level=="page" else "paragraph",where)
        if level=="page":
            from tree_visual import pictures
            start=len(self.tasks)
            pictures(row,where,self)
            self.fields(row,("title",),where)
            headers=items(row.get("headings"))
            self.require(isinstance(row.get("headings"),list) and all(text(x) for x in headers),where+".headings","大小标题须为屏显文字。")
            screen=" ".join(s for s in [row.get("title"),*headers,*children] if text(s))
            emphasis=row.get("emphasis",[])
            self.require(isinstance(emphasis,list) and all(text(x) and x in screen for x in emphasis),
                         where+".emphasis","加粗标红的短语应出现在本页屏显。")
            # Only audience-visible material, without goals, notes or review answers.
            visible={"title":row.get("title"),"headings":headers,"components":children,
                     "tables":[table for c in items(row.get("components")) for table in items(record(c).get("tables"))]}
            images=[(t["_image"],t["_sha256"]) for t in self.tasks[start:] if t.get("_image")]
            number=len(self.readbacks)+1
            self.readbacks.append({"id":f"readback.{number}","kind":"屏显复读","number":number,
                "pageType":row.get("pageType","body"),"screen":visible,"_images":images,
                "previous":self.readbacks[-1]["screen"] if self.readbacks else None})
            return screen
        ui=record(row.get("ui"))
        self.fields(ui,("kind",),".".join((where,"ui")))
        self.require(ui.get("kind") in ("正文","流程图","逻辑图","表格","论文图","目录","示意图","图片","要点"),where+".ui","填写受支持的组件类型。")
        from tree_visual import matrix
        peer_text,_=matrix(row,where+".parallel",self)
        labels=items(ui.get("labels"))
        self.require(isinstance(ui.get("labels"),list) and all(text(x) for x in labels),where+".ui.labels","填写实际显示的图签和节点名。")
        self.require(bool(labels or children or peer_text or name(ui.get("figure"))),where,"组件至少需要一个分句或屏显图签。")
        return " ".join(s for s in [*labels,*children,*peer_text] if text(s))

    def group(self,container,key,level,scope,where):
        nodes={}
        screens={}
        raw=container.get(key)
        siblings=items(raw)
        self.require(isinstance(raw,list) and (siblings or level=="clause"),f"{where}.{key}","缺少本层节点列表。")
        for i,node in enumerate(siblings,1):
            row=record(node)
            nid=row.get("id")
            if not self.require(name(nid) and nid not in nodes,f"{where}.{key}[{i}]","同层节点编号无效或重复。"):
                continue
            nodes[nid]=row
            screens[nid]=self.node(row,level,f"{where}.{nid}")
        from discourse_labels import echo_goal
        for group in items(container.get("diamonds")):
            for e in items(record(group).get("edges")):
                a=nodes.get(record(e).get("from"),{}); b=nodes.get(record(e).get("to"),{})
                q=record(record(a.get("opens")).get(record(e).get("point"))).get("need")
                if q:self.require(not echo_goal(b.get("goal"),[q]),where+"."+str(b.get("id"))+".goal","下游目标重复了上游的承接问题。")
        self.diamonds(container,scope,nodes,screens,where)
        return list(screens.values())

    def diamonds(self,container,scope,nodes,screens,where):
        participation={n:set() for n in nodes}
        connected=set()
        answers=set()
        issued=set()
        seen=set()
        used=set()
        raw=container.get("diamonds")
        self.require(isinstance(raw,list),where+".diamonds","填写本层菱形列表。")
        from hook_grounding import prefix_ids
        paths=[e for d in items(raw) for e in items(record(d).get("edges")) if isinstance(e,dict)
               and name(e.get("from")) and name(e.get("to")) and e["from"] in nodes and e["to"] in nodes]
        for d in items(raw):
            diamond=record(d)
            did=diamond.get("id")
            if not self.require(name(did) and did not in seen,where+".diamonds","菱形编号无效或重复。"):
                continue
            seen.add(did)
            loc=f"{where}.{did}"
            pattern=diamond.get("pattern")
            rule=PATTERNS[scope].get(pattern) if isinstance(pattern,str) else None
            members=items(diamond.get("members"))
            if not self.require(rule and len(members)>=2 and
                                all(name(x) and x in nodes for x in members) and len(set(members))==len(members),
                                loc,"范式、成员或顺序不合法。"):
                continue
            actual_order=list(nodes)
            self.require(rule[1]=="roles" or members==sorted(members,key=actual_order.index),loc,"逻辑成员顺序与放映或阅读顺序不符。")
            roles=[]
            for nid in members:
                participation[nid].add(did)
                position=record(nodes[nid].get("position")).get(did)
                role=position.get("role") if isinstance(position,dict) else position
                roles.append(role if isinstance(role,str) else "")
                if scope=="deck" and role=="分":
                    label=record(position).get("label")
                    page=nodes[nid]
                    heads=[page.get("title"),*items(page.get("headings"))]
                    self.require(text(label) and any(text(h) and label in h for h in heads),
                                 f"{where}.{nid}.position.{did}","分要点名称必须直接出现在大标题或小标题中。")
            role_path="".join("/"+r for r in roles)
            modern=CANVAS_RULES.get(pattern)
            if modern and re.fullmatch(role_regex(modern[0]),role_path) and not re.fullmatch(role_regex(rule[0]),role_path):
                rule=modern
            if pattern in ("总分","分总","总分总"):
                self.require(sum(r in ("分","分项","分项依据") for r in roles)>=2,loc,"总分或归纳须有至少两个分项。")
            if pattern=="对比" and "对比方向" in roles:
                self.require(roles.count("对比方向")>=2,loc,"对比须含至少两个对比方向。")
            if rule[1]=="roles":
                from meeting_patterns import dependencies
                try:
                    declared=[(e.get("from"),e.get("to")) for e in items(diamond.get("edges")) if isinstance(e,dict) and name(e.get("from")) and name(e.get("to"))]
                    expected=dependencies(pattern,members,roles,declared)
                    if pattern in ("实验解释","图表解释"):
                        from meeting_patterns import experiment_evidence
                        experiment_evidence([{"node":m,"role":r} for m,r in zip(members,roles)],nodes,lambda n:screens[n["id"]])
                except ValueError as exc:
                    self.require(False,loc,str(exc))
                    continue
            else:
                self.require(re.fullmatch(role_regex(rule[0]),role_path),loc,
                             f"逻辑位置与范式不符：{' → '.join(roles)}。")
                expected=required_edges(members,rule[1],rule[2])
            # A peer group can declare membership without fabricating a causal chain.
            pure_peers=pattern=="并列" and diamond.get("edges")==[]
            if pure_peers:
                expected=set()
                connected.update((members[0],m) for m in members[1:])
            if pattern in ("对比","对比归结","并列"):
                axis=diamond.get("axis")
                self.require(text(axis) and (all(axis in screens[n] for n in members) or (pure_peers and axis in [container.get("title"),*items(container.get("headings")),*items(record(container.get("ui")).get("labels"))])),loc,
                             "各成员应显示相同的比较或分类维度。")
            self.tasks.append({"id":loc,"kind":"菱形范式","scope":scope,"pattern":pattern,"axis":diamond.get("axis"),
                               "members":[{"role":role,"screen":screens[nid]} for role,nid in zip(roles,members)],
                               "evidence":list(dict.fromkeys(
                                  x for n in members for x in items(nodes[n].get("evidence")) if name(x) and x in self.sources))})
            actual=set()
            raw_edges=diamond.get("edges")
            self.require(isinstance(raw_edges,list),loc+".edges","填写本范式的单向边。")
            for e in items(raw_edges):
                edge=record(e)
                a,b,kind=(edge.get(x) for x in ("from","to","type"))
                if not self.require(name(a) and name(b) and a in nodes and b in nodes and text(kind),loc,
                                    "边端点或逻辑类型无效。"):
                    continue
                entry=(a,b,kind)
                self.require(entry not in actual and (a,b) not in used,loc,f"重复边 {a} → {b}。")
                actual.add(entry);used.add((a,b))
                if entry in expected:
                    connected.add((a,b))
                    key=edge.get("point")
                    if self.edge(nodes,screens,edge,a,b,kind,loc,key,prefix_ids(nodes,paths,a)):
                        answers.add((b,f"{a}.{key}"));issued.add((a,key))
            if missing:=expected-actual:
                self.require(False,loc,"缺边 " + "、".join(f"{a} → {b}（{k}）" for a,b,k in sorted(missing))+"。")
            if extra:=actual-expected:
                self.require(False,loc,"多余或反向边 " + "、".join(f"{a} → {b}（{k}）" for a,b,k in sorted(extra))+"。")
        if container.get("contextInput") is not None or self.plan.get("requireInputs"):
            from scope_inputs import checked_inputs
            try:
                entries=checked_inputs(screens,paths,container.get("contextInput"),where)
                for e in entries:
                    self.tasks.append({"id":f"{where}.{e['id']}","kind":"上位问题入边",
                        "open":e["hook"],"reason":e["reason"],"answer":e["answerQuote"],
                        "target":screens[e["to"]],"evidence":[]})
            except ValueError as exc:
                self.require(False,where,str(exc))
        elif nodes:
            reached={next(iter(nodes))}
            for _ in nodes:
                for a,b in connected:
                    if a in reached or b in reached:
                        reached.update((a,b))
            for orphan in nodes.keys()-reached:
                self.require(False,f"{where}.{orphan}","节点未连接到本层论证。")
        for nid,node in nodes.items():
            loc=f"{where}.{nid}"
            positions=record(node.get("position"))
            self.require(set(positions)-{"self"}==participation[nid] and ("self" not in positions or not participation[nid]),
                         loc,"声明的位置与参加的菱形不一致。")
            self.require(all((nid,k) in issued for k in record(node.get("opens"))),loc,"存在未在边上使用的承接点。")
            self.require(all(isinstance(x,str) and (nid,x) in answers for x in items(node.get("takes"))),loc,
                         "存在没有对应入边的回应。")

    def edge(self,nodes,screens,row,a,b,kind,loc,key,prefix):
        info=record(nodes[a].get("opens"))
        if not self.require(name(key) and key in info,loc,f"{a} → {b} 缺少来源节点的承接点。"):
            return False
        point=record(info[key])
        reply=f"{a}.{key}"
        self.require(reply in items(nodes[b].get("takes")),loc,f"{b} 未声明接住 {reply}。")
        witness=row.get("answer")
        self.require(text(witness) and witness in screens[b],loc,
                     f"{a} → {b} 的回答短句没有出现在目标节点的屏显中。")
        from hook_grounding import forward_terms
        question=point.get("need") if isinstance(point.get("need"),str) else ""
        available=[screens[n] for n in prefix]
        self.require(b not in prefix,loc,f"{a} → {b} 形成循环，承接问题使用了后文。")
        late=forward_terms(question," ".join(available)," ".join(screens[n] for n in nodes if n not in prefix),
                           [record(term).get("word") for term in self.nouns.values()])
        self.require(not late,loc,f"{a} → {b} 的承接问题提前使用尚未引入的词：{'、'.join(late)}。")
        self.tasks.append({"id":f"{loc}.{a}-{b}.prefix","kind":"前缀提问","prefix":available,"open":question})
        noun_keys=[n for n in items(point.get("nouns")) if name(n) and n in self.nouns]
        for nid in noun_keys:
            word=record(self.nouns[nid]).get("word")
            self.require(text(word) and word in screens[a] and word in screens[b],loc,
                         f"{a} → {b} 需要在两端看到承接对象「{word}」。")
        self.tasks.append({"id":f"{loc}.{a}-{b}","kind":"逻辑边","relation":kind,
                           "from":screens[a],"to":screens[b],"open":point.get("need"),"answer":witness,"goal":nodes[b].get("goal"),
                           "evidence":[i for i in dict.fromkeys(x for n in (a,b) for x in items(nodes[n].get("evidence")) if name(x)) if i in self.sources]})
        return True

    def run(self,stage="content"):
        self.source_check()
        self.answers()
        if stage=="content":
            from outline_delivery import full_issues
            if self.plan.get("documentScope")=="full" and isinstance(record(self.plan.get("deck")).get("pages"),list):
                from question_order import review_order
                for msg in review_order(self.plan,questionnaire()[1],self.lexicon,self.tasks):
                    self.require(False,"deck.pages",msg)
            for msg in full_issues(self.plan):self.require(False,"deck.pages",msg)
            self.group(record(self.plan.get("deck")),"pages","page","deck","deck")
            if not self.issues:
                self.tasks.extend(self.readbacks)
        return {"ok":not self.issues,"errors":self.issues}
