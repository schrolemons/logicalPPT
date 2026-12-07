"""Check a compact paper-talk storyboard and write a faithful production brief."""
import argparse
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from provenance import sentences
from sentence_patterns import PATTERNS
from transition_screen import norm

BACKGROUND, PROBLEM, RELATED, METHOD, EXPERIMENT = (
    "背景", "问题及其重要性", "已有工作的缺陷", "思路、挑战与解法", "对比基线与实验结果"
)
SECTIONS = ("前置知识", BACKGROUND, PROBLEM, RELATED, METHOD, EXPERIMENT, "收尾")
PAGE_ORDER = ("封面", "总览", "基础知识目录", "前置知识", "论文精读目录", *SECTIONS[1:])
KINDS = dict(zip(("动作","交接","变换","对比","条件","定义","证据"), PATTERNS.values()))
RELATIONS = {
    "句间": ("并列", "对比", "推演", "总分", "分总"),
    "组件间": ("并列", "对比", "推演", "总分", "分总", "交接", "支撑"),
    "页间": ("并列", "对比", "推演", "总分", "分总", "设问作答", "定位"),
}
SLOTS = {
    "并列": ("前项", "后项", "共同维度"),
    "对比": ("前项", "后项", "共同维度"),
    "推演": ("前操作", "后操作", "交出"),
    "交接": ("前操作", "后操作", "交出"),
    "总分": ("整体", "子项"),
    "分总": ("子项", "整体"),
    "支撑": ("依据项", "判断", "对象"),
    "设问作答": ("问题对象", "回答要点", "问题对象"),
    "定位": ("对应名称", "对应名称"),
}
PIPE = re.compile(r"[｜|]")
PLACEHOLDERS = {"待填","待定","todo","tbd","xxx","...", "…", "......"}
def blank(*labels):
    return dict.fromkeys(labels, "")

def template():
    return {
        "资料收集": {"原论文PDF":"", "用户要求":[], "基础知识来源":[], "AI补充":[]},
        "论文解构": {
            "前置知识":[blank("概念","用途","依据")],
            BACKGROUND:blank("大背景","实际任务","必要性","宏观思路","依据"),
            PROBLEM:blank("大领域存在的问题","本文要解决的问题","重要性","依据"),
            RELATED:{
                "路线":[blank("路线名","如何实现","哪些本领域内存在的问题","哪里受限","依据")],
                "什么样的改变":"",
            },
            METHOD:{
                **blank("总体文字版思路","核心创新或算法","依据"),
                "哪些技术挑战":[blank("编号","困难","为什么难","屏显短语")],
                "系统中的关键组件":[{**blank("组件名","怎样解决","依据"), "挑战编号":[]}],
            },
            EXPERIMENT:{
                "对比基线":[blank("名称","如何实现","依据")],
                "实验环境":"",
                "实验":[blank("名称","逻辑上分析出要做什么实验","结果","含义","依据")],
            },
            "收尾":blank("思路","实验结果","局限性和未来方向","个人思考","依据"),
        },
        "PPT排布": {"最小满足词库":{"词元":{}, "图片":{}}, "句子逻辑范式":[], "页":[], "页间":[]},
    }

def filled(x):
    return isinstance(x, str) and bool(x.strip()) and x.strip().lower() not in PLACEHOLDERS

def visible(text, part):
    return filled(part) and norm(part) in norm(text)

