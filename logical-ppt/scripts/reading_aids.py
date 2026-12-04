"""Recognise stand-alone projection furniture without swallowing a result or a chart value."""
import re

PAGE=re.compile(r"(?:第\s*\d+\s*(?:[–—~至\-]\s*\d+\s*)?页|P(?:age)?\.?\s*\d+(?:\s*[–—~至\-]\s*\d+)?|\d+\s*/\s*\d+\s*页)",re.I)
CREDIT=re.compile(r"(?:source[s]?|来源|资料来源|图片来源|出处)\s*[：:]",re.I)
AID_ROLES={"页码","页脚","角标","来源标注","阅读导航"}
def projected_aid(text, page_number, box, placeholder="", name=""):
    """Classify projection-only additions using placeholder identity or position."""
    if placeholder in {"sldNum", "hdr", "ftr", "dt"}:
        return True
    left, top, right, bottom = box
    in_margin = top >= .88 or bottom <= .12
    in_corner = left >= .85 or right <= .15
    if in_margin and name.casefold().startswith("reading-aid:"):
        return True
    return in_margin and in_corner and text.strip() == str(page_number)


def is_aid(value, role=None):
    if not isinstance(value,str):return False
    txt=value.strip()
    return role in AID_ROLES or bool(PAGE.fullmatch(txt) or CREDIT.match(txt))
