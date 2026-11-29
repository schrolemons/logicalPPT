"""Check rendered text bounds, independently of the visual style chosen by a renderer."""
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from transition_screen import digest, read


def bounds(value):
    if not isinstance(value,list) or len(value)!=4 or any(type(v) not in (int,float) or not math.isfinite(v) for v in value):
        raise ValueError("LAYOUT_GEOMETRY: 文本框和实际字形范围均需四个有限数值。")
    x,y,w,h=value
    if w<0 or h<0:
        raise ValueError("LAYOUT_GEOMETRY: 文本范围宽高须为非负值。")
    return x,y,x+w,y+h


def analyze(g, fingerprint, count):
    if g.get("sha256")!=fingerprint:
        raise ValueError("LAYOUT_STALE: 字形测量与本次PPTX的指纹不同。")
    if [s["number"] for s in g["slides"]]!=list(range(1,count+1)):
        raise ValueError("LAYOUT_PAGES: 测量须覆盖本次放映的全部页面。")
    width,height=g["width"],g["height"]
    if not all(type(d) in (int,float) and math.isfinite(d) and d>0 for d in (width,height)):
        raise ValueError("LAYOUT_SIZE: 幻灯片尺寸必须是正数。")
    if not any(s.get("shapes") for s in g["slides"]):
        return {"status":"unassessed","errors":[],"review":["测量没有包含可编辑文字。请直接检查放映图像。"]}
    issues,review=[],[]
    for slide in g["slides"]:
        previous=[]
        for sh in slide["shapes"]:
            ink=bounds(sh["ink"]); box=bounds(sh["box"])
            l,t,r,b=ink
            tag=f"第{slide['number']}页「{sh['text'][:32]}」"
            if max(-l,-t,r-width,b-height)>1.5:
                issues.append(f"LAYOUT_CLIP: {tag}实际文字越过页面边界。")
            if sh.get("rotation",0)%180==0 and max(box[0]-l,box[1]-t,r-box[2],b-box[3])>max(4.5,(box[3]-box[1])*.12):
                review.append(f"LAYOUT_FIT: {tag}实际字形超出本框，请检查相邻图元。")
            lines=sh.get("lines",[])
            if any(item["count"]>1 and re.fullmatch(r"(?:[\u3400-\u9fff][，。？！：；、)]?|[，。、）]|[,，]\s*\d+[)）\]])",item["last"].strip()) for item in lines):
                review.append(f"LAYOUT_WRAP: {tag}段末只剩一字或标点。可缩短图签、加宽节点、拆分分支。")
            single=len(lines)==1 and lines[0]["count"]==1 and sh.get("rotation",0)==0
            for old,other,one in previous:
                L,T,R,B=old
                iw,ih=min(r,R)-max(l,L),min(b,B)-max(t,T)
                if min(iw,ih)<=2.5:continue
                share=iw*ih/max(.01,min((r-l)*(b-t),(R-L)*(B-T)))
                if share>.20:
                    msg=f"LAYOUT_OVERLAP: {tag}与「{other[:32]}」文字边界相交，请复核遮挡。"
                    (issues if single and one and share>.40 else review).append(msg)
            previous.append((ink,sh["text"],single))
    return {"status":"failed" if issues else "needs_review" if review else "passed","errors":issues,"review":review}


def verify(deck, count, measured=None):
    if measured:
        return analyze(read(measured),digest(deck),count)
    executable=shutil.which("powershell.exe") if os.name=="nt" else None
    reason=""
    if executable:
        with TemporaryDirectory() as tmp:
            target=Path(tmp)/"geometry.json"
            try:
                run=subprocess.run([executable,"-NoProfile","-NonInteractive","-File",
                    str(Path(__file__).with_name("measure_projection.ps1")),"-Deck",str(deck.resolve()),"-Output",str(target)],
                    capture_output=True,timeout=80)
            except subprocess.TimeoutExpired:
                run=None
            if run is None:reason="测量超时。"
            elif run.returncode:reason=run.stderr.decode(errors="replace").strip()[:200]
            if run and run.returncode==0 and target.is_file():
                return analyze(read(target),digest(deck),count)
    return {"status":"unassessed","errors":[],"review":["当前环境未取得实际字形边界。用制作层渲染并人工检查，或传入绑定PPTX指纹的--geometry测量。"+reason]}
