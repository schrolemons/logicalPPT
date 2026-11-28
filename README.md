# ppt-prestep

从一篇论文PDF生成可复核的中文组会精读。默认面向了解相邻领域、第一次读本文的听众，时间约15分钟。内容底稿可以交给faithful等制作工具生成可编辑的PowerPoint和逐页口播稿，也可以停在免渲染的内容交接阶段。

## 安装和使用

从[GitHub Releases](https://github.com/schrolemons/ppt-prestep/releases)下载`ppt_prestep.skill`，按ZIP解压到Codex的`~/.codex/skills/`。解压后应能看到`~/.codex/skills/ppt-prestep/SKILL.md`。也可以直接把仓库中的`ppt-prestep`目录复制到同一位置。开始一轮新对话，提供论文PDF即可。

> 用ppt-prestep把这篇论文做成15分钟的课题组精读，采用faithful风格，附逐页口播稿。

> 用ppt-prestep读这篇论文，只交四问、逐页内容、口播稿和可复验的规则，免渲染。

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

另一个完整例子使用[FlashAttention](examples/flash-attention/talk.json)。库中另有素性判定算法的四页节选，可用于快速修改和试跑一条规则。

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
