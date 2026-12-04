"""Publish a verified presentation and transcript together to a new destination."""
import argparse
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from transition_screen import digest, read


def publish(receipt, pptx, docx, destination):
    record = read(receipt)
    stages = record.get("stages")
    if (record.get("mode") != "release" or record.get("passed") is not True
            or record.get("delivery_status") != "passed" or not record.get("preflight_sha256")
            or not isinstance(stages,list) or not stages
            or any(not isinstance(s,dict) or s.get("status") != "passed" for s in stages)
            or not {"底稿先行","框架逐项核对","转场成品屏显","双稿同步","口播结构","实际投影","内容规则与屏显复核"}.issubset({s.get("name") for s in stages})):
        raise ValueError("PUBLISH_BLOCKED: 需要同一完整汇报已通过的成品回执。")
    if destination.exists():
        raise ValueError("PUBLISH_EXISTS: 请选择新的交付目录以保留既有版本。")
    destination.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as work:
        batch=Path(work)/"verified"
        batch.mkdir()
        for src,kind in ((pptx,"pptx"),(docx,"docx")):
            if src.suffix.lower() != "."+kind:
                raise ValueError(f"PUBLISH_TYPE: {src}不是所需的{kind}。")
            target=batch/src.name
            shutil.copyfile(src,target)
            if digest(target) != record.get("artifacts",{}).get(kind):
                raise ValueError(f"PUBLISH_STALE: {src.name}与通过检查的文件不一致。")
        shutil.copyfile(receipt,batch/"成品验收.json")
        batch.rename(destination)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ("receipt","pptx","docx","destination"):
        ap.add_argument(name,type=Path)
    args=ap.parse_args()
    try:
        publish(args.receipt,args.pptx,args.docx,args.destination)
    except (OSError,ValueError,TypeError) as exc:
        sys.exit(str(exc))
