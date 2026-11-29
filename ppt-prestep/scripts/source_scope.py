"""Find candidate goal statements in a PDF, or verify the reviewed page quotations."""
import argparse
import hashlib
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path
from transition_screen import InputError, obj, read, string

# Cues locate passages for reading. The subject, scope and contribution need review.
CUES = re.compile(r"\b(?:we (?:aim|seek|propose|introduce|present|show|prove|consider|study|address)|"
                  r"our (?:goal|objective|approach|contributions?)|joint(?:ly)?|simultaneously|"
                  r"both\b.{0,70}?\band|under (?:both|different)|trade.off|subject to|"
                  r"in contrast to|whereas|the following (?:cases|problems)|problem [1-9])\b"
                  r"|本文(?:旨在|提出|研究|证明|贡献)|共同优化|联合(?:训练|优化)|分别|兼顾|在.{1,12}约束下", re.I)


def extracted(pdf):
    try:
        from pypdf import PdfReader
    except ImportError:
        tool = shutil.which("pdftotext")
        if not tool:
            raise InputError("SCOPE_PDF_TOOL: 核对PDF短引需有pypdf或pdftotext。")
        proc = subprocess.run([tool,"-enc","UTF-8",str(pdf),"-"],check=True,capture_output=True)
        return proc.stdout.decode("utf8").split("\f")
    return [page.extract_text() or "" for page in PdfReader(pdf).pages]


def normalized(text):
    text = unicodedata.normalize("NFKC", text).casefold().replace("\u00ad","")
    text = re.sub(r"(?<=\w)-\s*\n\s*(?=\w)", "", text)
    return "".join(text.split())


def quotes(snapshot, pages):
    errors = []
    for axis,members in obj(snapshot.get("axes"),"SCOPE_SOURCE: axes").items():
        for member,spec in obj(members, axis).items():
            spec = obj(spec, member)
            p, q = spec.get("page"), spec.get("quote")
            if type(p)!=int or not 1<=p<=len(pages) or not string(q) or normalized(q) not in normalized(pages[p-1]):
                errors.append(f"SCOPE_PDF_QUOTE: {axis}/{member}在PDF第{p}页找不到「{q}」。请核对版本、物理页序和文本层。")
    return errors


def verify_snapshot(plan, snapshot, paper_hashes, *, check_branches=True, check_figures=False):
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("pdf_sha256"),str) or not re.fullmatch("[0-9a-f]{64}",snapshot["pdf_sha256"]):
        return ["SCOPE_FREEZE: 原文清单需含pdf_sha256和axes。"]
    errors = []
    if check_branches and plan.get("scope_inventory") != snapshot.get("axes"):
        errors.append("SCOPE_FREEZE: 底稿范围与从PDF独立登记的source_scope.json不一致。恢复遗漏的原文成员或先核查并显式修订原文清单。")
    if paper_hashes and snapshot["pdf_sha256"] not in paper_hashes:
        errors.append("SCOPE_PDF_VERSION: 原文清单绑定的PDF指纹与本次论文不符。")
    if check_figures:
        selections = plan.get("source_figures",{})
        library = {k:selections.get(k) for k in ("atoms","gaps")} if isinstance(selections,dict) else None
        if library != snapshot.get("figures"):
            errors.append("FIG_FREEZE: 底稿的论文图表原子或缺图理由与独立原文清单不符。")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf",type=Path)
    parser.add_argument("--check",type=Path,help="核对已冻结的source_scope.json；省略时列出研究目标候选段")
    args = parser.parse_args()
    pages = extracted(args.pdf)
    if args.check:
        snapshot = read(args.check)
        errors = verify_snapshot({"scope_inventory": snapshot.get("axes")},snapshot,{hashlib.sha256(args.pdf.read_bytes()).hexdigest()})
        errors += quotes(snapshot,pages)
        print("\n".join(errors) if errors else "PASS 原文范围清单的PDF指纹、页号与短引")
        return int(bool(errors))
    for page,body in enumerate(pages,1):
        line = " ".join(body.split())
        stop = -1
        for hit in CUES.finditer(line):
            if hit.start() < stop:
                continue
            stop = hit.end()+120
            print(f"PDF {page}　{line[max(0,hit.start()-65):stop]}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"SCOPE_INPUT: {exc}")
