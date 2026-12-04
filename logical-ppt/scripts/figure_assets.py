"""Page-level figure occurrences and directed region-to-component links."""
import re

def asset_hosts(page):
    for item in page.get("figureAssets",[]):
        if not isinstance(item,dict) or not isinstance(item.get("figure"),str):
            raise ValueError("figureAssets的每项须指定图库编号。")
        fid=item["figure"]
        bindings=item.get("bindings",[])
        if not isinstance(bindings,list) or any(not isinstance(link,dict) for link in bindings):
            raise ValueError(f"{fid}的bindings须为区域链接列表。")
        yield {"id":"figure:"+fid,"standalone":True,"ui":{"kind":"论文图","figure":fid,
               "bindings":[{**link,"figure":fid} for link in bindings]}}

def page_assets(page, figures, render):
    components=page.get("components",[])
    owners={}
    for host in [*components,*asset_hosts(page)]:
        ui=host.get("ui",{})
        keys=[*host.get("figures",[]),ui.get("figure"),*(m.get("figure") for m in host.get("parallel",{}).get("members",[]))]
        for fid in dict.fromkeys(k for k in keys if k):
            owners.setdefault(fid,[]).append(host)
    result=[]
    for fid,hosts in owners.items():
        fig=figures.get(fid,{})
        regions=[]
        for number,(part_id,part) in enumerate(fig.get("parts",{}).items(),1):
            links=[*part.get("links",[]),*(link for host in hosts for link in host.get("ui",{}).get("bindings",[])
                    if link.get("part")==part_id and link.get("figure")==fid)]
            targets=[]
            for link in links:
                quote=link.get("quote","")
                if not quote:continue
                eligible=[]
                for c in components:
                    if link.get("component") and link["component"]!=c["id"]:continue
                    rows=c.get("clauses",[])
                    if link.get("shape") is not None:
                        matches=[s for s in rows if re.search(r"形状"+re.escape(str(link["shape"]))+r"(?:\D|$)",str(s.get("origin",""))) or
                                 any(re.search(r"形状"+re.escape(str(link["shape"]))+r"(?:\D|$)",str(o.get("origin",""))) for o in s.get("sourceClauses",[]))]
                        if not matches:continue
                        rows=matches
                    text="".join(render(s) for s in rows)
                    ui=c.get("ui",{})
                    candidates=[text,*ui.get("labels",[]),*(v for m in c.get("parallel",{}).get("members",[]) for v in m.get("values",{}).values())]
                    if any(quote in val for val in candidates if isinstance(val,str)):
                        eligible.append(c["id"])
                if len(eligible)==1:
                    target={"component":eligible[0],"quote":quote}
                    if target not in targets:targets.append(target)
            regions.append({"id":part_id,"number":number,"label":part.get("label",part_id),"box":part.get("box"),"sourceConnections":part.get("sourceConnections",[]),"members":part.get("members",[]),"shapeLabels":part.get("shapeLabels",[]),"targets":targets,
                            "status":part.get("status") or ("对应" if targets else "未绑定"),"reason":part.get("reason","")})
        result.append({"id":fid,"kind":fig.get("kind","图片"),"creator":fig.get("creator",""),"title":fig.get("word") or fig.get("purpose") or fid,"source":fig.get("locator",""),
                       "file":fig.get("file",""),"sha256":fig.get("sha256",""),
                       "regions":regions})
    return result


def detach_legacy_pictures(levels, asset_pages):
    """Images live in the page asset gallery. Preserve legacy picture-to-text inputs as references."""
    for pid,assets in asset_pages.items():
        if not assets:
            continue
        page=levels["page:"+pid]
        for asset in assets:
            for region in asset["regions"]:
                for target in region["targets"]:
                    dest=next((n for n in page["nodes"] if n["id"]==target["component"]),None)
                    if dest is not None:
                        dest.setdefault("figureInputs",[]).append({"asset":asset["id"],"region":region["id"],"number":region["number"],"label":region["label"],"quote":target["quote"]})
        for comp in page["nodes"]:
            key=comp["links"]["children"]
            layer=levels.get(key,{})
            removed={n["id"] for n in layer.get("nodes",[]) if n.get("figure")}
            if not removed:
                continue
            layer["nodes"]=[n for n in layer["nodes"] if n["id"] not in removed]
            filtered=[e for e in layer["edges"] if e["from"] in removed or e["to"] in removed]
            layer["edges"]=[e for e in layer["edges"] if e not in filtered]
            layer["contextEdges"]=[e for e in layer.get("contextEdges",[]) if e["to"] not in removed]
            layer["diamonds"]=[d for d in layer["diamonds"] if not any(b["node"] in removed for b in d["bindings"])]
            diamonds={d["id"] for d in layer["diamonds"]}
            for n in layer["nodes"]:
                n["memberships"]=[m for m in n["memberships"] if m["diamond"] in diamonds]
                n["links"]["incoming"]=[a for a in n["links"]["incoming"] if a["node"] not in removed]
                n["links"]["outgoing"]=[a for a in n["links"]["outgoing"] if a["node"] not in removed]
                for edge in filtered:
                    if edge["from"] in removed and edge["to"]==n["id"]:
                        n.setdefault("assetEvidence",[]).append({"asset":edge["from"],"reason":edge["reason"]})
                        n["links"]["incoming"].append({"kind":"独立图片素材","node":edge["from"],"reason":edge["reason"]})
