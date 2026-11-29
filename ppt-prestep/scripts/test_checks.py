"""Portable behavior tests; two real papers plus one-fault-at-a-time controls."""
import copy
import sys
sys.dont_write_bytecode=True
from check_plan import ROOT, read, validate, mermaid
from checks.baseline_values import matches_reading

def main():
    profile=read(ROOT/"profiles/default.json")
    seed=read(ROOT/"examples/primes.json")
    other=read(ROOT/"examples/same-stats.json")
    for plan in [seed,other]:
        assert not validate(plan,profile),plan['paper']
        assert "flowchart TD" in mermaid(plan) and "-.->" in mermaid(plan)
    def run(label, change, code):
        doc=copy.deepcopy(seed)
        change(doc)
        errors=validate(doc,profile)
        assert any(x.startswith(code+":") for x in errors),(label,errors)
        print("caught",code,label)
    run("遗漏重要性",lambda d:d["answers"]["Q1"].pop("重要性"),"ANSWER")
    run("方法总览缺失",lambda d:d["answers"]["Q3"].pop("方法总览"),"ANSWER")
    run("定义前使用",lambda d:d["pages"][0]["blocks"][0].update(uses=["mod"]),"BEFORE_DEF")
    run("前置结构页只讲到别的组件",lambda d:d["pages"][2]["handoffs"][0].update(term="mod"),"HANDOFF")
    run("没有翻页理由",lambda d:d["pages"][1]["incoming"].pop("reason"),"TRANSITION")
    run("局部关系两端相同",lambda d:d["pages"][1].update(component_edges=[{"from":0,"to":0,"type":"对比","reason":"伪对比"}]),"COMPONENT_EDGE")
    run("方法失去问题根节点",lambda d:d["claims"]["design"].update(issue="absent"),"CLAIM_ROOT")
    run("先报结果后给指标理由",lambda d:d["evidence"][0].update(page="p2"),"MOTIVATION")
    run("理由只出现在备注",lambda d:d["evidence"][0].update(reason_anchor="备注才有"),"REASON_ANCHOR")
    run("省略对照设置",lambda d:d["evidence"][0].pop("conditions"),"EVIDENCE")
    run("预算不一致",lambda d:d.update(budget=901),"TIME")
    run("用户时长与自洽底稿不符",lambda d:d.update(design={"requirements":[{"id":"talk.seconds","request":"七秒","value":7}]}),"TIME")
    run("外部补充缺少具体依据",lambda d:d["pages"][0]["blocks"][0].update(attribution={"kind":"external","source":"论文","locator":"§2"}),"ATTRIBUTION")
    # Distinguish a valid conceptual predecessor from an unrelated one.
    bridged=copy.deepcopy(seed)
    bridged["pages"][2]["handoffs"]=[{"from":"p1","term":"mod","precursor":"bits"}]
    assert not validate(bridged,profile)
    wrong=copy.deepcopy(bridged)
    wrong["pages"][2]["handoffs"][0]["precursor"]="prime"
    assert any(x.startswith("HANDOFF:") for x in validate(wrong,profile))
    assert any(x.startswith("VISIBLE:") for x in validate(seed,profile,[""]*4))
    print("PASS: 2 domains, valid precursor, 15 negative controls")
    reading={"label":"搬运量","value":2,"unit":"GB"}
    assert matches_reading("搬运量：2 GB，单次前向。",reading)
    for wrong in ("搬运量为2Gb。","搬运量为2GB/s。","搬运量为2 GB per token。","搬运量为2GBps。"):
        assert not matches_reading(wrong,reading),wrong
    rate={**reading,"unit":"GB/s"}
    assert matches_reading("搬运量为2 GB / s。",rate)
    print("PASS: measurement unit, case and denominator controls")

if __name__=="__main__":
    main()
