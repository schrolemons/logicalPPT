"""Discourse patterns for research talks. Roles describe a contribution to an argument.

Role slots state cardinality. Links state semantic dependencies, independent of page order.
A tuple of alternative source roles selects the first role present.
"""
import re

LAYER = {"分句":"paragraph", "页内":"page", "页间":"deck"}
SHARED = {
    "paragraph": "总分 分总 总分总 并列 对比 取舍 流程 因果 推进 论证 问答 例证 说明".split(),
    "page": "总分 分总 总分总 并列 对比 取舍 流程 因果 推进 论证 问答 例证".split(),
    "deck": "总分 分总 总分总 并列 对比 推进 流程 论证 问答 例证 导航".split(),
}

# Choose a pattern by the audience question; optional examples follow their evidenced source.
RECIPES = {
 "要点清单": (("paragraph",), ("清单主题?","要点名+","释义*"), []),
 "方法与结论": (("paragraph","page"), ("主题?","方法","结论"), [("主题","方法","采用方法"),("方法","结论","由方法得到结论")]),
 "判断与边界": (("paragraph","page"), ("当前判断","证据边界"), [("当前判断","证据边界","限制外推")]),
 "要点释义": (("paragraph",), ("要点名","具体含义"), [("要点名","具体含义","释义")]),
 "限制与方向": (("paragraph","page"), ("讨论对象?","当前限制","后续方向"), [("讨论对象","当前限制","限定范围"),("当前限制","后续方向","针对限制")]),
 "并行处理流程": (("paragraph","page"), ("共享环节?","流程总览","处理要点+","流程输出"), [("共享环节","流程总览","提供共同输入"),("流程总览","处理要点","展开处理"),("处理要点","流程输出","共同产出")]),
 "知识基础": (("page","deck"), ("定义","使用方式","方法对比?","具体例子?"),
            [("定义","使用方式","用于任务"),("使用方式","方法对比","比较适用条件"),(("方法对比","使用方式"),"具体例子","代入实例")]),
 "图文对读": (("paragraph","page"), ("图中观察","文字解读"), [("图中观察","文字解读","由可见图形读出含义")]),
 "对照设计": (("paragraph","page"), ("基线名称?","基线做法","对照目的"), [("基线名称","基线做法","介绍基线"),("基线做法","对照目的","确定检验对象")]),
 "实验设置": (("page","deck"), ("实验任务+","共同口径","对比基线+"), [("实验任务","共同口径","统一测量条件"),("共同口径","对比基线","按同一口径比较")]),
 "机制与代价": (("paragraph","page"), ("机制","代价"), [("机制","代价","决定计算成本或适用代价")]),
 "实验解释": (("page","deck"), ("数据","描述","解读"),
            [("数据","描述","读出结果"),("描述","解读","限定结论")]),
 "图表解释": (("page",), ("图表","实验过程","横纵轴说明","关键读数","结论"),
            [("图表","实验过程","追溯实验"),("实验过程","横纵轴说明","标定口径"),
             ("图表","关键读数","定位读数"),("横纵轴说明","关键读数","按轴读图"),("关键读数","结论","限定结论")]),
 "图表读数": (("page","paragraph"), ("图表","读数+"), [("图表","读数","读取图表")]),
 "论文结论": (("page",), ("宏观方法和目标重述","方法再次描述+","评估结果重述","本文核心创新点"),
            [("宏观方法和目标重述","方法再次描述","落实总体方法"),
             ("方法再次描述","评估结果重述","定位受评估的方法"),
             ("方法再次描述","本文核心创新点","归纳创新"),
             ("评估结果重述","本文核心创新点","限定已验证价值")]),
 "挑战与解法": (("page","deck"), ("研究困难","设计选择","作用机制?"),
             [("研究困难","设计选择","针对困难"),("设计选择","作用机制","解释生效条件")]),
 "方法取舍": (("page","paragraph"), ("方法?","做法","优势?","代价"),
            [("方法","做法","落实机制"),("做法","优势","带来收益"),("做法","代价","付出代价")]),
 "概念辨析": (("paragraph",), ("术语","含义","适用条件?"), [("术语","含义","界定含义"),("含义","适用条件","限定范围")]),
 "观察与判断": (("paragraph","page"), ("观测","判断","限定?"), [("观测","判断","据此判断"),("判断","限定","限定结论")]),
 "方法分解": (("page","deck"), ("总体思路","设计分支+"), [("总体思路","设计分支","展开设计")]),
 "关键组件": (("page","deck"), ("方法环节","核心机制"), [("方法环节","核心机制","解释机制")]),
 "分项验证": (("page","deck"), ("待验问题","检验分支+"), [("待验问题","检验分支","检验主张")]),
 "实验归结": (("page","deck"), ("实验依据+","总体结论"), [("实验依据","总体结论","支撑结论")]),
 "研究切入": (("deck",), ("研究要求","既有缺口","本文路线"), [("研究要求","既有缺口","核对已有工作"),("既有缺口","本文路线","针对缺口")]),
 "验证设计": (("deck","page","paragraph"), ("待验主张","检验办法","检验结果?"), [("待验主张","检验办法","选择检验"),("检验办法","检验结果","实施检验")]),
 "贡献与边界": (("deck","page"), ("实验证据+","方法依据*","贡献","适用边界+"), [("方法依据","贡献","形成方法贡献"),("实验证据","贡献","支撑贡献"),("贡献","适用边界","限定范围")]),
}