class Audit:
    def __init__(self):
        self.errors = []

    def need(self, condition, loc, hint):
        if not condition:
            self.errors.append(f"{loc}  {hint}")
        return bool(condition)

    def obj(self, value, loc):
        return value if self.need(isinstance(value, dict), loc, "填写一个对象。") else {}

    def items(self, value, loc, required=True):
        if not self.need(isinstance(value,list) and (bool(value) or not required), loc, "填写列表。必填列表至少一项。"):
            return []
        return value

    def records(self, obj, key, loc, required=True):
        return [self.obj(row, f"{loc}.{key}[{i}]") for i,row in enumerate(self.items(obj.get(key), f"{loc}.{key}", required), 1)]

    def fields(self,row,keys,loc):
        for key in keys:
            self.need(filled(row.get(key)), f"{loc}.{key}", "必填。")

    def put(self, table, key, text, loc):
        if self.need(filled(key) and key not in table,loc,"编号须非空且在同层内唯一。"):
            table[key] = text

    def decomposition(self, root, base):
        collected = self.obj(root.get("资料收集"),"资料收集")
        self.fields(collected, ["原论文PDF"], "资料收集")
        if filled(collected.get("原论文PDF")):
            path = base / collected["原论文PDF"]
            try:
                with path.open("rb") as stream:
                    self.need(path.suffix.lower()==".pdf" and b"%PDF-" in stream.read(1024),
                              "资料收集.原论文PDF","填可读取的论文PDF文件路径。")
            except OSError:
                self.need(False,"资料收集.原论文PDF",f"无法读取 {path}。")
        for key in ("用户要求","AI补充"):
            for i,item in enumerate(self.items(collected.get(key),"资料收集."+key,False),1):
                self.need(filled(item),f"资料收集.{key}[{i}]","填写具体内容或使用空列表。")
        for i,record in enumerate(self.records(collected,"基础知识来源","资料收集",False),1):
            loc=f"资料收集.基础知识来源[{i}]"
            self.fields(record,("原句","链接","位置"),loc)
            try:
                url=urlsplit(record["链接"])
                valid=url.scheme in ("http","https") and bool(url.hostname)
            except (AttributeError,KeyError,TypeError,ValueError):
                valid=False
            self.need(valid,loc+".链接","填写可回查的原始出处链接。")

        review = self.obj(root.get("论文解构"),"论文解构")
        skeleton = template()["论文解构"]
        for i,row in enumerate(self.records(review,"前置知识","论文解构",False),1):
            self.fields(row,skeleton["前置知识"][0],f"前置知识[{i}]")
        for name in (BACKGROUND,PROBLEM,"收尾"):
            self.fields(self.obj(review.get(name),name),skeleton[name],name)
        related=self.obj(review.get(RELATED),RELATED)
        self.fields(related,("什么样的改变",),RELATED)
        for i,row in enumerate(self.records(related,"路线",RELATED),1):
            self.fields(row,skeleton[RELATED]["路线"][0],f"{RELATED}.路线[{i}]")
        method=self.obj(review.get(METHOD),METHOD)
        self.fields(method,("总体文字版思路","核心创新或算法","依据"),METHOD)
        challenges={}
        for i,row in enumerate(self.records(method,"哪些技术挑战",METHOD),1):
            loc=f"{METHOD}.哪些技术挑战[{i}]"
            self.fields(row,skeleton[METHOD]["哪些技术挑战"][0],loc)
            self.put(challenges,row.get("编号"),row.get("困难"),loc)
        covered=set()
        for i,row in enumerate(self.records(method,"系统中的关键组件",METHOD),1):
            loc=f"{METHOD}.系统中的关键组件[{i}]"
            self.fields(row,("组件名","怎样解决","依据"),loc)
            for key in self.items(row.get("挑战编号"),loc+".挑战编号"):
                if self.need(isinstance(key,str) and key in challenges,loc,f"挑战编号 {key!r} 未在挑战总览定义。"):
                    covered.add(key)
        for key in challenges.keys()-covered:
            self.need(False,METHOD,f"挑战 {key} 缺少对应解法。")
        exp=self.obj(review.get(EXPERIMENT),EXPERIMENT)
        self.fields(exp,("实验环境",),EXPERIMENT)
        for group in ("对比基线","实验"):
            for i,row in enumerate(self.records(exp,group,EXPERIMENT),1):
                self.fields(row,skeleton[EXPERIMENT][group][0],f"{EXPERIMENT}.{group}[{i}]")

    def related(self, container, level, units, vocab, loc):
        edges=set()
        for idx,row in enumerate(self.records(container,level,loc,False),1):
            where=f"{loc}.{level}[{idx}]"
            a,b,kind=(row.get(k) for k in ("从","到","关系"))
            if not self.need(isinstance(a,str) and isinstance(b,str) and a!=b and a in units and b in units,
                             where,"关系两端须引用本层不同的有效编号。"):
                continue
            if not self.need(isinstance(kind,str) and kind in RELATIONS[level],where,f"选择{level}支持的关系。"):
                continue
            edges.add((a,b))
            spec=SLOTS[kind]
            bindings=self.obj(row.get("词元"),where+".词元")
            if not self.need(set(bindings)==set(spec) and all(isinstance(k,str) and k in vocab for k in bindings.values()),
                             where,"绑定已有词元。角色为 " + "、".join(dict.fromkeys(spec)) + "。"):
                continue
            left,right=units[a],units[b]
            x,y=(vocab[bindings[k]] for k in spec[:2])
            self.need(visible(left,x) and visible(right,y),where,"两端屏显中无法定位所登记的对象或动作。")
            if spec[0]!=spec[1]:
                self.need(norm(x)!=norm(y),where,"前项和后项需要可区别。")
            if len(spec)==3:
                common=vocab[bindings[spec[2]]]
                self.need(visible(left,common) and visible(right,common),where,
                          f"两端须能定位共同维度、对象或交接物「{common}」。")
            if kind in ("总分","分总"):
                self.need(visible(right,x) if kind=="总分" else visible(left,y),where,
                          "细分项所在一端须点明所归属的整体。")
            reason=row.get("依据")
            self.need(filled(reason),where+".依据","简述关系为什么成立。")
            if filled(reason):
                rest=norm(reason)
                for phrase in (x,y):
                    rest=rest.replace(norm(phrase),"")
                self.need(any(c.isalnum() for c in rest),where+".依据","写出解释，不能只重复两端名称。")
            if level=="组件间":
                self.fields(row,("画法",),where)
        ids=list(units)
        if level in ("句间","页间"):
            for a,b in zip(ids,ids[1:]):
                self.need((a,b) in edges ,loc,
                          f"{level}缺少 {a} → {b} 的关系。")
        if level=="组件间" and ids:
            reached={ids[0]}
            for _ in ids:
                for a,b in edges:
                    if a in reached or b in reached:
                        reached.update((a,b))
            for name in set(ids)-reached:
                self.need(False,loc,f"组件 {name} 没有连到本页其他组件。")

    def paragraph(self, comp, terms, types, loc):
        units={}
        for i,row in enumerate(self.records(comp,"句子",loc),1):
            where=f"{loc}.句子[{i}]"
            self.fields(row,("编号","文本","范式"),where)
            line=row.get("文本","")
            if not filled(line):
                continue
            self.need(not PIPE.search(line),where,"用关系句或图表达，正文句中勿用竖线替代关系。")
            self.need(len(sentences(line))==1,where,"每条记录填写一个句子。")
            self.put(units,row.get("编号"),line,where)
            kind=row.get("范式")
            roles=KINDS.get(kind,()) if isinstance(kind,str) else ()
            parts=row.get("成分")
            if not self.need(bool(roles) and kind in types and isinstance(parts,list) and len(parts)==len(roles)
                             and all(isinstance(k,str) and k in terms for k in parts),where,
                             "选底稿采用的范式，按该范式登记完整词元。"):
                continue
            for role,part in zip(roles,parts):
                self.need(visible(line,terms[part]),where,f"{role}在本句缺少「{terms[part]}」。")
            if kind in ("动作","变换","交接"):
                remainder=line
                order=parts
                if kind=="交接":
                    layout={
                        "标准":(0,1,2,3),
                        "载荷在动作前":(0,2,1,3),
                        "接收方在动作前":(0,3,1,2),
                    }
                    sequence=row.get("语序","标准")
                    if not self.need(isinstance(sequence,str) and sequence in layout,where,"选择交接语序。"):
                        continue
                    order=[parts[k] for k in layout[sequence]]
                for part in order:
                    a,hit,remainder=remainder.partition(terms[part])
                    if not self.need(bool(hit),where,"句子成分顺序与范式不符，核对动作方向。"):
                        break
        self.related(comp,"句间",units,terms,loc)
        return " ".join(units.values())

    def layout(self,root):
        pack=self.obj(root.get("PPT排布"),"PPT排布")
        bank=self.obj(pack.get("最小满足词库"),"最小满足词库")
        raw=self.obj(bank.get("词元"),"最小满足词库.词元")
        terms={k:v for k,v in raw.items() if filled(k) and filled(v)}
        self.need(bool(terms) and len(terms)==len(raw),"最小满足词库.词元","用短ID登记论文中的对象、动作、条件或指标。")
        images=self.obj(bank.get("图片"),"最小满足词库.图片")
        used_images=set()
        for key,val in images.items():
            self.fields(self.obj(val,key),("依据","取图范围"),f"最小满足词库.图片.{key}")
        raw_types=self.items(pack.get("句子逻辑范式"),"句子逻辑范式")
        types={k for k in raw_types if isinstance(k,str) and k in KINDS}
        self.need(len(types)==len(raw_types),"句子逻辑范式","填写唯一的预设范式名称。")
        pages={}
        registered=[]
        screens_by_section={}
        for i,page in enumerate(self.records(pack,"页","PPT排布"),1):
            loc=f"第{i}页"
            self.fields(page,("编号","栏目","标题","作用","依据","口播"),loc)
            if "小标题" in page:
                self.need(isinstance(page["小标题"],str),loc,"小标题须为文本。")
            cat=page.get("栏目")
            if self.need(cat in PAGE_ORDER,loc,"填写有效栏目。"):
                registered.append(cat)
            comp_map={}
            for j,comp in enumerate(self.records(page,"组件",loc),1):
                where=f"{loc}.组件[{j}]"
                t=comp.get("类型")
                if t=="段落":
                    body=self.paragraph(comp,terms,types,where)
                else:
                    self.need(t in ("原图","流程图","逻辑图","表","示意图","导航","图形"),where,"选择录入卡列出的组件类型。")
                    self.fields(comp,("屏显",),where)
                    body=comp.get("屏显","")
                    if t in ("流程图","逻辑图","表","示意图"):
                        self.fields(comp,("画法",),where)
                    if t=="原图":
                        ref=comp.get("图片编号")
                        if self.need(isinstance(ref,str) and ref in images,where,"填写已登记的论文图片编号。"):
                            used_images.add(ref)
                self.put(comp_map,comp.get("编号"),body if isinstance(body,str) else "",where)
            self.related(page,"组件间",comp_map,terms,loc)
            screen=" ".join(str(page.get(k,"")) for k in ("标题","小标题"))+" "+" ".join(comp_map.values())
            for cue in self.items(page.get("红色重点",[]),loc+".红色重点",False):
                self.need(visible(screen,cue),loc,"标红内容须定位到屏显原字句。")
            self.put(pages,page.get("编号"),screen,loc)
            if cat in PAGE_ORDER:
                screens_by_section.setdefault(cat,[]).append(screen)
        positions=[PAGE_ORDER.index(c) for c in registered]
        self.need(positions==sorted(positions),"PPT排布.页","按基础知识、五问、收尾组织。")
        if images:
            self.need(bool(used_images),"PPT排布.页","已登记论文图时，安排适合说明主张的原图。")
        required=(*SECTIONS,"总览")
        for cat in required:
            self.need(cat in registered,"PPT排布.页",f"缺少「{cat}」的展示位置。")
        duplicates=Counter(registered)
        for cat in ("封面","总览","基础知识目录","论文精读目录","收尾"):
            self.need(duplicates[cat]<=1,"PPT排布.页",f"「{cat}」只需要出现一次。")
        self.related(pack,"页间",pages,terms,"PPT排布")
        self.screen_coverage(root, screens_by_section)

    def screen_coverage(self, root, screens):
        review=self.obj(root.get("论文解构"),"论文解构")
        specs=(
            (METHOD, "哪些技术挑战", "屏显短语"),
            (METHOD, "系统中的关键组件", "组件名"),
            (EXPERIMENT, "实验", "名称"),
        )
        for section, group, key in specs:
            part=self.obj(review.get(section),section)
            for row in self.records(part,group,section):
                phrase=row.get(key)
                if filled(phrase):
                    self.need(any(visible(page,phrase) for page in screens.get(section,[])),
                              section, f"解构稿的「{phrase}」没有在对应章节找到屏显位置。")

