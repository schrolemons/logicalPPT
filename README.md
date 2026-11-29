# ppt-prestep

从一篇论文PDF生成可复核的中文组会精读。默认面向了解相邻领域、第一次读本文的听众，时间约15分钟。内容底稿可以交给faithful等制作工具生成可编辑的PowerPoint和逐页口播稿，也可以停在免渲染的内容交接阶段。

已有内容PPT时，可直接要求“用LeWM第二部分的组件结构重排这份PPT，保留实验数据和逐页讲稿”。技能包内置章节卡片、四段导航、对照表、流程节点和图表组合等14种页型。[PPT输入与组件复验](ppt-prestep/references/reference-ppt.md)

## 安装和使用

从[GitHub Releases](https://github.com/schrolemons/ppt-prestep/releases)下载`ppt_prestep.skill`，按ZIP解压到Codex的`~/.codex/skills/`。解压后应能看到`~/.codex/skills/ppt-prestep/SKILL.md`。也可以直接把仓库中的`ppt-prestep`目录复制到同一位置。开始一轮新对话，提供论文PDF即可。

> 用ppt-prestep把这篇论文做成15分钟的课题组精读，采用faithful风格，附逐页口播稿。

> 用ppt-prestep读这篇论文，只交四问、逐页内容、口播稿和可复验的规则，免渲染。

也可以说“把上一版改成8分30秒，保留关键实验”。编稿前在已安装的技能目录运行下列命令，可生成可编辑的设计；第二行沿用上一轮的其他要求。将对应的 `design.json` 放入底稿的 `design` 字段，按 `talk.seconds` 编排逐页内容并设置 `budget`。交付时，口播底本列出每页的排练起止时间。

```sh
python scripts/design_rules.py --duration 8:30 第一轮
python scripts/design_rules.py 第一轮/design.json 第二轮 --duration 12
```

核心解释器使用Python标准库。开发和发布在Python 3.12下验证。离线VS Code扩展可从同一Release下载，在“Extensions: Install from VSIX…”中打开`pptlogic-rules.vsix`。核验扩展的开发测试还需要Node.js。

## 内容从哪里来

| 作者要回答的问题 | 投影需要交代的内容 |
| --- | --- |
| 问题及其重要性 | 领域在解决什么问题，本文缩小到哪个可检验的问题，约束影响谁 |
| 已有工作的缺陷 | 各路线怎样工作，在什么条件下有效，为什么留下本文要处理的缺口 |
| 思路与技术挑战 | 总体思路、实现难点、针对每项难点的解法，随后展开核心机制 |
| 对比基线与实验结果 | 为什么测这个指标，和谁比，条件及单位，哪条证据支持多强的结论 |

从四个答案建立分层词汇表，再把每页内容写成有向关系。例如，两项测量各自支持同一判断，便可登记为两条指向判断的边。翻页时用两页都看得见的材料交接，并核对研究对象、指标、分母和阶段。用户约束可以替换默认时长、目录及内容规则。版式由制作层决定。

![faithful排版示意](ppt-prestep/assets/faithful-examples.jpg)

## 把一条讲解要求写成程序

例如，用户要求“预告比较两个版本，就让读者看到每个版本与谁比、在哪里看到结果”。在FlashAttention例子里，用同一个函数分别检查密集和稀疏两条分支。稀疏分支的规则如下。

~~~lisp
(assert "稀疏分支的变体对照"
  (展开到证据 "p15" "p16" "p18"
    "密集和块稀疏注意力分别与相应基线计时"
    "表11另在相同长度下对照密集版与块稀疏版"
    "块稀疏FlashAttention为0.89毫秒"))
~~~

函数检查前两页相邻，三段引文分别出现在预告页、对照设计页和结果页。删掉表11的稀疏读数，这条有名字的断言会失败。作者根据论文决定这组对照能回答什么；同一个函数可以换用其他论文的页码和引文。[函数源码](ppt-prestep/examples/bridge-obligations.pptl)

## 安装包内的短报告试跑

在解压后的技能目录执行。示例讲解MapReduce的备份任务，并引用后续Hadoop调度研究说明适用条件。这个流程只需Python标准库。

```sh
python -B scripts/export_materials.py examples/mapreduce-backup.json handoff
python -B scripts/verify_run.py examples/mapreduce-backup.json --handoff handoff --receipt check.json
```

## 运行一个例子

在克隆的仓库根目录执行。下例使用一致性哈希论文的完整20页底稿，直接生成逐页提示、讲稿、规则和屏显回执。输出目录使用尚未存在的路径。

~~~shell
python -B ppt-prestep/scripts/export_materials.py examples/jump-hash/talk.json handoff
python -B handoff/pptlogic.pyz check handoff/talk.pptlogic --screen handoff/screen.json --receipt screen-receipt.json
~~~

制作好可编辑PPT和独立讲稿后，用同一份底稿复验两个文件。

~~~shell
python -B ppt-prestep/scripts/verify_run.py examples/jump-hash/talk.json --pptx talk.pptx --docx speech.docx --receipt delivery.json
~~~

其他完整例子包括[FlashAttention](examples/flash-attention/talk.json)和[用于图像缩放的缝裁剪](examples/seam-carving/talk.json)。库中另有素性判定算法的四页节选，可用于快速修改和试跑一条规则。

`verify_run.py`的成品回执把真实放映页、备注和DOCX逐页对齐，列出规则失败的页面、引文和原因。具体的数值矛盾可使验收失败，含义不唯一的比较进入复读清单。论文结论是否得到原图支持、陌生读者能否接上翻页，需要分别回到论文和独立读者处检验。

- [技能入口与交付约定](ppt-prestep/SKILL.md)
- [用户要求如何覆盖默认设计](ppt-prestep/references/design-brief.md)
- [PPTLogic规则、解释器与诊断](ppt-prestep/references/language.md)
- [页内的节点与边](ppt-prestep/references/native-content.md)
- [相邻两页的交接](ppt-prestep/references/page-handover.md)
- [本版测试证据](EVALUATION.md)

## 开发与构建

```shell
python -B tools/release.py test
python -B tools/release.py build --out dist
```

构建输出技能压缩包、独立解释器、离线VSIX及SHA-256清单。模板来自同一作者维护的[faithful排版仓库](https://github.com/schrolemons/PPT-template)。
