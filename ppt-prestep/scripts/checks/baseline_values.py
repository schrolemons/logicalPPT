"""Bind original-figure readings to their model variant on the displayed page."""
import re
import unicodedata

def normalize(value):
    return unicodedata.normalize("NFKC",str(value)).strip()

def matches_reading(line, fact):
    """Keep units case-sensitive and distinguish bytes, bits and rates."""
    label=r"\s*".join(re.escape(c) for c in normalize(fact["label"]) if not c.isspace())
    value=re.escape(normalize(fact["value"]))
    unit=r"\s*".join(re.escape(c) for c in normalize(fact["unit"]) if not c.isspace())
    end=r"(?![A-Za-zμ°0-9]|\s*(?:[/⁄·]|per\b|每))"
    pattern=rf"(?i:{label})\s*(?:[:=为]|达到|是)?\s*{value}\s*{unit}{end}"
    return bool(re.search(pattern,normalize(line)))

def check_display(plan, slides):
    errors=[]
    pages={p["id"]:i for i,p in enumerate(plan["pages"])}
    for fact in plan.get("readings",[]):
        if not all(fact.get(k) is not None and str(fact[k]).strip() for k in ("page","variant","label","value","unit","condition","source")):
            errors.append("READING: 核对记录缺变体、数值、单位、来源或比较条件");continue
        pos=pages.get(fact["page"])
        if pos is None:
            errors.append("READING_PAGE: "+str(fact["page"]));continue
        if slides is None or pos>=len(slides):continue
        if not any(matches_reading(line,fact) for line in slides[pos].splitlines()):
            errors.append(f"BASELINE_VALUE: {fact['page']} 无法在投影上核对{fact['variant']}的{fact['value']}{fact['unit']}（{fact['source']}）")
    return errors

check_projection=check_display
