"""Resolve paper terms inside the local relations that actually need them."""
import re
import unicodedata
from collections import defaultdict

from provenance import units
from transition_screen import present, string


def fold(text):
    return unicodedata.normalize("NFKC", text).casefold()


def vocabulary(terms):
    owners = defaultdict(set)
    for key, term in terms.items():
        for form in [term["name"], *term.get("aliases", [])]:
            owners[fold(form)].add(key)
    # Match the most specific label first, so a short label inside its full name
    # does not create a second occurrence. English symbols respect word boundaries.
    def token(form):
        left = r"(?<![a-z0-9_])" if re.match("[a-z0-9_]", form[:1]) else ""
        right = r"(?![a-z0-9_])" if re.match("[a-z0-9_]", form[-1:]) else ""
        return left + re.escape(form) + right
    regex = re.compile("|".join(token(t) for t in sorted(owners, key=lambda t: (-len(t), t)))) if owners else None
    def matches(text):
        return [m.group() for m in regex.finditer(fold(text))] if regex else []
    return owners, matches


def role_words(design):
    words = defaultdict(list)
    for row in design.get("patterns", []):
        if isinstance(row, list) and len(row) >= 4 and all(string(x) for x in row):
            words[row[0]].extend(row[3:])
        elif isinstance(row, dict) and string(row.get("page")) and isinstance(row.get("slots"), dict):
            for key in row["slots"].values():
                entry = design.get("vocabulary", {}).get(key, {}) if string(key) else {}
                words[row["page"]].extend(entry.get("forms", []))
    return words


def verify(plan, display):
    if plan["content_graph"]["mode"] != "full":
        return []
    terms = plan.get("terms", {})
    errors = []
    if not isinstance(terms,dict):
        return ["NAMES_SCHEMA: terms应为按术语ID索引的对象。"]
    for key, term in terms.items():
        if (not isinstance(term, dict) or not string(term.get("name"))
                or not isinstance(term.get("aliases", []), list)
                or not all(string(x) for x in term.get("aliases", []))):
            return [f"NAMES_SCHEMA: terms.{key}需要正式名称name及有效的可选aliases。"]
    owners, matches = vocabulary(terms)
    design = plan.get("sentence_design")
    patterns = role_words(design) if isinstance(design,dict) else defaultdict(list)
    canonical = {fold(t["name"]): k for k, t in terms.items()}
    audience = plan.get("audience_map")
    components = audience.get("components") if isinstance(audience,dict) else []
    for row in components if isinstance(components,list) else []:
        if not isinstance(row, dict) or not string(row.get("name")):
            continue
        name = row["name"]
        if fold(name) not in canonical:
            errors.append(f"NAMES_COMPONENT: 重要组件「{name}」须以同一正式名称进入terms，并在细讲页沿用。")
    introduced = set()
    for page in plan["pages"]:
        pid = page["id"]
        page_meta = plan["content_graph"]["pages"][pid]
        lines = display.get(pid, [])
        # Only a real, visible association can introduce an abbreviation. Notes
        # cannot silently introduce a new label later used in the projection.
        for line in lines:
            hits = set(matches(line))
            for form in hits:
                for key in owners[form]:
                    if fold(terms[key]["name"]) in hits:
                        introduced.add((key, form))
        if page_meta.get("role") not in ("content", "conclusion"):
            continue
        allowed = set()
        for b in page["blocks"]:
            if present(lines, b["anchor"]):
                allowed.update(b.get("defines", []))
                allowed.update(b.get("uses", []))
        for phrase in patterns[pid]:
            for form in matches(phrase):
                if len(owners[form]) == 1:
                    allowed.update(owners[form])
        science = units(page)
        # Navigation and source credits are not mechanism claims. Actual
        # extra diagram labels are checked when bound as screen units.
        checks = [(unit, s) for unit, s in science.items()
                  if unit.startswith("s") or (present(lines, s) and s not in
                     (page_meta.get("section"), (page.get("visual") or {}).get("stage")))]
        reported = set()
        for unit, sentence in checks:
            for form in matches(sentence):
                local = owners[form] & allowed
                if not local:
                    code, hint = "NAMES_SCOPE", "将该对象绑定到本页语句角色或可见块的defines/uses，或删去旁枝"
                elif len(local) > 1:
                    code, hint = "NAMES_AMBIGUOUS", "同一简称指向多个在场对象，写出可区分的正式名称"
                else:
                    key = next(iter(local))
                    first = fold(terms[key]["name"])
                    if form == first or (key, form) in introduced:
                        continue
                    code, hint = "NAMES_ALIAS", f"先在屏显中把简称与「{terms[key]['name']}」对应，再沿用"
                if (code, form) not in reported:
                    errors.append(f"{code}: {pid}.{unit}「{form}」；{hint}。")
                    reported.add((code, form))
    return errors
