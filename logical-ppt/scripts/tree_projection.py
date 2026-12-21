"""Check that each approved crop and its bound caption are neighbours in the saved PPTX."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from figure_evidence import attr, covers, rels, slide_shapes, text_lines
from tree_check import items, record

def gap(a,b,aspect):
    x=max(0,a[0]-b[2],b[0]-a[2])*aspect
    y=max(0,a[1]-b[3],b[1]-a[3])
    return math.hypot(x,y)

def speaker_text(arc, links):
    """Read body placeholders on this slide only, excluding source and backup blocks."""
    part=next((target for kind,target in links.values() if kind=="notesSlide"),None)
    if not part:
        return ""
    lines=[]
    for shape in ET.fromstring(arc.read(part)).findall(".//{*}sp"):
        ph=shape.find(".//{*}ph")
        if ph is None or ph.get("type")!="body":
            continue
        for line in text_lines(shape):
            if line.startswith(("[Sources]","[来源]","[补充备查]")):
                break
            lines.append(line)
    return "".join(lines)


def verify(plan, pptx, limit=.12, *, check_notes=False):
    errors=[]
    if not 0<limit<=1:
        raise ValueError("max-gap必须大于零，且不超过一页高度。")
    pages=items(record(plan.get("deck")).get("pages"))
    if not pages:raise ValueError("底稿无页。")
    checked_notes=[]
    with ZipFile(pptx) as arc:
        main=next(path for kind,path in rels(arc,"").values() if kind=="officeDocument")
        pres=ET.fromstring(arc.read(main))
        sz=pres.find("{*}sldSz")
        w,h=(float(sz.get(k)) for k in ("cx","cy"))
        relation=rels(arc,main)
        ids=pres.findall("{*}sldIdLst/{*}sldId")
        parts=[relation[next(v for k,v in node.attrib.items() if k.endswith("}id"))][1] for node in ids]
        if len(pages)!=len(parts):errors.append("内容树页数与投影不一致。")
        for i,(page,slide) in enumerate(zip(pages,parts),1):
            shown,shapes,_=slide_shapes(arc,slide,w,h)
            if not shown:
                errors.append(f"P{i:02} 已登记的页面在放映中被隐藏。")
                continue
            shapes=[s for j,s in enumerate(shapes) if s.box[2]>s.box[0] and s.box[3]>s.box[1]
                    and not any(covers(front,s) for front in shapes[j+1:])]
            rel=rels(arc,slide); pics={}; projected=set(); bound=set()
            if check_notes:
                speech=page.get("speech")
                if not isinstance(speech,str) or not speech.strip():
                    errors.append(f"P{i:02} 底稿缺少可核对的讲稿。")
                else:
                    checked_notes.append(i)
                    if "".join(speech.split())!="".join(speaker_text(arc,rel).split()):
                        errors.append(f"P{i:02} 演讲者备注与底稿讲稿不符或缺失。")
            for shape in shapes:
                fill=shape.node.find("{*}blipFill")
                if fill is None:fill=shape.node.find("{*}spPr/{*}blipFill")
                if fill is None:continue
                blip=fill.find("{*}blip")
                if blip is None or any(x.get("amt")=="0" for x in blip.findall("{*}alphaModFix")):continue
                projected.add(shape.id)
                svg=blip.find(".//{*}svgBlip"); target=rel.get(attr(svg if svg is not None else blip,"embed"))
                src_rect=fill.find("{*}srcRect")
                if not target or target[0]!="image" or fill.find("{*}tile") is not None:continue
                if src_rect is not None and any(int(src_rect.get(k,"0")) for k in "ltrb"):continue
                key=hashlib.sha256(arc.read(target[1])).hexdigest()
                pics.setdefault(key,[]).append(shape)
            from reading_aids import projected_aid
            words=[]
            furniture=[]
            for s in shapes:
                if s.lines:
                    text="".join(s.lines)
                    words.append((text,s.box))
                    ph=s.node.find(".//{*}nvPr/{*}ph")
                    if projected_aid(text,i,s.box,ph.get("type","") if ph is not None else "",s.name):
                        furniture.append(text)
                # A table spans multiple cells. Use each text-bearing cell's own projected bounds.
                table=s.node.find(".//{*}tbl")
                if table is not None:
                    widths=[int(c.get("w")) for c in table.findall("{*}tblGrid/{*}gridCol")]
                    rows=table.findall("{*}tr");heights=[int(r.get("h")) for r in rows]
                    if not widths or not sum(widths) or not sum(heights):continue
                    a,b,c,d=s.box;y=b
                    for row,height in zip(rows,heights):
                        x=a;bottom=y+(d-b)*height/sum(heights)
                        for cell,width in zip(row.findall("{*}tc"),widths):
                            right=x+(c-a)*width/sum(widths)
                            words.append(("".join(text_lines(cell)),(x,y,right,bottom)));x=right
                        y=bottom
            if plan.get("documentScope")=="full":
                from screen_inventory import compare_page
                for issue in compare_page(page,plan["lexicon"],[t for t,_ in words],furniture):
                    errors.append(f"P{i:02} {issue}")
            has_table=any(s.node.find(".//{*}tbl") is not None for s in shapes)
            has_peer_group=any(c.get("parallel") for c in page["components"]) or any(
                d.get("pattern") in ("并列","对比归结","对比") for d in page.get("diamonds",[]))
            if has_table and not has_peer_group:
                errors.append(f"P{i:02} 成品含表格，内容树未声明可对应的并列或比较成员。")
            from figure_assets import asset_hosts
            for comp in [*page["components"],*asset_hosts(page)]:
                ui=record(comp.get("ui")); figures=([ui["figure"]] if ui.get("figure") else [])+[
                    m["figure"] for m in items(record(comp.get("parallel")).get("members")) if isinstance(m,dict) and m.get("figure")]
                for fid in figures:
                    fig=record(plan["lexicon"]["figures"].get(fid)); matches=pics.get(fig.get("sha256"),[])
                    if len(matches)!=1:
                        errors.append(f"P{i:02} {fid} 无法唯一定位核过的最终裁图（找到{len(matches)}处）。");continue
                    bound.add(matches[0].id)
                    known=record(fig.get("parts")); bindings=items(ui.get("bindings"))
                    if not known:errors.append(f"P{i:02} {fid} 缺少图内成员清单。")
                    for pid in known:
                        links=[m for m in bindings if m.get("part")==pid and m.get("figure")==fid]
                        if not links:errors.append(f"P{i:02} {fid}.{pid} 遗漏图旁说明。")
                        for link in links:
                            quote=link.get("quote")
                            near=[box for s,box in words if isinstance(quote,str) and quote.strip() and quote in s]
                            if not near:
                                errors.append(f"P{i:02} {fid}.{pid} 屏显缺少区域所链接的文字「{quote}」。")
                            elif not comp.get("standalone") and min(gap(matches[0].box,b,w/h) for b in near)>limit:
                                errors.append(f"P{i:02} {fid}.{pid} 图旁未找到「{quote}」（间距上限为页高的{limit:.0%}）。")
            for sid in sorted(projected-bound):
                errors.append(f"P{i:02} 图片形状{sid}没有绑定到此页已复核的裁图。")
    result={"ok":not errors,"errors":errors,"max_gap_in_slide_heights":limit}
    if check_notes:
        result["notes_compared"]=checked_notes
    return result

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("draft",type=Path);parser.add_argument("pptx",type=Path)
    parser.add_argument("--max-gap",type=float,default=.12)
    parser.add_argument("--check-notes",action="store_true",help="逐页核对完整讲稿与演讲者备注")
    a=parser.parse_args()
    result=verify(json.loads(a.draft.read_text(encoding="utf-8-sig")),a.pptx,a.max_gap,check_notes=a.check_notes)
    print(json.dumps(result,ensure_ascii=False,indent=2));raise SystemExit(0 if result["ok"] else 1)
