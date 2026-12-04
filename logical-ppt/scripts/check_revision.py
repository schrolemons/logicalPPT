"""Check ordered evidence in one edited PowerPoint paragraph or its spoken notes."""
import argparse
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from provenance import sentences
from transition_screen import InputError, norm, pptx_lines
from verify_run import presentations_notes


def check_chains(paragraph, chains):
    lines = [norm(sentence) for sentence in sentences(paragraph)]
    issues = []
    for chain in chains:
        if len(chain) < 2 or any(not norm(term) for term in chain):
            raise InputError("每条--chain至少填写两个有意义的词段，使用成稿中的语序。")
        best = 0
        for line in lines:
            pos = 0
            matched = 0
            for term in chain:
                target = norm(term)
                index = line.find(target, pos)
                if index == -1:
                    break
                matched += 1
                pos = index + len(target)
            best = max(best, matched)
        if best < len(chain):
            issues.append(f"REVISION_LINK: 在同一句内无法按顺序读出「{' → '.join(chain)}」。"
                          f"请核对从「{chain[best]}」开始的衔接。")
    return issues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("deck", type=Path)
    parser.add_argument("--page", type=int, required=True, help="从1起算的放映页序，跳过隐藏页")
    parser.add_argument("--anchor", required=True, help="在该页唯一指向目标段落的原文短引")
    parser.add_argument("--notes", action="store_true", help="检查口播正文，排除补充备查与来源")
    parser.add_argument("--chain", action="append", nargs="+", required=True,
                        help="同一句中按表达顺序出现的实质词段；多项关系分别传入")
    args = parser.parse_args()
    try:
        pages = ([p.splitlines() for p in presentations_notes(args.deck, raw=True)]
                 if args.notes else pptx_lines(args.deck))
        if not 1 <= args.page <= len(pages) or not norm(args.anchor):
            raise InputError("页码须在放映范围内，--anchor不能为空。")
        matches = [p for p in pages[args.page - 1] if norm(args.anchor) in norm(p)]
        if len(matches) != 1:
            raise InputError(f"--anchor匹配了{len(matches)}段，请提供在本页唯一的目标段落短引。")
        issues = check_chains(matches[0], args.chain)
    except (OSError, ValueError, BadZipFile, ParseError, KeyError) as exc:
        parser.exit(2, f"REVISION_INPUT: {exc}\n")
    target = "口播" if args.notes else "投影"
    print(f"第{args.page:02}页{target}「{args.anchor}」：核对{len(args.chain)}条关系，{len(issues)}处待复核。")
    for issue in issues:
        print(issue)
    return int(bool(issues))


if __name__ == "__main__":
    raise SystemExit(main())
