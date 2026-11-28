# 逐页转场验收

从两页观众实际能看到的文字出发。先用一句话写出前页已经交给听众的具体材料，再写后页用哪条观察、数量、条件或依据推进。若前页尚有两种解释，说明下一页看见什么能支持哪种解释。若后页仅报告刚定义的量，直接显示该量及结果。目录、并列比较与范围展开各自给出可追溯的连接。

## 第一次制作

1. 每页把标题写入`pages[].title`，把每个完整的屏显语义单元写入`pages[].blocks[].anchor`。纳入图上可见的箭头标签、表头、图例、分母及读图提示。用适合上屏的完整短句，同一文本段可以包含多个引用片段。底稿作者说明、备注、替代文本与本来没有上屏的图像描述都不能充当屏显。
2. 写完相邻两页，在`transition_contract.contexts`登记这两页实际使用的对象和比较范围，在`edges`选择符合该边用途的结构。每对相邻页恰好一条。旧版的`pages[].incoming`仍记录粗粒度的结构与理由。
3. 从技能根目录运行下列命令。底稿阶段逐边重放屏显，发布阶段在同一遍验证中再按PPTX实际放映顺序重放。TXT/JSON或底稿回执不能代替发布回执。只有PPTX时可用`check_plan.py --pptx`先核对，但该命令不检查DOCX与备注同步。

```sh
python -B scripts/verify_run.py examples/transition-minimal.json --receipt plan-receipt.json
python -B scripts/verify_run.py talk.json --pptx talk.pptx --docx script.docx --receipt release-receipt.json
python -B scripts/test_transitions.py
```

### 一个可直接运行的两页例子

完整的`examples/transition-minimal.json`使用虚构的借阅窗口数据。第一页显示“同一批借阅记录以中位等待时间概括一次典型等待。”，第二页显示“同一批借阅记录的中位等待时间为4分钟。”。研究对象、指标和记录范围均连续，第一句话给出定义，第二句话交付读数，不需要编造竞争假说。

```json
{
  "version": 1,
  "contexts": {
    "a": {"role":"method","object":"同一批借阅记录","metric":"中位等待时间","denominator":null,"stage":null},
    "b": {"role":"result","object":"同一批借阅记录","metric":"中位等待时间","denominator":null,"stage":null}
  },
  "edges": [{
    "from":"a","to":"b","kind":"sequence",
    "before":"同一批借阅记录以中位等待时间概括一次典型等待。",
    "after":"同一批借阅记录的中位等待时间为4分钟。",
    "link":{"product":"中位等待时间","action":"同一批借阅记录以中位等待时间概括一次典型等待。","use":"同一批借阅记录的中位等待时间为4分钟。"},
    "timeline":{"mode":"direct","measure":"中位等待时间","result":"同一批借阅记录的中位等待时间为4分钟。"}
  }]
}
```

把这段放在完整底稿的`transition_contract`键下。每页的`role`可取`setup/navigation/method/result/discussion/summary/other`。`object/metric/denominator/stage`四键须齐全，其值是**本页投影上可找到的短语**。用`null`表示本页没有启用该维度，例如理论推导没有实验分母。方法、结果、讨论及被登记为方法或证据的页面需有可定位的对象。结果页需能找到指标或判据；理论性文章可用额外的`criterion`写出屏显的证明条件。分类名、页ID或上一页使用的简称不能替代本页的可见短语。

### 各类转场

每条边都有`from/to/kind/before/after`。读者凭前页引文`before`和后页引文`after`能分别找到交接位置。其他字段取决于翻页的理由。

|用途|填法与能够复核的关系|
|---|---|
|推断或比较解释`inference`|用`gap`引前页尚未解决的问题；可在后一页首次把问题明确成句。用`focus`指出前页实际交出的待判对象，默认取前页的`object`。`before`与`gap`均包含待判对象，后页含`test.criterion`的一条屏显同时出现该对象。若换名，写`focus:{from,to,map}`，映射句须在两端之一同段显示两种称呼及关系。`test.branches`至少两条，各写`when`（可分辨的观察）、`then`（该观察支持或限制的解释）、`cue`（后页完整对应句）。重复观察或重复解释会失败。没有来源支持的反事实不要写成研究结果。|
|顺序承接`sequence`|写`link:{product,action,use}`。前页的`action`明确产出或定义`product`，后页的`use`明确如何读取或使用同一产物。两端都能找到相应句子。可用来报告单项结果。|
|并列`parallel`|写`link:{axis,first,second}`。前页可见共同轴与第一成员，后页可见同一轴与另一成员，各自能在同一段复核。两个成员必须不同。|
|目录`navigation`|写`link:{menu,items,selected}`。`menu`为`from`或`to`，相应页的角色为`navigation`。目录须显示两个以上不同条目，另一页确实出现选中的条目。|
|范围展开或收束`expansion`|写`link:{direction,whole,part,cue}`。`narrow`从整体进入局部，`widen`反向。两页分别出现对应范围，其中一页明确显示整体与局部怎样关联。|
|回指并讨论`return`|写`link:{target,prior,addition,cue}`。`target`为前一页之前的页ID，较早页显示`prior`。本页的`cue`显示新观察`addition`怎样回应`prior`。在讨论页的上下文登记`revisits:页ID`；讨论页从别的对象切回此前登记对象时，程序也会提示补回指。|