def brief(root):
    pack=root["PPT排布"]
    review=root["论文解构"]
    source_images=pack["最小满足词库"]["图片"]
    content=["# 逐页制作稿",
             "正文围绕问题、解法和局限。用ACAD_humanlikePPT排版。新制元素禁用绿色，红色重点用粗体；论文原图保留原始配色。",
             "用户要求和论文观点同级，外部基础知识其次，AI推断单列。作者局限与未来方向见结尾。",
             "原论文PDF　"+root["资料收集"]["原论文PDF"]]
    for rule in root["资料收集"]["用户要求"]:
        content.append("用户要求　"+rule)
    for page in pack["页"]:
        content.extend(["",f"## {page['编号']}　{page['标题']}",f"{page['栏目']}　{page['作用']}"])
        if page.get("小标题"):
            content.append("定位小标题　"+page["小标题"])
        for comp in page["组件"]:
            text = " ".join(s["文本"] for s in comp["句子"]) if comp["类型"]=="段落" else comp["屏显"]
            content.append(f"- {comp['编号']}　{comp['类型']}　{text}")
            if comp.get("画法"):
                content.append("  画法　"+comp["画法"])
            if comp["类型"]=="原图":
                img=source_images[comp["图片编号"]]
                content.append(f"  原图 {img['依据']}　{img['取图范围']}")
        for edge in page.get("组件间",[]):
            content.append(f"- {edge['从']} → {edge['到']}　{edge['关系']}　{edge['画法']}")
        if page.get("红色重点"):
            content.append("红色粗体　"+"、".join(page["红色重点"]))
        for edge in pack["页间"]:
            if edge["到"]==page["编号"]:
                content.append(f"承接 {edge['从']}　{edge['关系']}　{edge['依据']}")
        content.extend(["来源　"+page["依据"],"口播　"+page["口播"]])
        if page["栏目"]=="收尾":
            content.append("讲者个人思考　"+review["收尾"]["个人思考"])
    return "\n".join(content)+"\n"

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    sub=ap.add_subparsers(dest="command",required=True)
    init=sub.add_parser("init")
    init.add_argument("draft",type=Path)
    check=sub.add_parser("check")
    check.add_argument("draft",type=Path)
    check.add_argument("--stage",choices=("解构","排布"),default="排布")
    handoff=sub.add_parser("handoff")
    handoff.add_argument("draft",type=Path)
    handoff.add_argument("output",type=Path)
    args=ap.parse_args()
    try:
        if args.command=="init":
            with args.draft.open("x",encoding="utf8") as output:
                json.dump(template(),output,ensure_ascii=False,indent=2)
                output.write("\n")
            return 0
        audit=Audit()
        root=audit.obj(json.loads(args.draft.read_text("utf-8-sig")),"底稿")
        audit.decomposition(root,args.draft.parent)
        if args.command=="handoff" or args.stage=="排布":
            audit.layout(root)
        if audit.errors:
            print("\n".join(audit.errors))
            return 1
        if args.command=="handoff":
            with args.output.open("x",encoding="utf8") as output:
                output.write(brief(root))
        print("字段与结构通过。请对照论文复核关系语义和图表口径。")
        return 0
    except (OSError,ValueError) as exc:
        print(f"底稿或输出无法处理：{exc}")
        return 2

if __name__=="__main__":
    raise SystemExit(main())
