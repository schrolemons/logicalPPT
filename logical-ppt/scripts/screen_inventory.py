"""Compare literal slide content while allowing textboxes to move, wrap, merge or split."""
from collections import Counter
import re

from canvas_model import text_of


def screen_items(page, lexicon):
    yield page["title"]
    yield from page.get("headings", [])
    for component in page.get("components", []):
        yield from component.get("ui", {}).get("labels", [])
        for clause in component.get("clauses", []):
            yield text_of(clause, lexicon)
        group = component.get("parallel", {})
        columns = group.get("columns", [])
        if group.get("axis") and group["axis"] not in columns:
            yield group["axis"]
        yield from columns
        for member in group.get("members", []):
            yield member["label"]
            yield from (member.get("values", {}).get(column, "") for column in columns)


def inventory(strings):
    return Counter(text for s in strings if (text := re.sub(r"\s+", "", s)))


def consume_joined(blocks, pieces):
    """Match a whole block to complete registered pieces in their actual text order."""
    for block in sorted(blocks, key=len, reverse=True):
        for _ in range(blocks[block]):
            # Prefer longer candidates, consume only after matching the entire block.
            options = sorted((t for t in pieces if pieces[t] and t in block), key=len, reverse=True)
            if not options:
                continue
            stack = [(0, ())]
            seen = set()
            while stack and len(seen) < 4096:
                pos, used = stack.pop()
                if pos == len(block):
                    blocks[block] -= 1
                    pieces.subtract(used)
                    break
                key = pos, tuple(sorted(used))
                if key in seen:
                    continue
                seen.add(key)
                counts = Counter(used)
                for t in reversed(options):
                    if counts[t] < pieces[t] and block.startswith(t, pos):
                        stack.append((pos + len(t), (*used, t)))


def compare_page(page, lexicon, visible, furniture=()):
    from reading_aids import is_aid
    approved = inventory(s for s in screen_items(page, lexicon) if not is_aid(s))
    rendered = inventory(s for s in visible if not is_aid(s))
    identical = approved & rendered
    approved -= identical
    rendered -= identical
    consume_joined(rendered, approved)
    consume_joined(approved, rendered)
    rendered -= inventory(furniture)
    findings = []
    for label, bag in (("缺少已登记文字", approved), ("多出或改写了屏显文字", rendered)):
        findings.extend(f"{label}「{item}」×{count}" for item, count in bag.items() if count > 0)
    return findings
