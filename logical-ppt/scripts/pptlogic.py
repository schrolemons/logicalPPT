"""Compile and evaluate PPTLogic v1. Python standard library only."""
import argparse
from collections import Counter
from copy import deepcopy
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile, ZipFile, ZipInfo, ZIP_DEFLATED
from xml.etree.ElementTree import ParseError

from transition_contract import replay
from transition_screen import (InputError, array, contains, digest, norm, obj, pptx_lines,
                               present, read, save, screens, string)
from verify_transitions import AXES, KINDS
from checks.range_roles import audit as audit_ranges
from checks.comparison_target import audit as audit_comparisons
from checks.baseline_values import matches_reading
from checks.evidence_scope import audit_screen as audit_evidence_scope


VERSION = "pptlogic/1"
QUESTIONS = {
    "Q1": ("领域问题", "本文问题", "重要性"),
    "Q2": ("实现", "效果", "局限", "改进"),
    "Q3": ("广泛思路", "技术挑战", "方法总览", "关键模块"),
    "Q4": ("评估条件", "基线实现", "证据"),
}


def demand(condition, message):
    if not condition:
        raise InputError(message)


def named(value, where):
    demand(string(value), f"{where}: expected nonempty text")
    return value


def string_list(values, where):
    values = array(values, where)
    demand(all(string(s) for s in values) and len(set(values)) == len(values),
           f"{where}: expected distinct names")
    return values


def selected(row, fields):
    return {k: row[k] for k in fields if k in row}


def compile_program(talk, profile=None):
    import check_plan
    from content_graph import compile_graph
    from design_rules import resolve_rules
    from logic_core import analyze

    if profile is None:
        profile = check_plan.read(check_plan.ROOT / "profiles/default.json")
    errors = check_plan.validate(talk, profile)
    if errors:
        raise InputError("\n".join(errors))
    errors = [s for row in replay(talk) for s in row["errors"]]
    if errors:
        raise InputError("\n".join(errors))
    contract = talk["transition_contract"]
    pages, clauses = [], []
    by_id = {p["id"]: p for p in talk["pages"]}
    for p in talk["pages"]:
        pid = p["id"]
        blocks = [selected(b, ("anchor", "alternatives", "defines", "uses")) for b in p["blocks"]]
        pages.append(dict(id=pid, title=p["title"], blocks=blocks, context=contract["contexts"][pid],
                          questions=p["questions"],visual=p.get("visual"),provenance=p.get("provenance"),script=p.get("script",""),
                          factor_io=p.get("factor_io",{})))
        for e in p.get("component_edges", []):
            clauses.append({"op": "before", "left": [pid, e["from"]], "right": [pid, e["to"]],
                            "relation": e["type"], "reason": e["reason"]})
        for e in p.get("handoffs", []):
            clauses.append({"op": "handoff", "from": e["from"], "to": pid, "atom": e["term"],
                            "precursor": e.get("precursor", e["term"])})
    clauses.extend(dict(e, op="transition") for e in contract["edges"])
    for e in talk["evidence"]:
        pid = e["page"]
        blocks = [b["anchor"] for b in by_id[pid]["blocks"]]
        # A bridge quote alone says nothing about this evidence record's result.
        direct = present([by_id[pid]["title"], *blocks], e["result"])
        witness = e["result"] if direct else e.get("screen_anchor")
        demand(present([by_id[pid]["title"], *blocks], witness),
               f"{pid}: evidence needs a displayed screen_anchor")
        clauses.append({"op": "evidence", **selected(e, ("claim", "page", "motivated_on", "reason_anchor",
                        "why", "criterion", "conditions", "result", "source", "limit")),
                        "witness": witness, "witness_mode": "result" if direct else "excerpt"})
    graph = compile_graph(talk)
    from argument_roles import screen_mapping
    argument_map = screen_mapping(talk,graph)
    resolved = resolve_rules(talk.get("design", {}), graph)
    from visual_coverage import visual_plan
    if graph["mode"]=="full" and resolved["decisions"]["visual.method_figure"]["value"]:
        figure_issues = visual_plan(talk)
        if figure_issues:
            raise InputError("\n".join(figure_issues))
    from branch_scope import audit as audit_scope, overview_labels
    scoped = audit_scope(talk.get("scope_inventory"), talk.get("branch_groups"), argument_map, graph,
                         screens(talk["pages"]), graph["mode"]=="full" and resolved["decisions"]["argument.source_scope"]["value"])
    if scoped["errors"]:
        raise InputError("\n".join(scoped["errors"]))
    from branch_scope import reverse_methods, factor_flow
    from provenance import check as provenance_check
    if graph["mode"]=="full":
        extra = []
        if resolved["decisions"]["argument.reverse_methods"]["value"]:
            extra.extend(reverse_methods(talk.get("scope_inventory"),talk.get("branch_groups"),argument_map,graph,
                                         screens(talk["pages"]),talk.get("method_support")))
            extra.extend(factor_flow(talk["pages"],talk.get("factor_names"),screens(talk["pages"])))
        if resolved["decisions"]["content.provenance"]["value"]:
            extra.extend(error for page in talk["pages"] for error in provenance_check(page,graph["pages"][page["id"]]["role"]))
        from sentence_patterns import check as check_sentences, parts
        if resolved["decisions"]["content.sentence_patterns"]["value"]:
            from example_scope import check as check_examples
            extra.extend(check_sentences(talk["pages"],graph,talk.get("sentence_design"),screens(talk["pages"])))
            extra.extend(check_examples(talk["pages"],talk.get("casebook"),screens(talk["pages"])))
        if resolved["decisions"]["navigation.two_parts"]["value"]:
            extra.extend(parts(graph))
        if extra:
            raise InputError("\n".join(extra))
    mislabeled = overview_labels(talk["pages"], talk.get("branch_groups"))
    if mislabeled:
        raise InputError("\n".join(mislabeled))
    rule_lines = [*source_lines(resolved["source_lines"], "design.source_lines"),
                  *source_lines(talk.get("source_lines", []), "talk.source_lines")]
    demand(any(line.strip() for line in rule_lines), "source_lines: program must contain content rules")
    program = {
        "language": VERSION, "argument_map": argument_map,
        "scope_inventory": talk.get("scope_inventory"), "branch_groups": talk.get("branch_groups"),
        "source_figures": deepcopy(talk.get("source_figures")), "visual_contract":1,
        "content_graph": graph, "source_lines": rule_lines, "design": resolved["decisions"],"method_support":talk.get("method_support",{}),
        "factor_names":talk.get("factor_names",{}), "sentence_design":talk.get("sentence_design"), "casebook":talk.get("casebook"),
        "framework": {q: {"answer": talk["answers"][q],
                          "pages": [p["id"] for p in talk["pages"] if q in p["questions"]]}
                      for q in QUESTIONS},
        "atoms": {k: selected(t, ("name", "aliases", "requires", "definition", "source", "layer"))
                  for k, t in talk["terms"].items()},
        "issues": talk["issues"],
        "claims": {k: selected(c, ("issue", "question", "statement", "method_page", "method_anchor",
                                   "unverified_reason")) for k, c in talk["claims"].items()},
        "pages": pages, "clauses": clauses, "range_links": talk.get("range_links", []),
        "comparison_links": talk.get("comparison_links", []),
    }
    for row in talk.get("readings", []):
        clauses.append(dict(row, op="reading"))
    clauses.extend(array(talk.get("logic_clauses", []), "logic_clauses"))
    # Enforce the same schema on handcrafted and compiled programs.
    Interpreter(program)
    diagnostics = analyze(program_source(program))["errors"]
    if diagnostics:
        raise InputError("\n".join(f"{d['code']} line {d.get('line')}, column {d.get('column')}: "
                                   f"{d['message']} {d.get('hint', '')}" for d in diagnostics))
    return deepcopy(program)


