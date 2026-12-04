"""Export clause constituents separately from the discourse roles of a clause."""
import re

# Only assign automatic syntactic roles where the author declared an unambiguous grammar.
SLOTS = {("动作","n v n"):("主语","谓语","宾语"),("变换","n v n"):("输入","动作","输出"),
         ("定义","n v n"):("被定义项","定义关系","含义"),("状态","n v"):("对象","状态")}
ROLES = {"主语","谓语","宾语","对象","动作","条件","范围","结果","依据","数值","补语","比较对象","输入","输出","含义","被定义项","定义关系","承前主语","修饰语"}

def structure(clause, lex, annotation=None):
    tokens=[]
    for atom in clause.get("tokens",[]):
        if isinstance(atom,str):
            tokens.append({"text":atom,"pos":"原文"})
            continue
        if not isinstance(atom,dict) or len(atom)!=1:
            raise ValueError(f"{clause.get('id','分句')}含无效词元。")
        pos,ident=next(iter(atom.items()))
        bank=lex.get({"n":"nouns","v":"verbs"}.get(pos,""),{})
        if ident not in bank:
            raise ValueError(f"{clause.get('id','分句')}的词元{ident}未登记。")
        entry=bank[ident];tokens.append({"text":entry["word"],"pos":pos,"id":ident,**({"class":entry.get("type","")} if pos=="v" else {})})
    text="".join(t["text"] for t in tokens)
    grammar=clause.get("grammar","")
    seq=" ".join(t["pos"] for t in tokens if t["pos"] in ("n","v"))
    if clause.get("text") and text!=clause["text"]:
        raise ValueError(f"{clause['id']}的词段不能还原屏显原句。")
    item={"tokens":tokens,"sequence":seq,"grammar":grammar,"constituents":[]}
    if annotation:
        offset=0
        for role,span in annotation:
            if role not in ROLES or not isinstance(span,str) or not span:
                raise ValueError(f"{clause['id']}的句法成分无效：{role}。")
            start=text.find(span,offset)
            if start<0:
                raise ValueError(f"{clause['id']}无法按原文顺序定位“{span}”。")
            item["constituents"].append({"role":role,"text":span,"start":start,"end":start+len(span)})
            offset=start+len(span)
    elif (grammar,seq) in SLOTS:
        item["constituents"]=[{"role":role,"text":token["text"]} for role,token in zip(SLOTS[(grammar,seq)],(x for x in tokens if x.get("id")))]
    elif seq=="n v n" and not any(t["pos"]=="原文" and t["text"].strip(" ，。；！？、,.!?;") for t in tokens):
        item["constituents"]=[{"role":r,"text":t["text"]} for r,t in zip(("主语","谓语","宾语"),(t for t in tokens if t.get("id")))]
    elif re.fullmatch(r"[^，。；=]+=[^，。；=]+",text) and re.search(r"[A-Za-zθλ]",text):
        left,right=text.split("=",1)
        item["constituents"]=[{"role":"等式左项","text":left.strip()},{"role":"等式右项","text":right.strip()}]
    if clause.get("cell"):
        item["cell"]=clause["cell"]
    item["form"]=("句法成分" if item["constituents"] else "表格单元" if item.get("cell") else
                  "词段结构" if seq else "原文片段")
    if item["form"]=="原文片段":
        if re.fullmatch(r"第\d+([–－~—-]\d+)?页",text):
            item["form"]="目录页码"
        elif re.fullmatch(r"[sa][̂ₜ]?t([+]\d+)?",text):
            item["form"]="公式符号"
        elif clause.get("role")=="要点名" or clause.get("title")==text:
            item["form"]="要点标题"
    return item
