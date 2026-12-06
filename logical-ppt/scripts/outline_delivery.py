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

def manifest(plan, asset_base=None):
    lex=plan.get("lexicon",{})
    from canvas_model import compile_model
    model=compile_model(plan)
    result={"schema":"logicalPPT.outline/2","pages":[],"drawRelations":[],
            "logicScopes":["页间","页内组件","段落及关键分句"],"logic":model["levels"],
            "sourceAssets":lex.get("figures",{}),"sources":plan.get("paper",{}).get("sources",{}),
            "production":{"mayAdd":["页码","角标","来源行","页眉页脚","阅读导航"]}}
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
            "section":p.get("section"),"components":[],"figures":page_assets(p,lex.get("figures",{}),lambda c:text_of(c,lex)),
            "emphasis":p.get("emphasis",[]),"speakerNotes":p.get("speech","")}
        for c in p.get("components",[]):
            row["components"].append({"id":c["id"],"presents":c.get("presents",[]),"uses":c.get("uses",[]),"kind":c.get("ui",{}).get("kind"),"title":c.get("title",""),
                "labels":c.get("ui",{}).get("labels",[]),"clauses":[{"id":s["id"],"text":text_of(s,lex)} for s in c.get("clauses",[])],
                "table":c.get("tables",[]),"parallel":c.get("parallel",{})})
            draws(c,pid+"/"+c["id"],pid)
        draws(p,pid,pid)
        result["pages"].append(row)
    return result