def source_lines(value, path="source_lines"):
    values = array(value, path)
    demand(all(isinstance(s, str) and "\n" not in s and "\r" not in s for s in values),
           f"{path}: expected a list of source lines")
    return values


def position(lines, quotes):
    """Deterministic location in displayed paragraph order; prefer full-paragraph matches."""
    normalized = [norm(q) for q in quotes]
    candidates = []
    for i, line in enumerate(lines):
        text = norm(line)
        for q in normalized:
            j = text.find(q)
            if j >= 0:
                candidates.append((text != q, i, j))
    return min(candidates)[1:] if candidates else None


class Interpreter:
    def __init__(self, program):
        obj(program, "program")
        demand(program.get("language") == VERSION, "unsupported program.language")
        self.program = program
        self.pages = screens(program.get("pages"))
        self.ids = list(self.pages)
        self.blocks = {}
        self.contexts = {}
        self.atoms = obj(program.get("atoms"), "atoms")
        demand(self.atoms, "atoms: empty keyword inventory")
        for k, atom in self.atoms.items():
            named(k, "atom id")
            obj(atom, k)
            for field in ("name", "definition", "source"):
                named(atom.get(field), f"atoms.{k}.{field}")
            string_list(atom.get("aliases", []), f"{k}.aliases")
            deps = string_list(atom.get("requires", []), f"{k}.requires")
            demand(set(deps) <= set(self.atoms) and k not in deps, f"{k}.requires: invalid atom dependency")
        for p in program["pages"]:
            pid = p["id"]
            self.blocks[pid] = p["blocks"]
            demand(p["blocks"], f"{pid}.blocks: every page needs displayed material")
            self.contexts[pid] = obj(p.get("context"), f"{pid}.context")
            for i, block in enumerate(p["blocks"]):
                for field in ("defines", "uses", "alternatives"):
                    values = string_list(block.get(field, []), f"{pid}[{i}].{field}")
                    if field != "alternatives":
                        demand(set(values) <= set(self.atoms), f"{pid}[{i}].{field}: unknown atom")
        frame = obj(program.get("framework"), "framework")
        demand(set(frame) == set(QUESTIONS), "framework: require exactly Q1,Q2,Q3,Q4")
        covered = set()
        for q, fields in QUESTIONS.items():
            part = obj(frame[q], q)
            answer = obj(part.get("answer"), q + ".answer")
            for field in fields:
                named(answer.get(field), f"{q}.answer.{field}")
            pids = string_list(part.get("pages"), q + ".pages")
            demand(pids and set(pids) <= set(self.ids), f"{q}.pages: missing or unknown page")
            covered.update(pids)
        demand(covered == set(self.ids), "framework: some pages are assigned to no question")
        self.issues = obj(program.get("issues"), "issues")
        self.claims = obj(program.get("claims"), "claims")
        demand(self.issues and self.claims, "issues and claims must be nonempty")
        for k, issue in self.issues.items():
            named(issue, f"issues.{k}")
        for k, claim in self.claims.items():
            obj(claim, f"claims.{k}")
            demand(claim.get("issue") in self.issues and claim.get("question") in frame,
                   f"claims.{k}: unknown issue/question")
            method = self.page(claim.get("method_page"), f"claims.{k}")
            demand(method in frame[claim["question"]]["pages"],
                   f"claims.{k}: method page {method} does not support {claim['question']}")
            for field in ("statement", "method_anchor"):
                named(claim.get(field), f"claims.{k}.{field}")
        demand(set(self.issues) == {c["issue"] for c in self.claims.values()}, "issues: unbound question")
        demand(any(string(c.get(axis)) for c in self.contexts.values() for axis in AXES),
               "contexts: all object, metric, denominator and stage values are empty")
        self.edges, self.evidence = [], []
        self.clauses = array(program.get("clauses"), "clauses")
        for i, c in enumerate(self.clauses):
            self.parse(c, f"clauses[{i}]", top=True)
        expected = list(zip(self.ids, self.ids[1:]))
        pairs = [(e["from"], e["to"]) for e in self.edges]
        demand(len(pairs) == len(expected) and set(pairs) == set(expected),
               "transition: require one clause for every adjacent page pair")
        verified = {e["claim"] for e in self.evidence}
        demand(self.evidence and all(k in verified or string(c.get("unverified_reason"))
                                    for k, c in self.claims.items()), "claims: missing evidence or limitation")
        demand(any(e["page"] in frame["Q4"]["pages"] for e in self.evidence),
               "framework.Q4: expected a page covering an evidence record")

    def page(self, pid, where):
        demand(string(pid) and pid in self.pages, f"{where}: unknown page {pid}")
        return pid

    def ref(self, ref, where):
        demand(isinstance(ref, list) and len(ref) == 2, f"{where}: expected [page, block-index]")
        p, i = ref
        self.page(p, where)
        demand(type(i) is int and 0 <= i < len(self.blocks[p]), f"{where}: invalid block {p}[{i}]")

    def parse(self, c, where, top=False):
        op = obj(c, where).get("op")
        if op in ("all", "any"):
            children = array(c.get("args"), where + ".args")
            demand(children, f"{where}: empty {op}")
            for i, child in enumerate(children):
                self.parse(child, f"{where}.args[{i}]")
        elif op == "if":
            for key in ("when", "then"):
                self.parse(c.get(key), where + "." + key)
        elif op in ("shows", "together"):
            self.page(c.get("page"), where)
            if op == "shows":
                named(c.get("text"), where + ".text")
            else:
                terms = string_list(c.get("texts"), where + ".texts")
                demand(len({norm(t) for t in terms}) >= 2, f"{where}: need two different texts")
        elif op in ("mentions", "relates"):
            self.page(c.get("page"), where)
            keys = ("atom",) if op == "mentions" else ("subject", "object")
            for key in keys:
                demand(string(c.get(key)) and c[key] in self.atoms, f"{where}.{key}: unknown atom")
            if op == "relates":
                named(c.get("verb"), where + ".verb")
                demand(c["subject"] != c["object"], f"{where}: relation endpoints must differ")
        elif op == "before":
            self.ref(c.get("left"), where + ".left")
            self.ref(c.get("right"), where + ".right")
            if "relation" in c:
                demand(c["relation"] in ("推进", "对比", "并列", "分层", "先总后分"), f"{where}: unknown relation")
                named(c.get("reason"), where + ".reason")
        elif top and op == "transition":
            for k in ("from", "to"):
                self.page(c.get(k), where)
            demand(c.get("kind") in KINDS, f"{where}: unknown transition.kind")
            if c["kind"] == "return":
                self.page(obj(c.get("link"), where + ".link").get("target"), where)
            self.edges.append({k: v for k, v in c.items() if k != "op"})
        elif top and op == "handoff":
            for key in ("from", "to"):
                self.page(c.get(key), where)
            for key in ("atom", "precursor"):
                demand(c.get(key) in self.atoms, f"{where}.{key}: unknown atom")
        elif top and op == "evidence":
            for key in ("page", "motivated_on"):
                self.page(c.get(key), where)
            demand(c.get("claim") in self.claims, f"{where}.claim: unknown claim")
            for key in ("reason_anchor", "witness", "why", "criterion", "conditions", "result", "source", "limit"):
                named(c.get(key), f"{where}.{key}")
            mode = c.get("witness_mode")
            demand(mode in ("result", "excerpt"), f"{where}.witness_mode: expected result or excerpt")
            demand(mode != "result" or c["result"] == c["witness"],
                   f"{where}.witness: literal result must match the declared result")
            self.evidence.append(c)
        elif top and op == "reading":
            self.page(c.get("page"), where)
            for k in ("variant", "label", "unit", "condition", "source"):
                named(c.get(k), f"{where}.{k}")
            demand(type(c.get("value")) in (str, float, int) and str(c["value"]).strip(),
                   f"{where}.value: missing value")
        else:
            raise InputError(f"{where}.op: unknown or misplaced operator {op!r}")

    def run(self, display, *, titled=False):
        demand(list(display) == self.ids, f"page order/count: expected {self.ids}, observed {list(display)}")
        rows, locations = [], {}
        def report(path, op, ok, detail, **data):
            rows.append({"path": path, "op": op, "passed": bool(ok), "detail": detail, **data})

        for pid in self.ids:
            lines = display[pid]
            title = self.pages[pid][0]
            title_found = present(lines[:1] if titled else lines, title)
            report(pid + ".title", "page", title_found, f"第{self.ids.index(pid)+1}页标题「{title}」")
            for i, b in enumerate(self.blocks[pid]):
                choices = [b["anchor"], *b.get("alternatives", [])]
                # A title alone cannot prove that a component exists in screen.json.
                where = position(lines[1:] if titled else lines, choices)
                if where is not None:
                    line, char = where
                    locations[pid, i] = (self.ids.index(pid), line + int(titled), char)
                report(f"{pid}[{i}]", "component", where is not None, f"组件「{b['anchor']}」",
                       location=locations.get((pid, i)))

        definitions = {a: [] for a in self.atoms}
        for pid, blocks in self.blocks.items():
            for i, b in enumerate(blocks):
                loc = locations.get((pid, i))
                for atom in b.get("defines", []):
                    if loc is not None:
                        term = self.atoms[atom]
                        labels = [term["name"], *term.get("aliases", [])]
                        if any(contains(display[pid][loc[1]], label) for label in labels):
                            definitions[atom].append(loc)
        for a, places in definitions.items():
            report(f"atoms.{a}", "define", bool(places), f"首讲组件须显示「{self.atoms[a]['name']}」或登记别名",
                   location=min(places) if places else None)
        for pid, blocks in self.blocks.items():
            for i, b in enumerate(blocks):
                loc = locations.get((pid, i))
                for a in b.get("defines", []) + b.get("uses", []):
                    uses = a in b.get("uses", [])
                    needed = ([a] if uses else []) + (self.atoms[a].get("requires", []) if a in b.get("defines", []) else [])
                    for req in dict.fromkeys(needed):
                        ok = loc and any(d < loc for d in definitions[req])
                        report(f"{pid}[{i}].{a}", "requires", ok, f"本组件依赖先前定义「{req}」", location=loc)
        for q, f in self.program["framework"].items():
            ok = all(any((pid, i) in locations for i in range(len(self.blocks[pid]))) for pid in f["pages"])
            report(f"framework.{q}", "covers", ok, "四问答案对应的页面有可定位组件", pages=f["pages"])
        for key, claim in self.claims.items():
            pid, text = claim["method_page"], claim["method_anchor"]
            report("claims." + key, "claim", present(display[pid], text), f"{pid} 方法依据「{text}」")

        def evaluate(c):
            op = c["op"]
            if op in ("all", "any"):
                checks = [evaluate(a) for a in c["args"]]
                return (all if op == "all" else any)(r[0] for r in checks), {op: checks}
            if op == "if":
                cond, cproof = evaluate(c["when"])
                result, rproof = evaluate(c["then"])
                return not cond or result, {"condition_observed": cond, "condition": cproof,
                                            "then_observed": result, "then": rproof}
            if op in ("shows", "together"):
                pid = c["page"]
                quotes = [c["text"]] if op == "shows" else c["texts"]
                found = next((i for i, s in enumerate(display[pid]) if all(contains(s, q) for q in quotes)), None)
                return found is not None, {"page": pid, "quotes": quotes, "paragraph": found}
            if op in ("mentions", "relates"):
                def labels(key):
                    atom = self.atoms[c[key]]
                    return [norm(v) for v in [atom["name"], *atom.get("aliases", [])]]
                subjects = labels("atom" if op == "mentions" else "subject")
                for i, line in enumerate(display[c["page"]]):
                    text = norm(line)
                    for subject in subjects:
                        if op == "mentions":
                            matched = subject in text
                        else:
                            matched = any(subject + norm(c["verb"]) + word in text for word in labels("object"))
                        if matched:
                            return True, {"page": c["page"], "paragraph": i, "quote": line}
                return False, selected(c, ("page", "atom", "subject", "verb", "object"))
            if op == "before":
                x, y = locations.get(tuple(c["left"])), locations.get(tuple(c["right"]))
                return bool(x is not None and y is not None and x < y), {"left": c["left"], "right": c["right"],
                                                                        "observed": [x, y]}
            if op == "handoff":
                a, b, precursor, atom = c["from"], c["to"], c["precursor"], c["atom"]
                def bound(pid, term):
                    return any((pid, i) in locations and term in block.get("defines", []) + block.get("uses", [])
                               for i, block in enumerate(self.blocks[pid]))
                ok = self.ids.index(a) < self.ids.index(b) and bound(a, precursor) and bound(b, atom)
                return ok and (atom == precursor or precursor in self.atoms[atom].get("requires", [])), selected(c, ("from", "to", "atom", "precursor"))
            if op == "evidence":
                pid, reason = c["page"], c["motivated_on"]
                method = self.claims[c["claim"]]["method_page"]
                ok = (max(self.ids.index(reason), self.ids.index(method)) <= self.ids.index(pid)
                      and present(display[reason], c["reason_anchor"]) and present(display[pid], c["witness"]))
                return ok, selected(c, ("claim", "motivated_on", "reason_anchor", "page", "witness",
                                        "witness_mode", "result", "criterion", "conditions", "source", "limit"))
            if op == "reading":
                return any(matches_reading(s,c) for s in display[c["page"]]), selected(c, ("page", "label", "value", "unit", "source"))
            raise InputError(f"unknown operator: {op}")

        for i, c in enumerate(self.clauses):
            if c["op"] != "transition":
                ok, proof = evaluate(c)
                report(f"clauses[{i}]", c["op"], ok, "复核屏显与依赖", proof=proof)
        indices = {(e["from"], e["to"]): i for i, e in enumerate(self.clauses) if e["op"] == "transition"}
        plan = {"pages": self.program["pages"], "claims": self.claims, "evidence": self.evidence,
                "transition_contract": {"version": 1, "contexts": self.contexts, "edges": self.edges}}
        try:
            for edge in replay(plan, display):
                a, b = edge["from"], edge["to"]
                idx = indices[a, b]
                clause = self.clauses[idx]
                report(f"clauses[{idx}] {a}→{b}", "transition", not edge["errors"],
                       "；".join(edge["errors"]) or edge["kind"],
                       proof={"from": a, "before": clause.get("before"), "to": b, "after": clause.get("after")})
        except InputError as exc:
            report("contexts/transitions", "transition", False, str(exc))
        return rows


