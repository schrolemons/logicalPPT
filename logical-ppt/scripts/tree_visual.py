"""Validate logical peers and figure-part explanations independently of their layout."""
from hashlib import sha256
import math

from tree_check import items, name, record, surface, text

def matrix(comp, where, check):
    if "parallel" not in comp:
        return [], []
    parallel = record(comp["parallel"])
    axis, columns, members = parallel.get("axis"), items(parallel.get("columns")), items(parallel.get("members"))
    check.require(text(axis) and len(members)>=2, where, "并列组须有共同比较维度和至少两个成员。")
    check.require(isinstance(parallel.get("columns",[]),list) and all(text(c) for c in columns) and len(columns)==len(set(c for c in columns if isinstance(c,str))),
                  where, "比较列须有不重复的名称。")
    screens, ids, figures = [], set(), []
    for m in members:
        m=record(m)
        valid=name(m.get("id")) and m["id"] not in ids and text(m.get("label"))
        if not check.require(valid,where,"并列成员须有独立编号和可见名称。"):
            continue
        ids.add(m["id"])
        vals=record(m.get("values"))
        check.require(set(vals)=={c for c in columns if isinstance(c,str)} and all(text(v) for v in vals.values()),
                      where+"."+m["id"],"各成员必须回答相同的列；不适用时写明原因。")
        screens.append(" ".join([m["label"],*(str(vals.get(c,"")) for c in columns if isinstance(c,str))]))
        if "figure" in m:
            figures.append(m["figure"])
    group={"id":where,"kind":"并列成员","axis":axis,"columns":columns,"parentGoal":comp.get("goal"),
           "members":screens,"evidence":items(comp.get("evidence"))}
    check.tasks.append(group)
    check.branch_review(group,parallel,comp)
    return [x for x in [axis,*columns,*screens] if text(x)], figures

def rect_ok(box):
    if not isinstance(box,list) or len(box)!=4 or not all(type(n) in (int,float) and math.isfinite(n) for n in box):
        return False
    x,y,w,h=box
    return min(x,y)>=0 and min(w,h)>0 and x+w<=1.000001 and y+h<=1.000001

def occurrences(comp):
    ui=record(comp.get("ui"))
    return [ui["figure"]] if "figure" in ui else []

def pictures(page, where, check):
    comps={c["id"]:c for c in items(page.get("components")) if isinstance(c,dict) and name(c.get("id"))}
    from figure_assets import asset_hosts
    try:
        additions=list(asset_hosts(page))
    except (ValueError,TypeError) as exc:
        check.require(False,where+".figureAssets",str(exc))
        additions=[]
    check.require(len({h["id"] for h in additions})==len(additions),where+".figureAssets","同页同一图库素材登记一次，区域和链接可追加。")
    for comp in [*comps.values(),*additions]:
        cid=comp["id"]
        ui=record(comp.get("ui"))
        figs=occurrences(comp)+[m["figure"] for m in items(record(comp.get("parallel")).get("members"))
                                if isinstance(m,dict) and "figure" in m]
        refs=items(ui.get("bindings"))
        loc=f"{where}.{cid}.ui"
        if ui.get("kind") in ("论文图","图片","示意图") and not figs:
            check.require(False,loc,"原图或示意图需要绑定本页实际展示的图片。")
        valid_figs={fid for fid in figs if name(fid) and fid in check.figures}
        if len(valid_figs)!=len(figs):
            check.require(False,loc,"图片成员的图库编号无效或重复。同图不同裁切应分别登记。")
        for binding in refs:
            r=record(binding)
            if not name(r.get("figure")) or r["figure"] not in valid_figs:
                check.require(False,loc,"图文指向本组件未展示的图片。")
        for fid in sorted(valid_figs):
            fig=record(check.figures[fid]); parts=record(fig.get("parts")); pos=f"{loc}.{fid}"
            check.require(bool(parts),pos,"先对实际展示的裁图逐项清点有含义的分图、曲线、步骤和图例。")
            asset=fig.get("file");filename=None
            if text(asset):
                try:
                    path=(check.base/asset).resolve()
                    raw=path.read_bytes()
                    import_sig=(raw.startswith(b"\x89PNG\r\n\x1a\n") or raw[:3]==b"\xff\xd8\xff"
                                or (raw[:4]==b"RIFF" and raw[8:12]==b"WEBP"))
                    if import_sig and sha256(raw).hexdigest()==fig.get("sha256"):
                        filename=str(path)
                except (ValueError,OSError):
                    pass
            check.require(filename,pos,"提供最终展示的PNG、JPEG或WebP图片文件并核对SHA-256。")
            matched={p:[] for p in parts}
            for pid,part in parts.items():
                spec=record(part)
                check.require(name(pid) and text(spec.get("label")) and rect_ok(spec.get("box")),pos,
                              f"图内成员{pid}须有名称和相对裁图的有效定位框[x,y,w,h]。")
            for r in (record(e) for e in refs):
                if r.get("figure")!=fid:continue
                pid,dest,quote=r.get("part"),r.get("component"),r.get("quote")
                if not check.require(name(pid) and pid in parts and name(dest) and dest in comps,pos,
                                     "图文绑定的分区或同页文字组件不存在。"):
                    continue
                neighbor=comps[dest]; nui=record(neighbor.get("ui"))
                visible=[*items(nui.get("labels")),*(surface(c,check.lexicon) for c in items(neighbor.get("clauses")) if isinstance(c,dict))]
                for m in items(record(neighbor.get("parallel")).get("members")):
                    visible.extend(record(record(m).get("values")).values())
                if check.require(text(quote) and any(isinstance(s,str) and quote in s for s in visible),pos,
                                 "绑定须引用相邻组件实际屏显的一段说明，讲稿和制作备注不能代替。"):
                    matched[pid].append({"component":dest,"quote":quote})
            for pid, rows in matched.items():
                check.require(bool(rows),f"{pos}.{pid}","图中这部分缺少相邻的屏显文字说明。")
            if filename:
                check.tasks.append({"id":pos+".visual","kind":"图文对应","parts":parts,"explanations":matched,
                                    "pageGoal":page.get("goal"),"componentGoal":comp.get("goal"),
                                    "locator":fig.get("locator"),"_image":filename,"_sha256":fig.get("sha256"),
                                    "evidence":items(comp.get("evidence"))})
