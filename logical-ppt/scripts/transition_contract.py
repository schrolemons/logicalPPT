"""Replay authored argument edges against storyboard blocks or actual slide paragraphs."""
import math
from transition_screen import (InputError, adjacent, array, contains, indexed_edges, norm,
                               obj, present, screens, string)
from verify_transitions import AXES, KINDS


ROLES = {"setup", "navigation", "method", "result", "discussion", "summary", "other"}


def comparable(a, b):
    return string(a) and string(b) and norm(a) != norm(b)


def joint(lines, *quotes):
    return all(string(q) for q in quotes) and any(all(contains(line, q) for q in quotes) for line in lines)


def explanatory(cue, terms):
    """Reject receipts whose purported explanation consists entirely of copied labels."""
    if not string(cue):
        return False
    rest = norm(cue)
    for term in sorted((norm(t) for t in terms if string(t)), key=len, reverse=True):
        rest = rest.replace(term, "")
    return any(c.isalnum() for c in rest)


class EdgeCheck:
    def __init__(self, pair, edge, inventory, contexts):
        self.a, self.b = pair
        self.edge, self.inventory, self.ctx = edge, inventory, contexts
        self.left, self.right = inventory[self.a], inventory[self.b]
        self.errors = []

    def need(self, yes, code, message):
        if not yes:
            self.errors.append(f"BRIDGE_{code}: {self.a}→{self.b} {message}")
        return bool(yes)

    def inference(self):
        e = self.edge
        gap = e.get("gap")
        self.need(present(self.left+self.right, gap), "GAP", "未解的问题没有定位到两端屏显")
        spec = obj(e.get("test"), "test")
        criterion = spec.get("criterion")
        self.need(present(self.right, criterion), "CRITERION", "下一页没有给出所用判据")
        self.need(comparable(gap, criterion), "GAP", "未解问题与判据需要可区分的屏显内容")
        focus = e.get("focus", self.ctx[self.a]["object"])
        if isinstance(focus, dict):
            old, new, mapping = (focus.get(k) for k in ("from", "to", "map"))
            self.need(comparable(old, new) and contains(mapping, old) and contains(mapping, new)
                      and explanatory(mapping, (old, new)) and present(self.left+self.right, mapping),
                      "FOCUS", "更名或换读数时，要能定位到两个称呼的对应说明")
        else:
            old = new = focus
        self.need(contains(e.get("before"), old) and contains(gap, old) and joint(self.right, new, criterion),
                  "FOCUS", "前页交出材料、尚未解决的问题与后页判据缺少可定位的共同待判对象")
        branches = array(spec.get("branches"), "test.branches")
        unique_when, unique_then, unique_cues = set(), set(), set()
        for branch in branches:
            branch = obj(branch, "branch")
            when, then, cue = (branch.get(k) for k in ("when", "then", "cue"))
            if not self.need(all(string(t) for t in (when, then, cue)), "TEST", "判别分支缺可观察条件或解释"):
                continue
            self.need(comparable(when, then) and contains(cue, when) and contains(cue, then)
                      and explanatory(cue, (when, then)) and present(self.right, cue),
                      "DECISION", f"后页没有定位到把「{when}」对应到「{then}」的判别句")
            unique_when.add(norm(when))
            unique_then.add(norm(then))
            unique_cues.add(norm(cue))
        self.need(len(branches) >= 2 and len(unique_when) == len(branches)
                  and len(unique_then) == len(branches) and len(unique_cues) == len(branches),
                  "DISCRIMINATION", "两种解释需对应不同的可观察情况及分支句")

    def structure(self, kind, l):
        if kind == "sequence":
            product, action, use = (l.get(k) for k in ("product", "action", "use"))
            self.need(present(self.left, action) and present(self.right, use) and comparable(action, use)
                      and contains(action, product) and contains(use, product)
                      and explanatory(action, [product]) and explanatory(use, [product]),
                      "SEQUENCE", "前页产物在后页如何接收或使用，需能从两个不同的句子复核")
        elif kind == "parallel":
            axis, first, second = (l.get(k) for k in ("axis", "first", "second"))
            self.need(comparable(first, second) and comparable(axis, first) and comparable(axis, second)
                      and joint(self.left, axis, first) and joint(self.right, axis, second),
                      "PARALLEL", "两端需在同一比较轴分别呈现两个不同的成员")
        elif kind == "navigation":
            menu_side, items, selected = l.get("menu"), array(l.get("items"), "link.items"), l.get("selected")
            source, target = (self.a, self.b) if menu_side == "from" else (self.b, self.a)
            self.need(menu_side in ("from", "to") and self.ctx[source]["role"] == "navigation"
                      and all(string(i) for i in items) and len({norm(i) for i in items}) >= 2
                      and selected in items and all(present(self.inventory[source], i) for i in items)
                      and present(self.inventory[target], selected),
                      "NAVIGATION", "目录要列出不同条目，展开的一项也要出现在内容页")
        elif kind == "expansion":
            direction, whole, part, cue = (l.get(k) for k in ("direction", "whole", "part", "cue"))
            a, b = (whole, part) if direction == "narrow" else (part, whole)
            self.need(direction in ("narrow", "widen") and comparable(whole, part) and present(self.left, a)
                      and present(self.right, b) and present(self.left+self.right, cue)
                      and contains(cue, whole) and contains(cue, part) and explanatory(cue, (whole, part)),
                      "SCOPE", "两端要显示总范围与子范围及二者的包含关系")
        elif kind == "return":
            target, prior, addition, cue = (l.get(k) for k in ("target", "prior", "addition", "cue"))
            ids = list(self.inventory)
            earlier = string(target) and target in ids and ids.index(target) < ids.index(self.a)
            self.need(earlier and present(self.inventory[target], prior) and comparable(prior, addition)
                      and contains(cue, prior) and contains(cue, addition) and present(self.right, cue)
                      and explanatory(cue, (prior, addition)),
                      "RETURN", "讨论要指向更早页，并显示新信息怎样回应此前内容")
            declared = self.ctx[self.b].get("revisits")
            if declared is not None:
                self.need(declared == target, "RETURN", "返回页ID与讨论对象登记不一致")

    def axes(self):
        changes = obj(self.edge.get("changes", {}), "changes")
        for key in changes:
            self.need(key in AXES, "CHANGE", f"未知变化维度{key}")
        for axis in AXES:
            old, new = self.ctx[self.a][axis], self.ctx[self.b][axis]
            if (old is None and new is None) or (string(old) and string(new) and norm(old) == norm(new)):
                self.need(axis not in changes, "CHANGE", f"{axis}登记取值相同却声明切换")
                continue
            change = obj(changes.get(axis, {}), f"changes.{axis}")
            cue, why = change.get("cue"), change.get("why")
            terms = [v for v in (old, new) if v is not None]
            self.need((old is None or present(self.left, old)) and (new is None or present(self.right, new))
                      and present(self.right, cue) and all(contains(cue, t) for t in terms)
                      and contains(cue, why) and explanatory(why, terms),
                      "CHANGE", f"{axis}由「{old}」转到「{new}」，接收页须显示范围变化及理由")

    def run(self, method_result):
        e, kind = self.edge, self.edge.get("kind")
        if not self.need(string(kind) and kind in KINDS, "KIND", "未知转场用途"):
            return
        self.need(present(self.left, e.get("before")), "BEFORE", "前页已提供的材料无法定位")
        self.need(present(self.right, e.get("after")), "AFTER", "后页承接材料无法定位")
        bctx, actx = self.ctx[self.b], self.ctx[self.a]
        if kind == "inference":
            self.inference()
        else:
            self.structure(kind, obj(e.get("link"), "link"))
        self.axes()
        old_clock, new_clock = actx.get("clock"), bctx.get("clock")
        comparable_clock = old_clock and new_clock and old_clock["track"] == new_clock["track"]
        rewind = old_clock and new_clock and (not comparable_clock or new_clock["order"] < old_clock["order"])
        if method_result or rewind or "timeline" in e:
            timeline = obj(e.get("timeline", {}), "timeline")
            if timeline.get("mode") == "direct":
                measure, result = timeline.get("measure"), timeline.get("result")
                same_basis = all(actx[k] == bctx[k] for k in ("object", "metric", "denominator"))
                self.need(not rewind and (actx["stage"] == bctx["stage"] or comparable_clock)
                          and same_basis and string(actx["object"]) and measure == actx["metric"]
                          and present(self.left, measure) and contains(result, measure)
                          and explanatory(result, [measure]) and present(self.right, result),
                          "TIMELINE", "直接读数须承接已定义的同一对象、指标和分母，并有对应的后页结果")
            elif timeline.get("mode") == "static":
                basis, reading = timeline.get("basis"), timeline.get("reading")
                self.need(not rewind and present(self.left, basis) and contains(reading, basis)
                          and explanatory(reading, [basis]) and present(self.right, reading),
                          "TIMELINE", "无时间顺序的证明或比较需显示前页给出的判据如何落在后页")
            else:
                reset, start, end = (timeline.get(k) for k in ("reset", "baseline", "endpoint"))
                self.need(timeline.get("mode", "reset") == "reset" and comparable(start, end)
                          and contains(reset, start) and contains(reset, end)
                          and (not rewind or contains(reset, new_clock["anchor"]))
                          and explanatory(reset, (start, end)) and present(self.right, reset),
                          "TIMELINE", "回到起点或转换读图范围时，后页需显示从哪里读起及读到哪里")
        ids = list(self.inventory)
        earlier = ids[:ids.index(self.a)]
        # A discussion that switches back to an earlier subject should expose the reference.
        repeated = (bctx["role"] == "discussion" and string(bctx["object"]) and
                    bctx["object"] != actx["object"] and any(self.ctx[p]["object"] == bctx["object"] for p in earlier))
        if repeated or bctx.get("revisits") is not None:
            self.need(kind == "return", "RETURN", "已识别出回到较早页的讨论，需要可追溯的回指")