def build_bundle(target):
    """Distribute a standalone check runtime without installing the skill."""
    root = Path(__file__).resolve().parent
    sources = {"__main__.py": b"from pptlogic import bundle_main\nbundle_main()\n"}
    for name in ("pptlogic", "content_graph", "logic_core", "transition_contract", "transition_screen", "verify_transitions", "argument_roles", "branch_scope", "visual_coverage","provenance","sentence_patterns","example_scope"):
        filename = name + ".py"
        sources[filename] = (root / filename).read_bytes()
    sources["checks/__init__.py"] = b""
    for check in ("range_roles", "comparison_target", "baseline_values", "evidence_scope"):
        name = f"checks/{check}.py"
        sources[name] = (root / name).read_bytes()
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, delete=False) as temp:
        with ZipFile(temp, "w") as archive:
            for name, content in sources.items():
                entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                entry.create_system = 3
                entry.external_attr = 0o644 << 16
                archive.writestr(entry, content, compress_type=ZIP_DEFLATED)
    try:
        os.replace(temp.name, target)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def bundle_main():
    sys.exit(main(check_only=True))


def protect_outputs(inputs, outputs):
    protected_types = {".pdf", ".ppt", ".pptx", ".doc", ".docx", ".py", ".xlsx", ".xls"}
    protected = [p for p in inputs if p]
    for target in (p for p in outputs if p):
        if target.suffix.lower() in protected_types or target.resolve().suffix.lower() in protected_types:
            raise InputError(f"refusing to overwrite a document or interpreter: {target}")
        for source in protected:
            if (source.resolve() == target.resolve() or
                    (source.exists() and target.exists() and source.samefile(target))):
                raise InputError(f"input/output paths collide: {source} and {target}")
        protected.append(target)


