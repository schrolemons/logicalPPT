"""Freeze slide content separately from the subset of relations drawn on a slide."""
from canvas_model import text_of
from figure_assets import page_assets

def full_issues(plan, delivery=False):
    if not delivery and plan.get("documentScope")!="full":
        return []
    pages=plan.get("deck",{}).get("pages",[])
    if not isinstance(pages,list) or any(not isinstance(p,dict) for p in pages):
        return ["页清单格式错误。"]
    errors=[]
    if not pages or pages[0].get("pageType")!="cover":
        errors.append("第一张应登记为cover并填写首页内容。")
    if not any(p.get("pageType")=="agenda" and p.get("components") for p in pages[1:]):
        errors.append("全篇大纲须有agenda总目录及其屏显条目。")
    if not pages or pages[-1].get("pageType")!="conclusion":
        errors.append("最后一张应登记为conclusion并填写全篇结论。")
    return errors

PRODUCTION_RULES=(
    "以用户选定的版本、模板和本次批注为准。保留有意义的多级标题，导航用短名，检查目录、节号与底栏。",
    "按页间、组件间、关键分句逐一核对目的、承接与证据。合句后逐项核实推论，按原文核对并列范围。发现缺项、矛盾或无据推论时先回查底稿，修正并复核后再制作。审稿字段不上屏。",
    "一页一个重点，应用默认一页一个项目。只放必要信息，同一判断尽量用一句话说清。逐句连读，补回无法从上下文确定的主语、动作、对象或条件。若合并后指代不清，按语义分句。不要按底稿分句拆框或重复图表。已定稿文字原样保留。",
    "浅底少色，主图清晰，图片用淡边框。连续两阶段的图等大紧邻。并行同层，依赖分层，图文用同一例子。",
    "关键字段在原句或单元格内加粗。红色突出判断条件和变化，蓝色突出对象与基准，黑色用于正文，灰色用于辅助信息。保留否定、方向、符号和单位。原图图例与用户指定配色优先。",
    "来源在页底，项目综述的星数或具体榜单名次紧跟来源。目录和通用定义页不加无关热度。",
    "交付前由模型遮住备注逐页看最终渲染，复述判断并定位证据，检查翻页、字号、拥挤、遮挡和裁剪。对照原文与批注修正，重新渲染复看受影响页。",
)

def manifest(plan, asset_base=None):
    lex=plan.get("lexicon",{})
    from canvas_model import compile_model
    model=compile_model(plan)
    result={"schema":"logicalPPT.outline/2","pages":[],"drawRelations":[],
            "logicScopes":["页间","页内组件","段落及关键分句"],"logic":model["levels"],
            "sourceAssets":lex.get("figures",{}),"sources":plan.get("paper",{}).get("sources",{}),
            "production":{"instructions":list(PRODUCTION_RULES),"requiresRenderedReview":True,"mayAdd":["页码","角标","来源行","页眉页脚","阅读导航"]}}
    if asset_base is not None:
        result["assetBase"]=str(asset_base.resolve())
    pages=plan["deck"]["pages"]
    def draws(group,scope,pid):
        for d in group.get("diamonds",[]):
            if d.get("draw") is True:
                result["drawRelations"].append({"page":pid,"scope":scope,"relation":d["id"],"pattern":d["pattern"],
                    "members":d["members"],"axis":d.get("axis",""),"edges":d["edges"]})
    for p in pages:
        pid=p["id"];row={"id":pid,"pageType":p.get("pageType","body"),"title":p["title"],"headings":p.get("headings",[]),
            "section":p.get("section"),"source_refs":p.get("evidence",[]),"components":[],"figures":page_assets(p,lex.get("figures",{}),lambda c:text_of(c,lex)),
            "emphasis":p.get("emphasis",[]),"speakerNotes":p.get("speech","")}
        for key in ("layout","visual","blueEmphasis"):
            if p.get(key):
                row[key]=p[key]
        for c in p.get("components",[]):
            row["components"].append({"id":c["id"],"source_refs":c.get("evidence",[]),"presents":c.get("presents",[]),"uses":c.get("uses",[]),"kind":c.get("ui",{}).get("kind"),"title":c.get("title",""),
                "labels":c.get("ui",{}).get("labels",[]),"clauses":[{"id":s["id"],"text":text_of(s,lex),"source_refs":s.get("evidence",[])} for s in c.get("clauses",[])],
                "table":c.get("tables",[]),"parallel":c.get("parallel",{})})
            draws(c,pid+"/"+c["id"],pid)
        draws(p,pid,pid)
        result["pages"].append(row)
    return result
