# logicalPPT

logicalPPT把论文整理成组会用的**逐页内容大纲**，围绕作者要解决的问题组织讲解，让听众理解为什么要采用这套方法，以及哪些实验支持论文的结论。

## 从论文到PPT

上传**论文原文PDF**后，logicalPPT会按内置问题集逐项解读论文。如果你已填写问题集，可以一并附上，让大纲保留你想讲透的难点、已有判断和选定的证据。

![论文原文PDF和可选的人工填写问题集，经过论文解构与逻辑核验，产出逐页内容大纲，再交给下游制作PPT](docs/figures/outline-workflow.svg)

完整的**论文解构表**供汇报人阅读、查证和准备答问，[问卷逻辑树](logical-ppt/references/问卷逻辑树.md)帮助核对答案的完整性、正确性和一致性。制作大纲时沿用问卷章序，每页选取听众理解核心判断所需的材料。

logicalPPT交付从首页、目录到结论的逐页内容，包括**关键段落、重要分句、原始图表和需要绘制的逻辑关系**。程序检查缺失的连线和引文，模型再对照原文复核关键判断。确认大纲后，交给[ACAD_humanlikePPT](https://github.com/schrolemons/ACAD_humanlikePPT)等工具完成正式PPT的排版与绘图。

## 问卷中的问题怎样相互引用

每个节点是一道题，箭头从提供答案的问题指向引用它的问题。[问卷逻辑树](logical-ppt/references/问卷逻辑树.md)中的实线表示章内引用，虚线表示跨章引用。左侧七行保留PPT讲述顺序。

![问卷的21道题与27条答题依赖，按PPT的七个章节分行展示](docs/figures/question-dependencies.png)

[下载交互图](https://github.com/schrolemons/logicalPPT/raw/refs/heads/main/docs/figures/question-dependencies.html)，用浏览器打开后，点击节点可查看原题和每条箭头传递的答案。

## 画布能看出什么

以LeWM组会大纲为例，沿着画布可以从整份汇报读到一句话，也可以从一幅图找到解释它的正文。

### 一页为什么接到下一页

方法总览从训练和规划两条线展开。打开训练分支的连线依据，就能看到前页留下的训练难题，以及下一页用哪句话作答。

![页间的设计总览分为训练与规划，展开训练分支可见上游依据、承接问题和屏显回答](docs/figures/ui-deck.png)

### 一页里的组件怎样配合

同一段操作记录用于计算预测误差和分布约束。图中两条分支在联合更新处汇合，表示编码器和预测器都按合并后的损失更新。

![训练流程先编码，再分别计算预测误差和分布约束，最后合并损失并更新参数](docs/figures/ui-training.png)

### 一句话怎样接住上一句

编码器把当前观测转成“当前表示”，预测器据此推演候选动作，规划器再用预测结果评分。箭头标出步骤间传递的内容，词旁编号可查回词库。

![潜在轨迹的三个步骤以表示相连，原句中的名词和动词带有词库编号](docs/figures/ui-paragraph.png)

### 图中的哪个区域支持这句话

规划图的区域5框出了求解器更新候选动作的位置。点击它，即可定位到“CEM搜索候选”组件中关于更新采样分布的原句。[LeWorldModel原论文，图4](https://arxiv.org/html/2603.19312v3#S2.F4)

![规划图的区域5已框选，图下列出关联组件CEM搜索候选及其原句](docs/figures/ui-figure.png)

## 开始使用

需要主分支最新功能时，复制本仓库的[`logical-ppt`](logical-ppt/)目录到`~/.codex/skills/`。只审阅现稿或局部改版时，直接提供现稿和范围即可。完整大纲的制作清单保留页、组件和分句的来源，定稿讲稿可用[`--check-notes`](logical-ppt/references/workflow-layout.md#运行和交付)逐页对照成品备注。

也可以从[GitHub Releases](https://github.com/schrolemons/logicalPPT/releases/latest)下载`logicalPPT.skill`，按ZIP解压到`~/.codex/skills/`。在Codex新会话中附上论文PDF，可以这样提出要求。

> 用logicalPPT把这篇论文整理成15分钟的组会内容大纲。

[人工填写的问题集](logical-ppt/references/论文解构问卷.md) · [人类阅读版](logical-ppt/references/human-reading.md) · [开发与验证](docs/verification.md)
