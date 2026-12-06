"""Closed relation vocabulary for the presentation logic tree."""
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