def program_source(program):
    lines = source_lines(program.get("source_lines"))
    demand(any(line.strip() for line in lines), "source_lines: missing content rules")
    return "\n".join(lines) + "\n"


def write_source(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False, mode="w", newline="\n", encoding="utf8") as out:
        out.write(text)
    try:
        os.replace(out.name, path)
    finally:
        Path(out.name).unlink(missing_ok=True)


def content_result(program, args, screen_doc):
    from content_graph import compile_graph, read_graph
    from logic_core import run

    graph = obj(program.get("content_graph"), "content_graph")
    native = obj(graph.get("pages"), "content_graph.pages")
    demand(list(native) == [p["id"] for p in program["pages"]], "content_graph.pages: wrong page order/count")
    pages = []
    for p in program["pages"]:
        pid = p["id"]
        page = obj(native[pid], f"content_graph.pages.{pid}")
        frames = string_list(page.get("frames"), f"{pid}.frames")
        expected = {q for q, part in program["framework"].items() if pid in part["pages"]}
        demand(set(frames) == expected, f"{pid}.frames: inconsistent four-question assignment")
        pages.append({**p, "relation": page.get("relation"), "questions": frames})
    normalized = compile_graph({"content_graph": graph, "pages": pages}, normalized=True)
    demand(normalized == graph, "content_graph: inconsistent compiled topology, anchors, title or version")
    facts, issues = read_graph(graph, screen_json=screen_doc, pptx=args.pptx)
    source = args.source.read_text(encoding="utf-8-sig") if args.source else program_source(program)
    core = run(source, facts, fuel=args.fuel)
    status = core["status"]
    if status != "invalid":
        if any(i["status"] == "failed" for i in issues):
            status = "failed"
        elif any(i["status"] == "inconclusive" for i in issues):
            status = "inconclusive"
    result = {**core, "status": status, "passed": status == "passed", "rule_status": core["status"],
              "mode": graph.get("mode"), "graph_issues": issues,
              "source_origin": "external" if args.source else "embedded"}
    if args.source:
        result["source_sha256"] = digest(args.source)
    return result


