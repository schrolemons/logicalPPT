"""Join screen-only reader scores to the interpreter receipt for those exact screen bytes."""
import argparse
from pathlib import Path
import sys

from transition_screen import InputError, adjacent, digest, present, read, save, screens, string


def require(ok, message):
    if not ok:
        raise InputError(message)


def align(screen, receipt, review, fingerprint):
    pages = screens(screen["pages"])
    pairs = adjacent(pages)
    ids = list(pages)
    require(receipt.get("format") == "pptlogic-receipt/1" and receipt.get("scope") == "all"
            and receipt.get("input_kind") == "screen", "需要全量屏显的PPTLogic回执")
    require(fingerprint == receipt.get("input_sha256") == review.get("screen_sha256"),
            "屏显、回执、盲读评分的SHA-256不一致")
    machine = {}
    for row in receipt["checks"]:
        if row["op"] == "transition":
            proof = row.get("proof", {})
            pair = (proof.get("from"), proof.get("to"))
            require(pair in pairs and pair not in machine and type(row["passed"]) is bool,
                    f"机器转场证据缺失或重复 {pair}")
            machine[pair] = row["passed"]
    require(set(machine) == set(pairs), "机器回执未覆盖全部相邻页")
    warnings = {pair: [] for pair in pairs}
    for kind in ("numeric_ranges", "comparison_targets", "evidence_scope"):
        for check in receipt.get(kind, {}).get("checks", []):
            pair = check["from"], check["to"]
            if check["status"] != "verified":
                warnings[pair].append({"rule": kind, "status": check["status"], "reason": check["reason"]})

    # reader_packets.py score uses one-based positions. Single readers can return page IDs directly.
    if "real" in review:
        rows = []
        for row in review["real"]:
            a, b = row["from"], row["to"]
            require(all(type(i) is int and 1 <= i <= len(ids) for i in (a,b)), "盲读页码越界")
            require(set(row["readers"]) == {"A","B"}, "双读者记录不完整")
            rows.append((ids[a-1], ids[b-1], list(row["readers"].values())))
    else:
        rows = [(row["from"], row["to"], [row]) for row in review["scores"]]

    aligned = {}
    for a, b, readers in rows:
        pair = a, b
        require(pair in pairs and pair not in aligned, f"评分不是唯一相邻页 {pair}")
        for row in readers:
            require(type(row["score"]) is int and row["score"] in (0, 1, 2) and string(row["why"]),
                    f"{a}→{b} 需要0、1或2分及判断理由")
            require(present(pages[a], row["prior"]) and present(pages[b], row["next"]),
                    f"{a}→{b} 请引用对应两页原句")
        score = min(row["score"] for row in readers)
        aligned[pair] = {"from": a, "to": b, "machine_transition": machine[pair],
                         "machine_observations": warnings[pair], "lowest_reader_score": score,
                         "readers": readers}
    require(set(aligned) == set(pairs), "读者评分未覆盖全部相邻页")
    issues = [aligned[p] for p in pairs if aligned[p]["lowest_reader_score"] < 2]
    silent = [r for r in issues if r["machine_transition"] and not r["machine_observations"]]
    page_findings = review.get("page_findings", [])
    require(isinstance(page_findings,list),"page_findings必须为数组")
    for finding in page_findings:
        require(isinstance(finding,dict) and finding.get("page") in pages and
                finding.get("status") in ("open","resolved") and string(finding.get("why")) and
                present(pages[finding["page"]],finding.get("quote")),
                "页内问题须有有效页ID、该页引文、理由及open或resolved状态")
    open_findings = [finding for finding in page_findings if finding["status"] == "open"]
    return {"screen_sha256": fingerprint, "machine_status": receipt["status"], "pairs": len(pairs),
            "reader_attention": issues, "passed_transition_without_warning": silent,
            "page_findings": page_findings, "open_page_findings": open_findings,
            "page_findings_assessed": "page_findings" in review,
            "other_reader_notes": {k:review[k] for k in ("issues","rechecks","key_gaps","evidence_limit") if k in review},
            "scores": [aligned[p] for p in pairs],
            "status": "needs_reader_review" if issues or open_findings else "reader_clear"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("screen", "machine", "review", "out"):
        parser.add_argument(name,type=Path)
    args = parser.parse_args()
    try:
        if any(path.resolve() == args.out.resolve() or (path.exists() and args.out.exists() and path.samefile(args.out))
               for path in (args.screen,args.machine,args.review)):
            raise InputError("输出路径与输入重合")
        result = align(read(args.screen),read(args.machine),read(args.review),digest(args.screen))
        result["machine_sha256"] = digest(args.machine)
        result["reader_sha256"] = digest(args.review)
        save(args.out,result)
    except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
        print(f"INPUT: {exc}",file=sys.stderr)
        return 2
    print(f"{result['status']} | pairs={result['pairs']} | silent={len(result['passed_transition_without_warning'])}"
          f" | open_page_findings={len(result['open_page_findings'])}")
    return 0 if result["status"] == "reader_clear" else 1


if __name__ == "__main__":
    sys.exit(main())
