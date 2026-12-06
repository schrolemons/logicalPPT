"""Closed relation vocabulary and questionnaire parts for the logic tree."""
# Match answer slots to the actual question, including when the form is reordered.
QUESTION_PARTS = {
    "需要预先知道哪些概念？":
        ("必备概念",),
    "为了讲清问题、方法和实验，本论文的最小词库、图库是什么？":
        ("最小词库", "图库"),
    "【背景】这篇论文面对的实际场景是什么？举出一个实际需求它的例子，说明其必要性。":
        ("实际场景", "实际需求例子", "必要性"),
    "如果只用一句话介绍本文的宏观思路，作者打算怎么做（结合一个形象例子）？":
        ("一句话宏观思路", "说明思路的形象例子"),
    "作者做这份研究的动机是什么，也就是说受到了什么启发？":
        ("研究动机或启发来源",),
    "【领域的目标和总体挑战】这个大领域想实现什么能力，解决什么宏观问题？":
        ("领域目标", "宏观问题或总体挑战"),
    "【研究问题】本文把大问题收窄到了哪些研究目标（小问题）？":
        ("具体研究目标",),
    "【重要性】如果这些小问题没有解决，实际任务会受到什么影响？":
        ("未解决小问题对实际任务的影响",),
    "为了说明本文的设计选择，需要比较哪些已有路线，为什么选择它们？":
        ("已有路线", "选择依据"),
    "对上面提到的路线，它大概是如何实现的，解决了什么问题？在哪些条件下受到限制？":
        ("逐路线做法", "逐路线解决的问题", "逐路线受限条件"),
    "【创新点】作者针对上面提到的哪些限制，做了什么有效改变？":
        ("改进所针对的限制", "具体改变及其作用"),
    "【本文选取的挑战】接着上一节指出的“改变”，会遇到哪些对应技术挑战/难点？":
        ("改变对应的技术难点",),
    "系统如何从输入得到输出，哪些步骤解决了前述难点？":
        ("系统输入", "处理步骤", "系统输出", "步骤如何解决前述难点"),
    "系统中最值得展开、最关键的是哪几个组件，或算法中的某项判断？":
        ("关键组件或算法判断", "关键性"),
    "实验实际选用了哪些基线？如果有不同于part3介绍的路线的特征，请说明。":
        ("实际对比基线", "与已有路线的差异（如有）"),
    "实验在哪些任务、环境下开展？":
        ("实验任务", "实验环境"),
    "对每个重要实验，作者想检验哪项主张？为什么选这个基线、指标和条件？":
        ("逐实验所检验主张", "选基线的理由", "选指标的理由", "选条件的理由"),
    "结果是什么？从哪张图表读出来？结果支持什么判断，这个判断在哪些条件下成立？":
        ("实验结果", "图表位置", "支持的判断", "成立条件"),
    "【主要发现】再次总结思路，综合实验、观察或理论分析，本文对研究问题给出了什么答案？":
        ("思路概括", "研究问题的答案", "支持答案的实验、观察或理论依据"),
    "【不足】作者明确指出了哪些局限？针对这些局限，作者提出了什么后续方向？":
        ("作者指出的局限", "对应后续方向"),
    "基于论文本身，还有什么需要补充的个人思考？":
        ("个人思考及论文依据",),
}

# Only these follow-up answers require another answer as context for semantic review.
ANSWER_CONTEXT = {
    "改进所针对的限制": ("逐路线受限条件",),
    "改变对应的技术难点": ("具体改变及其作用",),
    "步骤如何解决前述难点": ("改变对应的技术难点", "处理步骤"),
    "与已有路线的差异（如有）": ("逐路线做法", "实际对比基线"),
    "研究问题的答案": ("具体研究目标", "支持的判断"),
    "支持答案的实验、观察或理论依据": ("具体研究目标",),
}

# N and V tokens carry IDs. Other surface words come from the unmarked text tokens.
GRAMMAR = {
 "动作":("n v n",),
 "交接":("n n v n","n v n n"),
 "变换":("n v n","n n v n"),
 "定义":("n v n",),
 "条件":("n n v n","n v n n v n"),
 "状态":("n v",),
 "比较":("n v n n","n n v n","n n v"),
 "论据":("n v n","n n v n"),
 "并列动作":("n v n v n","n v n n v n"),
}
VERB_CLASSES=("精确","广泛")
VAGUE_ACTIONS=frozenset(("处理","进行","采用","做","涉及","优化","提升","提高","赋能","实现","支持","使用","拥有"))