def observed_audit(program, display, link_field, audit):
    """Check declared links against the program, then audit only the actual displayed material."""
    links = array(program.get(link_field, []), link_field)
    if links:
        # A broken instruction is an input error. A valid instruction whose excerpt has
        # disappeared from a new projection is an unlocated witness, not a contradiction.
        declared = audit({"pages": program["pages"], link_field: links, "terms": program["atoms"]})
        for r in declared:
            if r["status"] == "invalid_link":
                raise InputError(f"{link_field}[{r.get('link_index', '?')}]: {r['reason']}")
    page_contexts = {p["id"]: obj(p["context"], p["id"] + ".context") for p in program["pages"]}
    visible_contexts = {pid: {k: v for k, v in page_contexts[pid].items()
                              if k in AXES and present(lines, v)} for pid, lines in display.items()}
    observed_pages = []
    for page in program["pages"]:
        pid = page["id"]
        lines = display[pid]
        title = position(lines, [page["title"]])
        title_index = title[0] if title is not None else None
        observed_pages.append({"id": pid, "title": lines[title_index] if title_index is not None else "",
                               "blocks": [{"anchor": s} for i, s in enumerate(lines) if i != title_index]})
    rows = audit({"pages": observed_pages, "terms": program["atoms"], link_field: links,
                  "transition_contract": {"contexts": visible_contexts}})
    for row in rows:
        if row["status"] == "invalid_link":
            row.update(status="needs_review", detection="unlocated_link")
    return rows


