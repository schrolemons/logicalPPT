# 把一篇论文写成可复核的程序

一篇论文产生一个可编辑的`talk.pptlogic`。作者写下四问的答案、需要先讲的关键词，以及哪些说法必须在指定页面成立。第二位读者把同一个程序应用到独立取得的屏显，解释器给出每条约束的回执。程序容器采用JSON语法，版本为`pptlogic/1`。其中`source_lines`保存逐行可编辑的逻辑源代码，也可直接保存成`.pptl`文本。解释器只依赖Python标准库。约束文件、待验数据和回执的分工借鉴SHACL。条件约束采用JSON Schema中按条件检查后件的思路。[W3C的SHACL规范](https://www.w3.org/TR/shacl/) · [JSON Schema条件约束](https://json-schema.org/understanding-json-schema/reference/conditionals)

## 从底稿到他人复验

在技能根目录运行以下命令。Windows安装了Python启动器时，可将`python`替换为`py -3`。

```shell
python -B scripts/pptlogic.py compile examples/transition-minimal.json -o talk.pptlogic --emit-source rules.pptl
python -B scripts/pptlogic.py bundle -o pptlogic.pyz
python -B pptlogic.pyz check talk.pptlogic --screen screen.json --receipt screen-receipt.json
python -B pptlogic.pyz check talk.pptlogic --pptx talk.pptx --receipt slides-receipt.json
python -B pptlogic.pyz source talk.pptlogic -o editable.pptl
python -B pptlogic.pyz check talk.pptlogic --screen screen.json --source editable.pptl --scope content --fuel 10000 --receipt content-receipt.json
```

第一条命令以`talk.json`或同形底稿作为输入，用现有`check_plan`及转场重放器检查底稿，随后编译程序。原子、四问答案、来源、适用范围、页面定位和可执行子句都保存在程序中。第二条命令生成可发送的独立解释器。收件人只需Python、`pptlogic.pyz`、`talk.pptlogic`和一种屏显材料。`source`能从程序无损导出源代码。`--source`让读者执行编辑后的源代码，回执同时保存外部源的哈希。`--scope content`独立运行内容逻辑。默认`all`同时检查四问、术语和引文等底稿约束。视觉模板的字号、颜色或版式可以独立调整。

`screen.json`按已放映的页序保存，页面结构为`{"id":"页ID","title":"标题","blocks":[{"anchor":"一段可见文字"}]}`，顶层为`{"pages":[...]}`。同一页内的段落按阅读顺序录入。有原生组件或连接的页面还可记录`content.nodes`和`content.edges`。验证成品时用`--pptx`，解释器读取放映顺序、原生连接与文字段落，排除隐藏页、备注及替代文本。两种输入互斥。回执记录实际输入种类、程序和输入的SHA-256，以及各条检查的位置、结果和可复核依据。`content_logic`包含逐句结果及行列诊断，`talk_contract`汇总底稿约束，`checks`给出各页明细。退出码0表示满足，1表示已有证据表明不满足，2表示输入或程序无效，3表示证据不足或计算预算耗尽。状态3应保留为待核。

## 用几行逻辑表达“A、B分别指向C”

下面的函数接收一页及三个节点的ID。当两条有向边都出现在独立屏显数据中，断言才成立。同一对象在定义和调用中沿用同一个ID。

```lisp
(func 分别指向 ((页 str) (甲 str) (乙 str) (丙 str)) bool
  (and (edge 页 甲 丙) (edge 页 乙 丙)))
(assert "方法页上的两条输入共同指向结果"
  (分别指向 "方法页" "A" "B" "C"))
```

屏显在“方法页”记录三个节点以及`A→C`和`B→C`，两次`edge`查询都为真。把第二条换成`C→B`，第二次查询为假。若手里只有一张图片，连接端点和指向都无法独立定位，回执应保留待核。论文源文件可以使用中文函数名，也可以把函数与参数放在一行。把示例用于另一篇论文时，更换实测的页ID和节点ID。

核心只有函数定义`func`、断言`assert`、分支`if`，三种值类型`str/int/bool`，以及`and/or/not/eq/inc/dec/zero`。凡是关于屏显的判断，均从下列只读事实查询取值。函数可复用并递归调用自身。例如，`(func 加步数 ((起点 int) (剩余 int)) int (if (zero 剩余) 起点 (加步数 (inc 起点) (dec 剩余))))`，在`(assert "三步后为五" (eq (加步数 2 3) 5))`中返回5，断言成立。`--fuel`给每条断言分配有限步数，超过上限无法得出判定。解释器按自有语法解析、检查类型和求值，论文程序没有文件、网络或宿主代码调用。

|事实查询|表示什么|
|---|---|
|`(frame "Q3")`|可定位页映射到了第三问。|
|`(node 页 节点)`、`(edge 页 起点 终点)`|组件可定位、观察到所给方向的连接。|
|`(next 前页 后页)`、`(shown 页 引文)`|实际相邻页或实际段落中的可见内容。|
|`(role 页 角色)`、`(section 页 章)`、`(subtitle 页 文本)`|页角色、所在章节及屏显小标题。|
|`(member 章 该章分目录页)`|总目录、分目录及正文落点支持该章节归属。|

若同一关键词有两种已核实的屏显写法，可在内容源中定义`(func 提到刻度 ((页 str)) bool (or (shown 页 "刻度") (shown 页 "刻线")))`，然后写`(assert "校准页须介绍刻度" (提到刻度 "calibrate"))`。这样，换一篇论文时只需改词条、节点和读图条件，解释器的命令集保持相同。

完整报告在`talk.content_graph`声明`mode:"full"`。默认编排包含封面、总目录、各章分目录、章节正文和总结。总目录写章节名，各章分目录把条目对应至首先展开该条目的正文页，章内正文用小标题显示所在位置。`nodes`给组件稳定命名，`edges`写明方向和关系。输出程序据此生成默认断言。节选练习显式使用`mode:"excerpt"`，回执保留节选标记。只检查内容逻辑时同样复核原生结构。模板负责排版，内容图中的节点身份、箭头方向和目录归属可独立重放。

作者可在底稿的`design`字段覆盖有稳定ID的默认设计要求，或为本次论文登记新的具名要求。编译器将结构约束与最终采用的设计要求展开成`source_lines`，同时在程序的`design`表记录来源和替换决定。读者因此能查到“这条规则来自哪项用户要求”，也能在没有原模板的机器上执行同一程序。若底稿另有手写`source_lines`，编译器会把它们接在上述有效规则之后进行类型检查。

## 原子、子句和四问

1. **原子是关键词。** `atoms`用稳定ID保存每个词的`name/definition/source`、可选`aliases`和先修词`requires`。页面组件用`defines`或`uses`绑定词ID。首次声明定义的组件须实际显示词名或已登记别名。解释器按实际定位检查每个复用组件及概念先修。复用组件可以通过图形或实例使用一个已定义概念；绑定表记录了作者对此的解释。需要检查某一页确实写出了词名时，加入`mentions`子句。
2. **子句是关于投影的逻辑式。** 子句可以检查词是否出现、主谓宾是否按给定方向出现、两段是否有先后、是否处在同一段，也可组成合取、析取和条件式。转场子句进一步约束相邻页交出的对象、接收材料、判别依据、比较口径或回指。解释器重新定位引文并求值。作者填写的`passed:true`不参与求值。
3. **框架是四问。** `framework.Q1…Q4`各有`answer`和`pages`。Q1保存领域问题、本文问题与重要性。Q2保存已有方案的实现、效果、局限和改进。Q3保存广泛思路、技术挑战、方法总览与关键模块。Q4保存评估条件、基线实现与证据。每问须对应至少一页，每页须有归属。一页可以回答多个问题。方法页须归属于其主张所指的问题，Q4须覆盖至少一条证据。教学顺序可以先用一页建立多问共有的概念。

例如某篇合成论文用两个刻度读纸带长度。原子`tick`是“刻度”，有登记别名“刻线”。原子`length`是“纸带长度”，先修词是`tick`。下式要求，当测量页出现“纸带长度”时，读者要能在校准页找到一句交代含义的屏显。

```json
{
  "op": "if",
  "when": {"op": "mentions", "page": "measure", "atom": "length"},
  "then": {
    "op": "relates", "page": "calibrate",
    "subject": "tick", "verb": "的间距称为", "object": "length"
  }
}
```

校准页写“两个刻度的间距称为纸带长度。”或“两条刻线的间距称为纸带长度。”均能满足。只把两个词放在各自的图例里、把主客体调换、把动词改成“不表示”，都会导致这条子句失败。回执同时保留前件有没有触发、后件有没有找到以及命中的原段。把子句放入程序的`clauses`列表可以直接复验。也可在底稿的可选`logic_clauses`中写入，编译时自动带入。

## 子句语法

|操作符|必需操作数|在输入上求值的条件|
|---|---|---|
|`mentions`|`page,atom`|该页一个段落出现原子规范名或已登记别名。|
|`relates`|`page,subject,verb,object`|同一段里连续出现“主语词名＋所给关系短语＋宾语词名”。两端必须是不同的已登记原子，两端可用别名。句子可以有其他前后文。|
|`shows`|`page,text`|指定页的一段包含所给引文。|
|`together`|`page,texts`|至少两个不同的片段同处一段。相邻两栏各出现一个片段不满足。|
|`before`|`left,right`|两个组件都能定位，左组件的实际位置严格早于右组件。定位符采用`["页ID",从0开始的组件编号]`。|
|`all`或`any`|`args`|分别要求非空子式组全部成立或至少一项成立。|
|`if`|`when,then`|前件成立时后件必须成立。即使前件未触发，也校验两个分支内的操作符和引用。|
|`handoff`|`from,to,atom,precursor`|前页先出现，前页已定位组件绑定前身，后页已定位组件绑定接收词。换词时，前身须在接收词的先修表内。|
|`transition`|`from,to,kind,before,after`和种类所需字段|每对相邻页恰有一条，按`transition_contract.replay`检查推断、顺序、并列、目录、范围变化或回指。上下文中的对象、指标、分母和阶段须上屏。活跃范围变化须有接收页上的缘由。|
|`evidence`|`claim,page,motivated_on,reason_anchor,witness,witness_mode,why,criterion,conditions,result,source,limit`|主张与方法有来源，动机先于或同页出现；在动机页定位理由，在证据页定位指定的结果引文。回执保留作者登记的判据、条件、结果及限制。|
|`reading`|`page,variant,label,value,unit,condition,source`|在指定页同段找到标签及紧随其后的数值单位，可含明确的“为”“=”等连接词。变体、条件和原图归属供读者回查。|

`handoff/transition/evidence/reading`位于`clauses`顶层。其余操作符可嵌套。`before`可附原有`relation/reason`说明组件依赖；它实际检查的是两个端点的顺序。需要核验具体动词时使用`relates`或相应的转场种类。每项`claim`保存`issue/question/method_page/method_anchor/statement`，与`issues`及`evidence`共同连接提出的问题、方法和证据。转场各类字段、时间线与判别分支的具体条件沿用[逐页转场验收](transition-contract.md)。

## 两个独立检验

**借阅记录。** 用上面的命令编译`examples/transition-minimal.json`。以下是可单独保存、交给另一位读者的正例`screen.json`。运行`check`得到0。保持程序不动，把第二页“4分钟”改成“14分钟”再运行，退出1。回执中的`b[0]`、证据子句和从a到b的直接读数均会报告定位失败。

```json
{"pages":[
  {"id":"a","title":"怎样概括这批等待记录","blocks":[
    {"anchor":"同一批借阅记录以中位等待时间概括一次典型等待。"},
    {"anchor":"三条记录均从取号算到开始办理。"}]},
  {"id":"b","title":"典型等待有多长","blocks":[
    {"anchor":"同一批借阅记录的中位等待时间为4分钟。"},
    {"anchor":"排序后为2、4、9分钟。"}]}
]}
```

**纸带刻度。** `scripts/test_pptlogic.py`从零构造另一套四问、词库、方法、证据和两页放映材料。操作符与解释器相同。测试分别调换定义和复用组件，修改比较对象，插入反向关系，提供两个词分居不同段落的假证据，把实际PPT的两页互换，并在仅有可分发文件的目录复验。

```shell
python -B scripts/test_pptlogic.py
```

## 怎样解释回执

### 数值区间来自本次输入

`check`逐段读取本次提供的屏显或放映文件，在相邻页之间检查可识别的数值区间。设前页给出“转盘频率估计范围为10至20Hz”，后页声称“转盘频率扫描范围为12至18Hz，仍在上述转盘频率范围内”。前页给出估计区间，后页给出候选扫描区间，二者作用不同。只有后页作出“仍在……内”的断言，并能定位同一被比较的量、单位和两端界限，才可用数值检验包含关系。把扫描区间改成8至24Hz，该断言失败。若明确说明扫描越出估计边界，则应检查“越界”这个实际主张。单位不一致、多个区间无法消歧或作用未讲清楚时，回执保留待复核原因。

作者可在`talk.range_links`登记指定的前后页、比较对象、单位、关系、两个区间引文和关系断言引文。编译后这些条目保存在`talk.pptlogic.range_links`。若新屏显改掉已登记引文，回执用`detection:"unlocated_link"`给出原条目编号及页。解释器还会独立检查新屏显里可识别的断言，包括底稿中没有的段落。`--scope content`也运行区间检查。

`numeric_ranges.checks`保存逐条状态、比较对象、区间角色、两端数值、单位、引文与原因。`numeric_ranges.page_pairs`列出相邻页的覆盖情况。`contradiction_count`记录可计算的错误，计入总失败数。`review_count`与顶层`range_warning_count`记录待复核项，不计入总失败数。`unobserved_pairs`记录没有识别到范围判断的页对。显示“通过，1项待复核”时，脚本检查已运行完成，该项仍需读者凭原文与尺度作判断。

### 比较目标要落到实际比较的两个量

前页给出“校准尺标称宽度为20毫米”，接收页声称要核对这把校准尺的标称宽度。如果结果写“尺甲读数与尺乙读数相差0.3毫米”，这一句能说明两把尺之间差多少。要核对标称宽度，还需要把至少一个实际读数与校准尺标称宽度作比较。写成“尺甲读数与校准尺标称宽度相差0.3毫米”后，程序可在结果句中定位被检验的参照值。

在`talk.comparison_links`中逐条记录相邻两页的`from/to`、检查意图`intent`（`reference`表示核对参照，`agreement`表示核对对象间的一致性）、目标列表`targets`、前页引文`before`、接收页目的句`claim`，以及`comparisons`中的`left/right/result`。收件人可以直接在`talk.pptlogic`中编辑这些绑定。检查器重新读取独立屏显或放映段落；回执的`comparison_targets.checks`同时列出目标、实际操作数对、两页引文及判定理由。已明确目标和实际操作数、且能确认错配时计入总失败数。材料不足或自然语言筛查发现可能错配时，计入`comparison_warning_count`供人工复核。旧版程序省略`comparison_links`时仍可运行屏显筛查。

程序将Unicode等价形式、空白和大小写统一，再查找明确的可见片段。作者可在组件`alternatives`列出经核对的等义屏显，原子别名单独登记。未登记的同义改写需要读者核实后更新规则。区域名或短引文重复时，定位优先采用完整段落的相等匹配，再选最早的包含位置。实际PPT使用XML中可提取的段落顺序；复杂分栏、动画逐步出现、图像内文字和视觉阅读路径需另行看图核对。

证据的`result`可在屏显定位时使用`witness_mode:"result"`并把该结果作为引文。原文摘述与投影用词不同时，在底稿该条证据上登记`screen_anchor`，编译为`witness_mode:"excerpt"`。编译器拒绝没有对应引文的结果；读者逐条核对显式引文是否足以支持摘述。同一页面另有一条可定位的转场句，不能自动充当某项研究结果的证据。已有规则验证文字、先后和作者指定的关联；论文来源、逻辑前提与科学结论的真伪，以及听众是否自然读懂，仍由读者结合原文与实际屏幕判断。解释器也在成品新增的可读段落中查找区间断言和对照目标。数值读数保留单位大小写与分母。未被当前词法或规则表达的论证仍需读者复核。

evidence_scope从放映文字筛查“一般性检验转到单一算例”。该专项输出读者复核提示；例子解释什么、后面的证明或统计结果在哪里，要能从屏显复原。用[屏显盲读](audience-review.md)核对剩余断层。
