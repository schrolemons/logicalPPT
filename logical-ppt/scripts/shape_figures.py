"""Keep a diagram made of native slide shapes as one illustrated asset."""
import base64
import hashlib
import io
import re
from PIL import Image

def from_slide(slide, size, rendered, *, page, figure, title, regions, creator):
    """Crop a full-slide render using the original component/shape coordinates."""
    shapes={s.shape_id:s for s in slide.shapes}
    if not regions or len({r['id'] for r in regions})!=len(regions):
        raise ValueError("原生形状图需要有唯一编号的区域。")
    def bounds(ids):
        group=[shapes[i] for i in ids]
        return min(s.left for s in group),min(s.top for s in group),max(s.left+s.width for s in group),max(s.top+s.height for s in group)
    box=bounds([i for r in regions for i in r["shapes"]])
    with Image.open(rendered) as im:
        sx,sy=im.width/size[0],im.height/size[1]
        if abs(sx/sy-1)>.015:raise ValueError("渲染图与原幻灯片宽高比不一致。")
        import math
        pixels=(math.floor(box[0]*sx)-2,math.floor(box[1]*sy)-2,math.ceil(box[2]*sx)+2,math.ceil(box[3]*sy)+2)
        crop=im.crop(pixels); out=io.BytesIO();crop.save(out,format="PNG")
    declared=[]
    for r in regions:
        x,y,right,bottom=bounds(r["shapes"])
        if not set(r["labels"])<=set(r["shapes"]):raise ValueError("图签必须属于本图区域。")
        norm=[(x*sx-pixels[0])/crop.width,(y*sy-pixels[1])/crop.height,(right-x)*sx/crop.width,(bottom-y)*sy/crop.height]
        members=[]
        for sid in r["shapes"]:
            shape=shapes[sid]
            members.append({"id":sid,"name":shape.name,"type":str(shape.shape_type).split(" (")[0],
                            "text":shape.text if shape.has_text_frame else "",
                            "box":[(shape.left*sx-pixels[0])/crop.width,(shape.top*sy-pixels[1])/crop.height,
                                   shape.width*sx/crop.width,shape.height*sy/crop.height]})
        declared.append({**r,"box":norm,"members":members})
    raw=out.getvalue()
    return {"page":page,"id":figure,"word":title,"creator":creator,"kind":"原生形状图","regions":declared,
            "sha256":hashlib.sha256(raw).hexdigest(),"src":"data:image/png;base64,"+base64.b64encode(raw).decode("ascii")}

def attach(page, lexicon, figure):
    fid=figure["id"]; comps={c["id"]:c for c in page["components"]}
    if fid in lexicon["figures"]:raise ValueError("重复的图编号："+fid)
    asset={k:v for k,v in figure.items() if k not in ("page","id","regions")}
    asset.update(parts={},locator=page["id"].upper()+" · "+figure["creator"]+" · PPT原生形状",purpose=figure["word"])
    bindings=[]
    for r in figure["regions"]:
        comp=comps[r["component"]]; rid=r["id"]; labels=set(r["labels"]); keep=[]; removed=[]
        for s in comp["clauses"]:
            source=re.search(r"形状(\d+)(?:\D|$)",s.get("origin",""))
            if source and int(source[1]) in labels:removed.append(s)
            else:keep.append(s)
        used={s["id"] for s in removed}
        folded=[]; retained=[]
        for edge in comp.get("edges",[]):
            if edge["from"] in used or edge["to"] in used:
                if not r.get("includeDiagramEdges"):
                    raise ValueError(f"{fid}/{rid} 该图签仍参与论证，请核对哪些边属于原生图。")
                folded.append(edge)
            else:retained.append(edge)
        comp["edges"]=retained
        comp["clauses"]=keep
        quote=r["quote"]
        if not any(quote in s.get("text","") for s in keep):raise ValueError(f"{fid}/{rid} 缺少独立的组件解释原文。")
        asset["parts"][rid]={"sourceConnections":folded,"members":r["members"],"label":r["label"],"box":r["box"],"shapeIds":r["shapes"],
                            "shapeLabels":[{"id":s["id"],"text":s["text"],"origin":s["origin"]} for s in removed]}
        bindings.append({"component":comp["id"],"part":rid,"quote":quote})
    lexicon["figures"][fid]=asset
    page.setdefault("figureAssets",[]).append({"figure":fid,"bindings":bindings})
