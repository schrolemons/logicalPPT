"""Exercise the release path with minimal synthetic OOXML and corrupted copies."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import subprocess
import sys
from xml.sax.saxutils import escape

ROOT=Path(__file__).resolve().parents[1]

def packages(folder, plan, *, hide_term=False, wrong_notes=False, wrong_value=False, extra_screen=None):
    ppt=folder/"mini.pptx";doc=folder/"mini.docx"
    shapes=[];rel=[];paragraphs=[]
    with ZipFile(ppt,"w") as z:
        for i,page in enumerate(plan["pages"],1):
            shapes.append(f'<sldId r:id="r{i}"/>')
            rel.append(f'<Relationship Id="r{i}" Target="slides/slide{i}.xml"/>')
            text=[page["title"]]
            for block in page["blocks"]:
                text.append(block["anchor"])
                for term in block.get("uses",[])+block.get("defines",[]):
                    text.append(plan["terms"][term]["name"])
            if i==4:text.append("显示精度0位" if wrong_value else "显示精度2位")
            text.extend((extra_screen or {}).get(i,[]))
            if i==1 and hide_term:text=[s.replace("输入位数","") for s in text]
            screen="".join("<sp><txBody><p><r><t>"+escape(s)+"</t></r></p></txBody></sp>" for s in text)
            z.writestr(f"ppt/slides/slide{i}.xml","<sld><cSld><spTree>"+screen+"</spTree></cSld></sld>")
            z.writestr(f"ppt/slides/_rels/slide{i}.xml.rels",f'<Relationships><Relationship Type="r/notesSlide" Target="../notesSlides/notesSlide{i}.xml"/></Relationships>')
            script="错稿" if i==2 and wrong_notes else page["script"]
            z.writestr(f"ppt/notesSlides/notesSlide{i}.xml",'<sld><sp><ph type="body"/><p><t>'+escape(script)+'</t></p></sp></sld>')
            paragraphs.extend([page["title"],page["script"]])
        z.writestr("ppt/presentation.xml",'<presentation xmlns:r="test:r"><sldIdLst>'+"".join(shapes)+"</sldIdLst></presentation>")
        z.writestr("ppt/_rels/presentation.xml.rels","<Relationships>"+"".join(rel)+"</Relationships>")
    with ZipFile(doc,"w") as z:
        z.writestr("word/document.xml","<document>"+"".join("<p><t>"+escape(x)+"</t></p>" for x in paragraphs)+"</document>")
    return ppt,doc

def main():
    with TemporaryDirectory() as td:
        folder=Path(td)
        plan=json.loads((ROOT/"examples/primes.json").read_text(encoding="utf8"))
        for page in plan["pages"]:page["script"]=page["claim"]
        plan["readings"]=[dict(page="p4",source="单元测试用合成标签",condition="合成数据",variant="显示精度",label="显示精度",value=2,unit="位")]
        path=folder/"plan.json";path.write_text(json.dumps(plan,ensure_ascii=False),encoding="utf8")
        misplaced={1:["响应延迟估计区间为3至8毫秒。"],
                   2:["在已知响应延迟范围内，响应延迟扫描区间为2至9毫秒。"]}
        for changes,expected in [({},None),({"hide_term":True},"TERM_VISIBLE"),({"wrong_notes":True},"NOTES"),
                                 ({"wrong_value":True},"BASELINE_VALUE"),({"extra_screen":misplaced},"numeric_ranges")]:
            ppt,doc=packages(folder,plan,**changes)
            receipt=folder/"receipt.json"
            result=subprocess.run([sys.executable,"-B",str(ROOT/"scripts/verify_run.py"),str(path),"--pptx",str(ppt),"--docx",str(doc),"--receipt",str(receipt)],capture_output=True)
            report=json.loads(receipt.read_text(encoding="utf8"))
            errors=[e for stage in report["stages"] for e in stage["errors"]]
            if expected:
                assert result.returncode==1 and not report["passed"] and any(e.startswith(expected+":") for e in errors),errors
            else:
                assert result.returncode==0 and report["passed"],errors
            print("PASS",expected or "normal release")
if __name__=="__main__":main()