# Untagged spans may contain function words, punctuation and numerals.
# Technical qualifiers, metrics and condition objects belong in the noun inventory.
FUNCTION_WORDS=(
 "即使","只有","只要","惟有","除非","尽管","一旦","当","如果","若","则","就","时","且","并且","并",
 "也","均","都","分别","共同","各自","直接","间接","依次","随后","同时","先","再","后","前","才","仍",
 "以及","或者","或","而","但是","但","不过","因此","所以","由此","为此","于是","其中","最终","首先","例如",
 "对此","因为","由于","对于","以便","从而","仅","只","越","更","较","最","至少","至多","约","可能",
 "能","能够","可以","会","将要","不会","不能","无法","未","没有","不","无","为","算作","之一",
 "把","被","跟","和","与","比","向","往","到","至","从","由","以","按","对","用","给","于","在","将",
 "的","地","得","了","着","过","所","其","每","此","本","各","另","该","一个","一项","一次","两次","之间",
)

# Layout: ordered roles; topology; typed edge or tuple for the two sides of sum/split/sum.
# A starred role is repeatable. Each collection owns the complete edge set.
PATTERNS={
 "paragraph":{
  "总起例证归纳":(("总起","例证","归纳"),"chain",("例证","归纳")),
  "总分":(("总","分+"),"fan_out","展开"),
  "分总":(("分+","总"),"fan_in","汇总"),
  "并列":(("要点+ ",),"chain","并列"),
  "对比":(("对照+ ",),"chain","对比"),
  "推演":(("前提","过程*","结论"),"chain","推演"),
  "因果":(("原因","结果"),"chain","因果"),
 },
 "page":{
  "对比归结":(("方向+","归结"),"fan_in","回应"),
  "总分":(("总","分+"),"fan_out","展开"),
  "分总":(("分+","总"),"fan_in","汇总"),
  "并列":(("组件+ ",),"chain","并列"),
  "交接":(("输入","过程*","输出"),"chain","交接"),
  "证据支撑":(("证据+","判断"),"fan_in","支撑"),
 },
 "deck":{
  "总分":(("总","分+"),"fan_out","展开"),
  "总分总":(("总","分+","总结"),"fan_both",("展开","汇总")),
  "分总":(("分+","总结"),"fan_in","汇总"),
  "并列":(("单元+ ",),"chain","并列"),
  "对比":(("对照+ ",),"chain","对比"),
  "推演":(("前提","阶段*","结论"),"chain","推演"),
  "设问作答":(("设问","回答"),"chain","回应"),
  "定位":(("导航","本节"),"chain","定位"),
 },
}
# Shared shapes complement role-specific patterns for each level.
# Existing named grammars retain their historical role spellings.
CANVAS_RULES={
 "总分":(("类别总起","分项+"),"fan_out","展开"),
 "分总":(("分项依据+","归纳结论"),"fan_in","归纳"),
 "总分总":(("类别总起","分项+","归纳结论"),"fan_both",("展开","归纳")),
 "对比":(("类别总起","对比方向+","比较结论"),"fan_both",("展开","归纳")),
 "取舍":(("方法描述","优点?","局限性"),"fan_out","说明"),
 "流程":(("输入","处理步骤*","输出"),"chain","交接"),
 "因果":(("原因","条件*","结果"),"chain","推导"),
 "推进":(("推进对象","步骤+"),"chain","推进"),
 "并列":(("并列成员+",),"chain","并列"),
 "论证":(("研究主张","依据+","结论"),"fan_both",("检验","支持")),
 "说明":(("说明对象","解释+","补充说明*"),"fan_out","说明"),
 "问答":(("提出问题","回答"),"chain","回应"),
 "例证":(("一般判断","具体例子+","归纳"),"fan_both",("例证","归纳")),
 "导航":(("入口","主题+"),"fan_out","定位"),
}
from meeting_patterns import RECIPES, SHARED
for label, (scopes, slots, _) in RECIPES.items():
    CANVAS_RULES[label]=(slots,"roles",label)
for scope, library in PATTERNS.items():
    for label in SHARED[scope]:
        library.setdefault(label,CANVAS_RULES[label])
    for label,(scopes,_,_) in RECIPES.items():
        if scope in scopes:library[label]=CANVAS_RULES[label]

# A collection must have at least two distinct members. Patterns with a single
# repeatable role therefore require two occurrences.
def role_regex(roles):
    import re
    parts=[]
    for spec in roles:
        spec=spec.strip()
        if spec[-1] in "+*?":
            role=spec[:-1]
            multiplicity="{2,}" if len(roles)==1 else spec[-1]
            parts.append(f"(?:/{role}){multiplicity}")
        else:
            parts.append(f"/{spec}")
    return "".join(parts)

def required_edges(members,topology,kinds):
    if topology=="chain":
        labels=kinds if isinstance(kinds,tuple) else (kinds,)*(len(members)-1)
        return set(zip(members,members[1:],labels))
    if topology=="fan_out":
        return {(members[0],item,kinds) for item in members[1:]}
    if topology=="fan_in":
        return {(item,members[-1],kinds) for item in members[:-1]}
    return ({(members[0],item,kinds[0]) for item in members[1:-1]}
            | {(item,members[-1],kinds[1]) for item in members[1:-1]})