def replay(plan, display=None):
    """Return edge-level mechanical evidence. Exceptions are converted at the CLI boundary."""
    inventory = screens(plan.get("pages"))
    if display is not None and list(display) != list(inventory):
        raise InputError("actual slides differ from storyboard order/count")
    source = inventory if display is None else display
    contract = obj(plan.get("transition_contract"), "transition_contract (required for new work)")
    if type(contract.get("version")) is not int or contract["version"] != 1:
        raise InputError("unsupported transition_contract.version")
    contexts = obj(contract.get("contexts"), "transition_contract.contexts")
    if set(contexts) != set(inventory):
        raise InputError("contexts must cover every slide exactly")
    method_pages = {v.get("method_page") for v in plan.get("claims", {}).values()}
    evidence_pages = {v.get("page") for v in plan.get("evidence", [])}
    edges = indexed_edges(contract.get("edges"), inventory)
    incoming = {b:edge for (a,b),edge in edges.items()}
    for pid, row in contexts.items():
        row = obj(row, pid)
        if not string(row.get("role")) or row["role"] not in ROLES:
            raise InputError(f"{pid}: unknown presentation role")
        if any(axis not in row or (row[axis] is not None and not string(row[axis])) for axis in AXES):
            raise InputError(f"{pid}: explicitly code {AXES}; null means this scope is inactive")
        if (row["role"] in ("method", "result", "discussion") or pid in method_pages | evidence_pages) and not string(row["object"]):
            raise InputError(f"{pid}: substantive method/result/discussion needs a visible study object")
        for axis in AXES:
            if row[axis] is not None and not present(source[pid], row[axis]):
                raise InputError(f"{pid}.{axis}: scope value is not on screen: {row[axis]}")
        if row.get("criterion") is not None and not present(source[pid], row["criterion"]):
            raise InputError(f"{pid}: declared criterion is missing on screen")
        if pid in evidence_pages or row["role"] == "result":
            edge = incoming.get(pid, {})
            test = obj(edge.get("test", {}), "test")
            timeline = obj(edge.get("timeline", {}), "timeline")
            candidates = [row["metric"], row.get("criterion"), test.get("criterion"), timeline.get("basis")]
            if not any(present(source[pid], value) for value in candidates):
                raise InputError(f"{pid}: result needs a visible measure, criterion or applicability condition")
        clock = row.get("clock")
        if clock is not None:
            clock = obj(clock, f"{pid}.clock")
            order = clock.get("order")
            if (not string(clock.get("track")) or type(order) not in (int, float)
                    or not math.isfinite(order) or not present(source[pid], clock.get("anchor"))):
                raise InputError(f"{pid}: clock requires a track, finite position and visible timepoint")
        if row.get("revisits") is not None:
            target = row["revisits"]
            if not string(target) or target not in inventory or list(inventory).index(target) >= list(inventory).index(pid)-1:
                raise InputError(f"{pid}: revisits requires a non-adjacent earlier slide")
    rows = []
    for a, b in adjacent(inventory):
        check = EdgeCheck((a, b), edges[a, b], source, contexts)
        method = (a in method_pages or contexts[a]["role"] == "method")
        result = (b in evidence_pages or contexts[b]["role"] == "result")
        try:
            check.run(method and result)
        except InputError as exc:
            check.errors.append(f"BRIDGE_SCHEMA: {a}→{b} {exc}")
        rows.append({"from": a, "to": b, "kind": edges[a, b].get("kind"), "errors": check.errors,
                     "status": "failed" if check.errors else "witnesses_matched"})
    return rows