### 切换对象、指标、分母、阶段与读图时间

- 只要相邻页的某个维度发生变化，就在边的`changes`中登记该维度。例如`"changes":{"denominator":{"cue":"为比较已归还样本，本页从全部借阅记录缩小到已归还记录。","why":"为比较已归还样本"}}`。前一页确实使用“全部借阅记录”，后一页同时显示旧范围、新范围及转变目的。对由`null`进入实际范围的情况，要在接收页交代新范围及目的。各页实际比较口径保持一致时，使用同一真实可见名称。
- 遇到真实时序，给有关页加`clock:{track,order,anchor}`。`track`是统一的时间轴ID，`order`是该轴上能比较的有限数值，`anchor`是本页可见的相应时间点。同轨回退或换轨必须在接收页重置读图起点。方法页进入证据/结果页时，也需选择下面一种读法。
- `timeline:{mode:"direct",measure,result}`用于前页刚定义某个量、后页直接报告该量。对象、指标、分母应一致，`measure`等于已登记的指标，后页结果句同时包含该量和实际读数或结论。阶段有变化时，直接承接需要可比较且没有回退的时序定位。
- `timeline:{mode:"static",basis,reading}`用于无时序的证明或静态条件比较。前页给出`basis`，后页可定位到包含该依据的判读句`reading`。已登记的真实回退不能走静态路径。
- `timeline:{mode:"reset",baseline,endpoint,reset}`用于回到基线或换起点。接收页用`reset`显示从`baseline`读到`endpoint`；已登记时序回退时还要能在这句中定位到接收页时点。研究对象或样本发生变化的地方还需按相应维度解释实际含义。

## 冻结旧稿与独立侧车

旧稿保留原文件。另取`screen.json`，按实际顺序写`{"pages":[{"id":"p1","screen":["标题","原屏显逐字段落"]}]}`。只有文字底稿的复核标明“屏显底稿”，经实际PPTX逐字核对后才标为“成品屏显”。图表只有图片时，应另行看图复核可读性及图例；本程序无法从像素恢复文字，也不能由XML判定颜色、遮挡、字号或投影清晰度。

```sh
python -B scripts/verify_transitions.py --legacy-screen screen.json --observations observations.json --receipt machine.json
python -B scripts/verify_transitions.py --legacy-screen screen.json --observations observations.json --review review.json --receipt audit.json
```

- `observations.json`保存独立提取的逐页事实。`contexts.p1.object`等可写`{"value":"统一编码","quote":"此页逐字引文"}`。其余可选键为`metric/denominator/stage/role`；时间线角色用`method/result`。检测非相邻回指时用`returns.接收页:{"page":"较早页","quote":"接收页呼应位置","prior_quote":"较早页内容"}`。程序核对定位后自行逐边比较编码，查接收页同一段是否找到两端引文。不同值只指示比较范围发生变化；同段共现或没有共现均需读者判断含义。较早页的目标是提取者给出的事实引用，程序验证先后和引文。没有独立观察的维度记`unassessed`。
- `review.json`独立记录读者裁判。`edges[]`中每项含`from/to/kind/checks`。每项检查填`dimension`（`handoff/discrimination/object/metric/denominator/stage/return`）、`verdict`（`supported/gap/not_applicable/unassessed`）、`reason`、`anchors:[{page,quote},…]`。确认支持或缺口时，需引用两个相邻页面；回指维度还可以引用较早页。缺维度自动记未评。`not_applicable`写出不适用缘由。省略`--review`可单独验证机器观察。
- 两种输入可同时提供。回执的`automatic_observations`由观察编码重放，`independent_review`保留读者裁判；双方不替代。可加`--pptx`按实际放映页数与每段引文核验。旧稿审读完成时命令返回0，回执`passed`恒为`null`；输入或定位错误返回2。新稿发布另走`verify_run.py`，没有新契约会失败。
- 程序能验证指定引文确实落点、跨页同一对象、比较范围切换、判别分支是否形式上可分等可重放条件。科学解释是否得到原文支持、分组是否合理、关系是否一眼能懂，仍需要来源核查与独立读者从实际屏幕作答。新稿的预检通过不等于读者已读懂。