def allowed(scope):
    return [*SHARED[scope], *(name for name,(layers,_,_) in RECIPES.items() if scope in layers)]

def role_names(name):
    return tuple(x.rstrip("+?*") for x in RECIPES[name][1])

def dependencies(name, members, roles, pairs=None):
    if len(members)!=len(set(members)) or len(members)!=len(roles):
        raise ValueError(f"{name}的成员与角色须逐一对应。")
    bins = {r:[m for m,k in zip(members,roles) if k==r] for r in role_names(name)}
    if any(r not in bins for r in roles):
        raise ValueError(f"{name}含未登记角色，可用：{'、'.join(bins)}。")
    for slot in RECIPES[name][1]:
        count=len(bins[slot.rstrip("+?*")])
        if not (count>=1 if slot.endswith("+") else True if slot.endswith("*") else count<=1 if slot.endswith("?") else count==1):
            raise ValueError(f"{name}的角色“{slot}”数量不符，实际为{count}。")
    repeated={"并行处理流程":"处理要点","要点清单":"要点名","方法分解":"设计分支","分项验证":"检验分支","实验归结":"实验依据"}.get(name)
    if repeated and len(bins[repeated])<2:
        raise ValueError(f"{name}需要至少两个不同的{repeated}。")
    if name=="要点清单":
        actual=list(pairs or [])
        role=dict(zip(members,roles))
        mapping={("清单主题","要点名"):"列出要点",("要点名","释义"):"解释该项"}
        if any((role.get(a),role.get(b)) not in mapping for a,b in actual):
            raise ValueError("要点清单只连接主题至要点名、要点名至本项释义。")
        if any(sum(b==detail for _,b in actual)!=1 for detail in bins["释义"]):
            raise ValueError("每条释义必须且只能归属一个要点。")
        if bins["清单主题"] and any((bins["清单主题"][0],item) not in actual for item in bins["要点名"]):
            raise ValueError("清单主题须覆盖所有要点名。")
        return {(a,b,mapping[role[a],role[b]]) for a,b in actual}
    if name=="知识基础" and pairs is not None:
        types={("定义","使用方式"):"用于任务",("使用方式","具体例子"):"代入实例",
               ("方法对比","具体例子"):"代入实例",("使用方式","方法对比"):"比较适用条件",
               ("具体例子","方法对比"):"比较实例中的方法",("定义","具体例子"):"代入实例"}
        role=dict(zip(members,roles))
        actual=set(pairs)
        if any((role.get(a),role.get(b)) not in types for a,b in actual):
            raise ValueError("知识基础含角色无从承接的边。")
        head=bins["定义"][0];visited={head}
        for m in members:
            visited.update(b for a,b in actual if a in visited)
        if visited!=set(members) or any(sum(b==m for _,b in actual)!=1 for m in members if m!=head):
            raise ValueError("知识基础各块须承接定义、相应的使用方式或已展示的例子与比较，逐支可达。")
        return {(a,b,types[role[a],role[b]]) for a,b in actual}
    edges=set()
    for src,target,verb in RECIPES[name][2]:
        if isinstance(src,tuple):
            src=next((r for r in src if bins[r]),src[-1])
        edges.update((a,b,verb) for a in bins[src] for b in bins[target])
    return edges

def check_instance(scope,name,bindings,pairs):
    if name not in allowed(scope):
        raise ValueError(f"{scope}层不接受“{name}”，可用：{'、'.join(allowed(scope))}。")
    if name not in RECIPES:
        return
    expected={(a,b) for a,b,_ in dependencies(name,[v['node'] for v in bindings],[v['role'] for v in bindings],pairs)}
    if expected != set(pairs):
        missing=sorted(expected-set(pairs));extra=sorted(set(pairs)-expected)
        raise ValueError(f"{name}的角色与连线不符。缺边 {missing}，多余边 {extra}。")

def experiment_evidence(bindings, nodes, text):
    """Check observable evidence and explicit units. Interpretation remains a semantic review."""
    by_role={b["role"]:b["node"] for b in bindings}
    is_chart="图表" in by_role
    source_role, readout_role, result_role = (
        ("图表","关键读数","结论") if is_chart else ("数据","描述","解读")
    )
    src=nodes[by_role[source_role]]
    components=[src,*src.get("components",[])]
    figure=any(c.get("figures") or c.get("tables") or c.get("ui",{}).get("figure") for c in components)
    if is_chart and not figure:
        raise ValueError("图表解释须绑定实际展示的图表。")
    raw=text(src)
    if not figure and not re.search(r"\d",raw) and not src.get("observation"):
        raise ValueError("实验解释的数据角色须指向实际图表、数字或可定位的观测记录。")
    def metrics(value):
        return {k for k,pat in (("时间",r"耗时|用时|延迟|毫秒|\d\s*秒"),("成功率",r"成功率"),("准确率",r"准确率")) if re.search(pat,value)}
    a=metrics(text(nodes[by_role[readout_role]]))
    b=metrics(text(nodes[by_role[result_role]]))
    if a and b and not a & b:
        raise ValueError(f"读数与结论改换了指标：{sorted(a)} → {sorted(b)}。")