def audit_outcome(statuses):
    return next((s for s in ("contradiction", "needs_review", "verified") if s in statuses), "not_observed")


def audit_summary(rows):
    counts = Counter(r["status"] for r in rows)
    return {"status": audit_outcome(counts), "checks": rows,
            "verified_count": counts["verified"], "contradiction_count": counts["contradiction"],
            "review_count": counts["needs_review"]}


def paired_audit(program, display, link_field, audit):
    rows = observed_audit(program, display, link_field, audit)
    return page_pair_summary(display,rows)


def page_pair_summary(display, rows):
    groups = {(a, b): [] for a, b in zip(display, list(display)[1:])}
    for row in rows:
        pair = row.get("from"), row.get("to")
        if pair in groups:
            groups[pair].append(row["status"])
    pairs = [{"from": a, "to": b, "status": audit_outcome(values), "checks": len(values)}
             for (a, b), values in groups.items()]
    return {**audit_summary(rows), "page_pairs": pairs, "unobserved_pairs": sum(not x["checks"] for x in pairs)}


def range_result(program, display):
    return paired_audit(program, display, "range_links", audit_ranges)


def evaluate(program, data, *, screen_doc=None, pptx=None, source=None, fuel=10000, scope="all"):
    """Shared semantic acceptance for portable programs and finished PPTX/DOCX delivery."""
    rows = Interpreter(program).run(data, titled=screen_doc is not None) if scope == "all" else []
    errors = [row for row in rows if not row["passed"]]
    ranges = range_result(program, data)
    comparisons = paired_audit(program, data, "comparison_links", audit_comparisons)
    paper_checks = {"numeric_ranges": ranges, "comparison_targets": comparisons,
                    "evidence_scope": page_pair_summary(data,audit_evidence_scope(data))}
    paper_failures = sum(result["contradiction_count"] for result in paper_checks.values())
    settings = argparse.Namespace(pptx=pptx, source=source, fuel=fuel)
    content = content_result(program, settings, screen_doc)
    from argument_roles import check as check_roles
    mapping = program.get("argument_map")
    role_policy = program.get("design", {}).get("argument.visible_roles", {})
    required = role_policy.get("value") and content["mode"] == "full"
    if mapping is not None:
        role_errors = check_roles(mapping, program["content_graph"], data)
    else:
        role_errors = ["ARG_MAP: 完整报告缺少声明的正文角色依据。"] if required else []
    role_status = "unassessed" if mapping is None else "passed"
    for message in role_errors:
        content["graph_issues"].append(dict(status="failed", code=message.split(":", 1)[0],
            path="argument_map", message=message, hint="核对实际小节正文的角色、原句和先后关系。"))
    if role_errors:
        role_status = "failed"
        if content["status"] != "invalid":
            content.update(status="failed", passed=False)
    from branch_scope import audit as audit_scope
    scoped = audit_scope(program.get("scope_inventory"), program.get("branch_groups"), mapping,
                         program.get("content_graph",{}), data,
                         content["mode"]=="full" and program.get("design",{}).get("argument.source_scope",{}).get("value"))
    for message in scoped["errors"]:
        content["graph_issues"].append(dict(status="failed", code=message.split(":",1)[0],
            path="branch_groups", message=message, hint="对照原文范围、总述和分支上的具体机制。"))
    if scoped["errors"] and content["status"] != "invalid":
        content.update(status="failed", passed=False)
    from branch_scope import reverse_methods, factor_flow
    from provenance import check as check_provenance
    if content["mode"]=="full":
        problems = []
        settings = program.get("design",{})
        if settings.get("argument.reverse_methods",{}).get("value") and not scoped["errors"] and not role_errors:
            problems += reverse_methods(program.get("scope_inventory"),program.get("branch_groups"),mapping,
                                        program["content_graph"],data,program.get("method_support"))
            problems += factor_flow(program["pages"],program.get("factor_names"),data)
        if settings.get("content.provenance",{}).get("value"):
            for p in program["pages"]:
                issues = check_provenance(p,program["content_graph"]["pages"][p["id"]]["role"])
                problems.extend(issues)
                if pptx and not issues and not present(data[p["id"]],p["provenance"]["legend"]):
                    problems.append(f"ORIGIN_SCREEN: {p['id']}的实际投影缺少本页出处标识。")
        from sentence_patterns import check as check_sentences, parts
        if settings.get("content.sentence_patterns",{}).get("value"):
            from example_scope import check as check_examples
            problems += check_sentences(program["pages"],program["content_graph"],program.get("sentence_design"),data)
            problems += check_examples(program["pages"],program.get("casebook"),data)
        if settings.get("navigation.two_parts",{}).get("value"):
            problems += parts(program["content_graph"])
        for message in problems:
            content["graph_issues"].append(dict(status="failed",code=message.split(":",1)[0],
                path="paper_reading",message=message,hint="核对正文的前置解释与来源。"))
        if problems and content["status"]!="invalid":
            content.update(status="failed",passed=False)
    visual_claims = {"status":"unassessed", "artwork":"unassessed", "errors":[]}
    if (program.get("visual_contract")==1 and content["mode"]=="full"
        and program.get("design",{}).get("visual.method_figure",{}).get("value")):
        from visual_coverage import visual_plan
        issues = visual_plan(program)
        if not issues:
            for fig in program["source_figures"]["selected"]:
                if not present(data.get(fig["on"],[]),fig["claim"]):
                    issues.append(f"FIG_CLAIM: {fig['on']}缺少{fig['atom']}支撑的正文「{fig['claim']}」。")
        visual_claims.update(status="failed" if issues else "passed",errors=issues)
        for message in issues:
            content["graph_issues"].append(dict(status="failed",code=message.split(":",1)[0],
                path="source_figures",message=message,hint="将原图ID绑定到对应正文，实物图另交给成品联合核验。"))
        if issues and content["status"]!="invalid":
            content.update(status="failed",passed=False)
    status = content["status"]
    if (errors or paper_failures) and status != "invalid":
        status = "failed"
    return dict(passed=status == "passed", status=status, checks=rows, content_logic=content,
                   argument_roles={"status":role_status, "errors":role_errors, "witnesses":mapping}, branch_scope=scoped, figure_claims=visual_claims,
                   **paper_checks, range_warning_count=ranges["review_count"],
                   comparison_warning_count=comparisons["review_count"],
                   talk_contract={"status": ("failed" if errors else "passed") if scope == "all" else "unassessed",
                                  "checks": len(rows), "failures": len(errors)},
                   failure_count=len(errors) + paper_failures
                   + sum(i["status"] == "failed" for i in content["graph_issues"])
                   + sum(s.get("status") == "failed" for s in content["statements"]))


