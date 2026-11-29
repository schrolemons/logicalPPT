# logicalPPT

从一篇论文PDF生成可复核的中文组会精读。默认面向了解相邻领域、第一次读本文的听众，时间约15分钟。内容底稿可以交给faithful等制作工具生成可编辑的PowerPoint和逐页口播稿，也可以停在免渲染的内容交接阶段。

## 低预算制作

默认先读一张工作卡，再从论文中回答四问。整场包含“基础知识补充”和“论文精读”。方法句写一般概念，算例取值绑定到有说明的图或段落。能沿用论文中的任务和例子就直接沿用。交接中的参与者、动作、载荷与来源由内容底稿规定，布局由faithful等制作技能选择。

制作时可以只写一次屏显引文，用页面引用复用。修改单页时可单独调出该页；诊断按同类合并，同时保留机器可读的完整记录。放映验收会检查图中文字是否出界、遮挡或挤成单字。联合回执的delivery_status给出交付状态。[工作卡](logical-ppt/SKILL.md) · [紧凑录入](logical-ppt/references/authoring.md) · [语句范式与算例](logical-ppt/references/sentence-patterns.md)

## 安装和使用

从[GitHub Releases](https://github.com/schrolemons/logicalPPT/releases)下载`logicalPPT.skill`，按ZIP解压到Codex的`~/.codex/skills/`。解压后应能看到`~/.codex/skills/logical-ppt/SKILL.md`。也可以直接把仓库中的`logical-ppt`目录复制到同一位置。开始一轮新对话，提供论文PDF即可。

> 用logical-ppt把这篇论文做成15分钟的课题组精读，采用faithful风格，附逐页口播稿。

> 用logical-ppt读这篇论文，只交四问、逐页内容、口播稿和可复验的规则，免渲染。

核心解释器使用Python标准库。开发和发布在Python 3.12下验证。离线VS Code扩展可从同一Release下载，在“Extensions: Install from VSIX…”中打开`pptlogic-rules.vsix`。核验扩展的开发测试还需要Node.js。

## 内容从哪里来

读PDF时先冻结研究范围和关键图表。关键原图及子图有独立ID，每次引用都绑定页码、图号和本页论断。先总后分单独建模，核对总述是否预告全部分支、每个具体机制能否回应前面的困难。完整交付默认检查实际PPTX中的原图、关键节点的连线、对照表的行列和图表里的读数。纸面引文核对需要pypdf或pdftotext。[原文范围与分支](logical-ppt/references/source-scope.md) · [选图与图形验收](logical-ppt/references/method-figures.md)

| 作者要回答的问题 | 投影需要交代的内容 |
| --- | --- |
| 问题及其重要性 | 领域在解决什么问题，本文缩小到哪个可检验的问题，约束影响谁 |
| 已有工作的缺陷 | 各路线怎样工作，在什么条件下有效，为什么留下本文要处理的缺口 |
| 思路与技术挑战 | 总体思路、实现难点、针对每项难点的解法，随后展开核心机制 |
| 对比基线与实验结果 | 为什么测这个指标，和谁比，条件及单位，哪条证据支持多强的结论 |

从四个答案建立分层词汇表，再把每页内容写成有向关系。例如，两项测量各自支持同一判断，便可登记为两条指向判断的边。翻页时用两页都看得见的材料交接，并核对研究对象、指标、分母和阶段。用户约束可以替换默认时长、目录及内容规则。版式由制作层决定。

![faithful排版示意](logical-ppt/assets/faithful-examples.jpg)

## 把一条讲解要求写成程序

例如，用户要求“预告比较两个版本，就让读者看到每个版本与谁比、在哪里看到结果”。在FlashAttention例子里，用同一个函数分别检查密集和稀疏两条分支。稀疏分支的规则如下。

~~~lisp
(assert "稀疏分支的变体对照"
  (展开到证据 "p15" "p16" "p18"
    "密集和块稀疏注意力分别与相应基线计时"
    "表11另在相同长度下对照密集版与块稀疏版"
    "块稀疏FlashAttention为0.89毫秒"))
~~~

函数检查前两页相邻，三段引文分别出现在预告页、对照设计页和结果页。删掉表11的稀疏读数，这条有名字的断言会失败。作者根据论文决定这组对照能回答什么；同一个函数可以换用其他论文的页码和引文。[函数源码](logical-ppt/examples/bridge-obligations.pptl)

## 运行一个例子

在克隆的仓库根目录执行。下例用MapReduce论文的完整底稿生成四问、逐页制作提示、讲稿、规则和屏显回执。输出目录使用尚未存在的路径。

~~~shell
python -B logical-ppt/scripts/export_materials.py examples/mapreduce/talk.json handoff
python -B handoff/pptlogic.pyz check handoff/talk.pptlogic --screen handoff/screen.json --receipt screen-receipt.json
~~~

制作好可编辑PPT和独立讲稿后，用同一份底稿复验两个文件。

~~~shell
python -B logical-ppt/scripts/verify_run.py examples/mapreduce/talk.json --pptx talk.pptx --docx speech.docx --visual-manifest visuals.json --receipt delivery.json
~~~

[MapReduce完整例子](examples/mapreduce/talk.json)在每个正文子项中登记了页码、屏显引文和论证分支。检查器会在导出底稿和核验PPTX时分别查找这些依据，见[角色、顺序和成对解法](logical-ppt/references/visible-arguments.md)。[一致性哈希](examples/jump-hash/talk.json)、[FlashAttention](examples/flash-attention/talk.json)和[缝裁剪](examples/seam-carving/talk.json)保留发布时的底稿及冻结规则，供重放旧版转场试验。旧回执对新增的正文角色检查显示为未评估。另有素性判定算法的四页节选供快速试跑。

`verify_run.py`的成品回执把真实放映页、备注和DOCX逐页对齐，列出规则失败的页面、引文和原因。具体的数值矛盾可使验收失败，含义不唯一的比较进入复读清单。论文结论是否得到原图支持、陌生读者能否接上翻页，需要分别回到论文和独立读者处检验。

- [技能入口与交付约定](logical-ppt/SKILL.md)
- [用户要求如何覆盖默认设计](logical-ppt/references/design-brief.md)
- [核心算法原图、流程图与实际放映核验](logical-ppt/references/method-figures.md)，以及[MapReduce图例清单](examples/mapreduce/visuals.json)与[图算法重绘清单](examples/dijkstra/visuals.json)。复验例子时将对应论文保存为清单同目录的paper.pdf。MapReduce提供[六幅原图及子图的提取脚本](examples/mapreduce/extract_figures.py)，使用pypdfium2和Pillow读取本地PDF。将通过指纹核验的PNG置于清单旁。不同版本的渲染器可能生成不同字节，须核对原文后再登记新指纹。
- [图算法的论证底稿](examples/dijkstra/talk.json)与[两条证明的前提和中间理由](examples/dijkstra/proof.pptl)
- [PPTLogic规则、解释器与诊断](logical-ppt/references/language.md)
- [页内的节点与边](logical-ppt/references/native-content.md)
- [相邻两页的交接](logical-ppt/references/page-handover.md)
- [本版测试证据](EVALUATION.md)

## 开发与构建

```shell
python -B tools/release.py test
python -B tools/release.py build --out dist
```

构建输出技能压缩包、独立解释器、离线VSIX及SHA-256清单。模板来自同一作者维护的[faithful排版仓库](https://github.com/schrolemons/PPT-template)。
