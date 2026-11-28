"""Identify a jump from a general verification question to a single illustrative case."""
import re


GENERAL = r"分布|概率规律|总体|平均(?:值|性能|耗时|代价)|成功率|误差界|最坏情况|复杂度上界|普遍性|所有输入"
TASK = r"检验|验证|判断|证明|核对|考察|估计|推导"
QUESTION = re.compile(rf"(?:{TASK}).{{0,26}}?(?:{GENERAL})|(?:{GENERAL}).{{0,16}}?(?:如何|怎样|是否).{{0,8}}?(?:{TASK})")
EXAMPLE = re.compile(r"(?:一个|单个|一次|一条|一组|单条|单次).{0,12}?(?:轨迹|样例|算例|示例|演算|观测记录|运行记录)|(?:举例|算例|手算示例|手算一例)")
DEFER = re.compile(rf"(?:再|下一页|随后|之后|接着|后文).{{0,16}}?(?:{TASK}|汇总|测量).{{0,22}}?(?:{GENERAL})")
GENERAL_CUE = re.compile(GENERAL)
LIMIT = re.compile(r"仅以此例|只说明|仅说明|先用.{0,10}说明|先辨认|先看清|反例")
FOLLOW = re.compile(r"推导|证明|由此|所以|因此|连乘|样本|汇总|均值|定理|测得|重复试验|[=≤≥]")


def audit_screen(display):
    rows = []
    ids = list(display)
    for index, (a, b) in enumerate(zip(ids, ids[1:])):
        goals = [line for line in display[a] if QUESTION.search(line)]
        examples = [line for line in display[b] if EXAMPLE.search(line)]
        if not goals or not examples:
            continue
        goal = goals[-1]
        if "反例" in goal and any("反例" in line for line in display[b]):
            continue
        cues = {m.group() for m in GENERAL_CUE.finditer(goal)}
        promises = [line for line in (*display[a], *display[b]) if DEFER.search(line)]
        # A signposted example is allowed. The later page must still return to the named task.
        later = next((pid for pid in ids[index + 2:]
                      if any(any(c in line for c in cues) and FOLLOW.search(line) for line in display[pid])), None)
        separated = any(LIMIT.search(line) for line in (*display[a], *display[b]))
        if promises and later and separated:
            continue
        rows.append({"from": a, "to": b, "status": "needs_review", "origin": "screen_lexical",
                     "before": goal, "claim": examples[0],
                     "reason": "前页提出一般性检验，后页出现单个算例或轨迹。核对例子解释什么，以及哪一页提供整体证据。"})
    return rows