def main(argv=None, *, check_only=False):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    if not check_only:
        comp = sub.add_parser("compile")
        comp.add_argument("talk", type=Path)
        comp.add_argument("-o", "--output", type=Path, required=True)
        comp.add_argument("--emit-source", type=Path, help="export the editable content rules as UTF-8 .pptl")
        bundle = sub.add_parser("bundle")
        bundle.add_argument("-o", "--output", required=True, type=Path)
    source_cmd = sub.add_parser("source", help="extract the editable .pptl source from a program")
    source_cmd.add_argument("program", type=Path)
    source_cmd.add_argument("-o", "--output", required=True, type=Path)
    check = sub.add_parser("check")
    check.add_argument("program", type=Path)
    choice = check.add_mutually_exclusive_group(required=True)
    choice.add_argument("--screen", type=Path)
    choice.add_argument("--pptx", type=Path)
    check.add_argument("--receipt", type=Path)
    check.add_argument("--source", type=Path, help="evaluate this edited .pptl source in place of embedded source")
    check.add_argument("--scope", choices=["all", "content"], default="all")
    check.add_argument("--fuel", type=int, default=10000, help="maximum core evaluation steps")
    args = ap.parse_args(argv)
    receipt = {"format": "pptlogic-receipt/1", "passed": False}
    code = 2
    try:
        inputs = [getattr(args, k, None) for k in ("talk", "program", "screen", "pptx", "source")]
        outputs = [getattr(args, k, None) for k in ("output", "receipt", "emit_source")]
        protect_outputs([*inputs, Path(sys.argv[0])], outputs)
    except (ValueError, OSError) as exc:
        print(f"INPUT: {exc}", file=sys.stderr)
        return 2
    try:
        if args.cmd == "compile":
            program = compile_program(read(args.talk))
            save(args.output, program)
            if args.emit_source:
                write_source(args.emit_source, program_source(program))
            print(f"COMPILED {args.output}")
            return 0
        if args.cmd == "bundle":
            build_bundle(args.output)
            print(f"BUNDLED {args.output}")
            return 0
        if args.cmd == "source":
            write_source(args.output, program_source(read(args.program)))
            print(f"SOURCE {args.output}")
            return 0
        receipt.update(program_sha256=digest(args.program), input_sha256=digest(args.screen or args.pptx),
                       input_kind="screen" if args.screen else "pptx", scope=args.scope)
        program = read(args.program)
        demand(program.get("language") == VERSION, "unsupported program.language")
        expected = list(screens(program.get("pages")))
        screen_doc = None
        if args.screen:
            screen_doc = obj(read(args.screen), "screen")
            data = screens(screen_doc.get("pages"))
            demand(list(data) == expected, f"page order/count: expected {expected}, observed {list(data)}")
        else:
            slides = pptx_lines(args.pptx)
            demand(len(slides) == len(expected), f"PPTX page count: expected {len(expected)}, got {len(slides)}")
            data = dict(zip(expected, slides))
        result = evaluate(program, data, screen_doc=screen_doc, pptx=args.pptx,
                          source=args.source, fuel=args.fuel, scope=args.scope)
        receipt.update(result)
        rows, content, status = result["checks"], result["content_logic"], result["status"]
        errors = [row for row in rows if not row["passed"]]
        ranges, comparisons = result["numeric_ranges"], result["comparison_targets"]
        paper_checks = {k:result[k] for k in ("numeric_ranges","comparison_targets","evidence_scope")}
        for row in errors:
            print(f"FAIL {row['path']} ({row['op']}): {row['detail']} {row.get('proof', '')}")
        for check_name, audit in paper_checks.items():
            for row in audit["checks"]:
                if row["status"] != "verified":
                    label = "FAIL" if row["status"] == "contradiction" else "REVIEW"
                    print(f"{label} {check_name} {row.get('from')}→{row.get('to')}: "
                          f"「{row.get('claim', '')}」{row['reason']}")
        for diagnostic in content["graph_issues"] + content["errors"]:
            print(f"{diagnostic.get('code')}: {diagnostic.get('path') or diagnostic.get('line')} "
                  f"{diagnostic.get('message')} {diagnostic.get('hint', '')}")
        for statement in content["statements"]:
            if statement.get("status") in ("failed", "inconclusive"):
                print(f"{statement['status'].upper()} source:{statement.get('line')} "
                      f"{statement.get('name', '')} {statement.get('detail', '')}")
        code = {"passed": 0, "failed": 1, "invalid": 2, "inconclusive": 3}[status]
        print(f"{status.upper()} | {len(expected)} pages | {len(rows)} contract checks | "
              f"{len(content['statements'])} logic statements | {content['mode']} | "
              f"ranges {ranges['verified_count']} verified, {ranges['contradiction_count']} failed, "
              f"{ranges['review_count']} review, {ranges['unobserved_pairs']} pairs unobserved | "
              f"comparisons {comparisons['verified_count']} verified, {comparisons['contradiction_count']} failed, "
              f"{comparisons['review_count']} review, {comparisons['unobserved_pairs']} pairs unobserved")
    except (InputError, KeyError, TypeError, AttributeError, OSError, ValueError, BadZipFile, ParseError) as exc:
        print(f"INPUT: {exc}", file=sys.stderr)
        receipt["error"] = str(exc)
        receipt["status"] = "invalid"
    if getattr(args, "receipt", None):
        try:
            save(args.receipt, receipt)
        except OSError as exc:
            print(f"OUTPUT {args.receipt}: {exc}", file=sys.stderr)
            return 2
    return code


if __name__ == "__main__":
    sys.exit(main())
