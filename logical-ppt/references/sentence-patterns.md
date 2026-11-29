# 语句范式与来源

语句范式约束一句话表达的关系。排版工具可把一句话拆成端点、箭头和图注。把“对象是什么、谁做什么、对方拿到什么”交给屏显，即使不读讲稿，也能沿图复述。论文之外的讲解算例须标明归纳依据。

| 范式 | 有限槽位，依次填写 |
|---|---|
| action | actor、verb、object |
| transfer | sender、verb、payload、receiver。按实际语序登记sequence，图示可用context绑定同图可见端点 |
| transform | input、verb、output |
| definition | term、property |
| condition | condition、operation、effect |
| comparison | subject、criterion、reference |
| evidence | subject、measurement、result |

每个正文页和结论页至少绑定一个屏显主张。对标题、屏显、讲稿和成品额外可见的文字检查歧义。图边、控制消息和数据各有语义时分别绑定。一个词在某领域既有通用含义又可指具体成员，先登记其范围、可用偏正词段及原文位置。可使用“输入记录的键”“中间记录的键”。具体词汇随论文更换。分区编号、存放地址和记录本身表达三个不同事实。

普通句只写短式，如`["p04","b2","transform","许多文档","输出","每个词在整批文档中的出现次数"]`。词段取自该句，同句的来源登记在本页provenance。对于容易互换的角色，使用具名词库和图元。下例的内容块分别写“Map工作进程甲”“主控进程”“上报甲机地址A”。

~~~json
{"vocabulary":{
  "mapA":{"forms":["Map工作进程甲"],"source":"§3.1，甲为示意"},
  "master":{"forms":["主控进程"],"source":"§3.1"},
  "locationA":{"forms":["甲机地址A"],"source":"图1的本地存放位置，A为示意"},
  "report":{"forms":["上报"],"source":"§3.1步骤4"}},
 "families":[],
 "patterns":[{"page":"p06","unit":"b18","kind":"transfer",
   "context":["b3","b7"],"sequence":["sender","verb","payload","receiver"],
   "slots":{"sender":"mapA","verb":"report","payload":"locationA","receiver":"master"}}]}
~~~

families的一项如`{"heads":["该函数","函数之间"],"bare":["函数"],"members":["mapFn","reduceFn"]}`；先在词库定义两类成员及其有依据的说法。heads是需核查的词段；bare是单独作为图签时需限定的中心词。图示只接受本页显式绑定的上下文；切换页、图、阶段或研究对象时重新确认所指。遇到“提升性能”要补上哪项指标、与谁比较和测量条件。不同来源的分句应拆开登记。脚本能确认词段、语序和出处记录；原文是否支持因果、角色绑定是否符合机制，还要对照论文核实。

每页登记`provenance.legend`和`entries`。记录用`units:["title","b2","s0"]`绑定标题、从零起算的正文块及口播句。kind用paper（作者原意）、synthesis（讲者归纳）、external（外部补充）、guide（纯导航）。每条填basis，学术内容填locator；external还填work、url。对于作者未讨论的领域挑战，提供所查来源，或列出已知前提和推理后标为归纳。页脚简示来源类别与图号，逐项依据进入备注和逐页稿。

## 给示例符号划定作用范围

在casebook中把原文已用算例记为paper，在原例上代入少数具体值记为adapted，原文没有合适实例而补例记为supplement。均给name、locator、source_example、literals、pages。后两种还需gap、added，分别写原例在哪一步不足、讲者补充的最少信息。若原文例子已经能走通，就直接复用。确无算例填写空列表。

literals只登记本例专有的代入值，例如{"P":"分区编号"}。论文原本用于定义一般算法的变量继续按术语管理。每个使用页写{"cue":"词频示例","example":["b3","s1"],"general":["b2"]}，图题把取值的范围说清。方法句用概念名，可在首次说明时写“分区编号（如P）”。举例后用通则说明这一算例展示了哪一步，单个算例的结果不得冒充一般界或实测。
