"""Replay an independent review of a frozen screen inventory (no author contract needed)."""
import argparse
from collections import Counter
from pathlib import Path
import sys

from transition_screen import (InputError, adjacent, array, contains, digest, indexed_edges,
                               norm, obj, present, projected, read, save, screens, string)


AXES = ("object", "metric", "denominator", "stage")
DIMENSIONS = ("handoff", "discrimination", *AXES, "return")
KINDS = {"inference", "parallel", "navigation", "expansion", "sequence", "return"}
VERDICTS = {"supported", "gap", "not_applicable", "unassessed"}


def facts_report(observations, screen, display):
    """No access to reviewer verdicts. Values are analyst codes, quotes must be reproducible."""
    known = observations.get("contexts", {})
    returns = observations.get("returns", {})
    for pid, row in obj(known, "observations.contexts").items():
        if pid not in screen:
            raise InputError(f"unknown observed page: {pid}")
        for axis, fact in obj(row, pid).items():
            if axis not in (*AXES, "role"):
                raise InputError(f"{pid}: unknown observation {axis}")
            fact = obj(fact, f"{pid}.{axis}")
            if not string(fact.get("value")) or not present(screen[pid], fact.get("quote")):
                raise InputError(f"{pid}.{axis}: missing code or unlocated source quote")
            if display is not None and not present(display[pid], fact["quote"]):
                raise InputError(f"{pid}.{axis}: observation missing in PPTX")
    order = list(screen)
    for pid, mark in obj(returns, "observations.returns").items():
        mark = obj(mark, f"return {pid}")
        earlier = mark.get("page")
        if pid not in screen or not string(earlier) or earlier not in screen or order.index(earlier) >= order.index(pid)-1:
            raise InputError(f"{pid}: return must reference a non-adjacent earlier page")
        for page, key in ((pid, "quote"), (earlier, "prior_quote")):
            if not present(screen[page], mark.get(key)) or (display is not None and not present(display[page], mark.get(key))):
                raise InputError(f"{page}: could not locate return quote {key}")

    result = []
    for a, b in adjacent(screen):
        left, right = known.get(a, {}), known.get(b, {})
        row = {"from": a, "to": b, "axes": {}, "timeline": "unassessed", "return": "unassessed"}
        for axis in AXES:
            l, r = left.get(axis), right.get(axis)
            result_axis = {"status": "unassessed"}
            if l and r:
                result_axis = {"before": l, "after": r}
                if norm(l["value"]) == norm(r["value"]):
                    result_axis["status"] = "same_coded_value"
                else:
                    # A shared sentence is a cue to inspect, never a semantic approval.
                    lines = display[b] if display is not None else screen[b]
                    candidates = [s for s in lines if contains(s, l["quote"]) and contains(s, r["quote"])]
                    result_axis.update(status="changed", linkage="screen_link_candidate" if candidates else "needs_review",
                                       matching_lines=candidates)
            row["axes"][axis] = result_axis
        if "role" in left and "role" in right:
            l, r = norm(left["role"]["value"]), norm(right["role"]["value"])
            row["timeline"] = "method_to_result" if l == "method" and r == "result" else "other_coded_roles"
        if b in returns:
            row["return"] = {"status": "earlier_reference", **returns[b]}
        result.append(row)
    return result


def audit(screen, review, observations=None, display=None):
    automatic = facts_report(obj(observations if observations is not None else {}, "observations"), screen, display)
    reviews = indexed_edges(obj(review, "review").get("edges", []), screen, strict=False)
    rows, counts = [], Counter()
    for a, b in adjacent(screen):
        edge = reviews.get((a, b), {})
        kind = edge.get("kind")
        if kind is not None and (not string(kind) or kind not in KINDS):
            raise InputError(f"{a}->{b}: unknown relation {kind}")
        checks = {}
        for check in array(edge.get("checks", []), f"{a}->{b}.checks"):
            check = obj(check, f"{a}->{b}.check")
            dim, verdict = check.get("dimension"), check.get("verdict")
            if not string(dim) or dim not in DIMENSIONS or dim in checks:
                raise InputError(f"{a}->{b}: duplicate or unknown dimension {dim}")
            if not string(verdict) or verdict not in VERDICTS:
                raise InputError(f"{a}->{b}.{dim}: unknown verdict")
            if verdict != "unassessed" and not string(check.get("reason")):
                raise InputError(f"{a}->{b}.{dim}: reviewer rationale missing")
            located = set()
            for anchor in array(check.get("anchors", []), "anchors"):
                anchor = obj(anchor, "anchor")
                pid, quote = anchor.get("page"), anchor.get("quote")
                if not string(pid) or pid not in screen or not present(screen[pid], quote):
                    raise InputError(f"{a}->{b}.{dim}: unlocated screen quote at {pid}: {quote}")
                if pid not in (a, b) and (dim != "return" or list(screen).index(pid) >= list(screen).index(a)):
                    raise InputError(f"{a}->{b}.{dim}: unrelated anchor page {pid}")
                if display is not None and not present(display[pid], quote):
                    raise InputError(f"{a}->{b}.{dim}: excerpt missing in PPTX at {pid}: {quote}")
                located.add(pid)
            if verdict in ("supported", "gap") and not {a, b} <= located:
                raise InputError(f"{a}->{b}.{dim}: reviewer verdict needs both endpoint excerpts")
            checks[dim] = check
        for dim in DIMENSIONS:
            checks.setdefault(dim, {"dimension": dim, "verdict": "unassessed"})
            counts[checks[dim]["verdict"]] += 1
        verdicts = {x["verdict"] for x in checks.values()}
        status = "reviewed_gap" if "gap" in verdicts else "partially_assessed" if "unassessed" in verdicts else "reviewed"
        rows.append({"from": a, "to": b, "kind": kind, "status": status, "checks": checks})
    return {"mode": "legacy_audit", "completed": True, "passed": None, "page_count": len(screen),
            "automatic_observations": automatic, "independent_review": rows, "review_counts": dict(counts)}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--legacy-screen", required=True, type=Path)
    ap.add_argument("--review", type=Path)
    ap.add_argument("--observations", type=Path)
    ap.add_argument("--pptx", type=Path)
    ap.add_argument("--receipt", required=True, type=Path)
    args = ap.parse_args()
    inputs = [p for p in (args.legacy_screen, args.review, args.observations, args.pptx, Path(__file__),
                           Path(__file__).with_name("transition_screen.py")) if p is not None]
    if args.receipt.resolve() in {p.resolve() for p in inputs}:
        ap.error("receipt cannot overwrite evidence or implementation")
    hashes = {}
    try:
        hashes = {str(p.resolve()): digest(p) for p in inputs}
        screen = screens(obj(read(args.legacy_screen), "screen").get("pages"), legacy=True)
        display = projected(args.pptx, screen) if args.pptx else None
        observations = read(args.observations) if args.observations else None
        result = audit(screen, read(args.review) if args.review else {}, observations, display)
        status = 0
    except Exception as error:
        result = {"mode": "legacy_audit", "completed": False, "passed": None,
                  "errors": [f"{type(error).__name__}: {error}"]}
        status = 2
    result["hashes"] = hashes
    save(args.receipt, result)
    print("legacy_audit", result.get("review_counts", result.get("errors")))
    return status


if __name__ == "__main__":
    sys.exit(main())
