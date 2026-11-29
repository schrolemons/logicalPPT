# logicalPPT

logicalPPT把一篇论文组织成一场可复核的科研分享。听众先补足基础知识，再沿着论文的核心问题读懂方法和证据。作者给出理解与判断，PPTLogic检查这些判断在页内、翻页和成品中有没有可见的依据。默认分享约15分钟，页数和版式依论文而定。

**自己先读论文？** 从[《人类阅读版》](logical-ppt/references/human-reading.md)开始。它给出寻找研究必要性的三个切入点、四问的读法、五类页内与页间关系，以及一张可以交给制作工具的阅读笔记。

**逐页口播**默认采用平实、自然的科研讲述语气。直接讲清研究对象、操作和结论，用具体的因果与比较承接上下页。备注与独立讲稿共用同一份正文。[讲稿写法与例句](logical-ppt/references/production.md#讲稿和时间)

## 方法图 · 一项主张怎样获得支持

```mermaid
flowchart TB
    Q["四问框架<br/>问题与重要性 → 已有缺口 → 思路与挑战 → 对照与结果"]
    Q -->|"决定要证明什么"| C["一项具体主张"]
    P["论文的定义、图表、算法与实验"] -->|"标记页码、图号和条件"| A["证据与术语原子<br/>对象、成员、动作、指标、适用条件、关键原图"]
    A -->|"用语句范式连接"| S["可检查的子句<br/>谁对什么做了什么 · 什么证据支持哪项判断"]
    C -->|"提出证据要求"| L["页内论证<br/>总述分解为机制，实验读数支持有限的结论"]
    S -->|"组成图、表或推导"| L
    L -->|"本页留下哪个问题"| T["页间论证<br/>后页给出回答，明示对象、阶段或指标的变化"]
    T -.->|"反查新术语、分支和前提"| L
```

**原子**让“所指何物”保持一致，**子句**表达原子间的关系，**四问**决定这些关系共同回答哪一个研究问题。并列、递进、对比、分层、先总后分各有用途。总览提到的分支要能追到证据，展开页用到的对象也要能追溯到前面的定义。图表、流程和组件的排列呈现这些关系，颜色与位置由faithful等排版层决定。

例如MapReduce中，“同键归组”与“减少网络传输”是两个相关目标。分区规则确定每条中间记录归哪个Reduce任务；在允许局部合并时，Combiner减少需要传输的中间记录。若总览只列“同键归组”，后文突然谈Combiner，听众就缺少理解该优化的前提。[MapReduce完整底稿](examples/mapreduce/talk.json)

## 工作流 · 从PDF到投影

```mermaid
flowchart TD
    P["读取论文全文与关键图表"] --> Q["先回答四问<br/>提取领域问题、本文目标、方法和证据边界"]
    Q --> V["建立分层词库与原图清单<br/>区分通则、论文算例与讲者归纳"]
    V --> B["组织基础知识补充<br/>任务为何需要这项能力、不同方向的取舍、近邻工作的缺口"]
    V --> R["组织论文精读<br/>按四问安排研究主线与比较"]
    B --> D["形成同一份逐页底稿<br/>总目录、分目录、定位标题、屏显关系和口播"]
    R --> D
    D --> X["导出四问、规则程序、逐页制作提示和讲稿"]
    X --> K["PPTLogic检查底稿与屏显"]
    K --> F["faithful排版 · 生成可编辑PPTX和逐页DOCX"]
    F --> A["成品核验<br/>核对实物、备注、原图与可读性"]
    A --> O["交付演示文稿与口播稿"]
    K -.->|"诊断定位到具体页与子句"| D
    A -.->|"屏显缺证据或版面遮挡"| D
```

| 四问 | 需要写在投影上的内容 |
| --- | --- |
| 问题及其重要性 | 领域要完成什么，本文收窄到什么问题，为什么值得解决 |
| 已有工作的缺陷 | 各路线如何实现、在哪些条件下有效，什么缺口促成本方案 |
| 思路与技术挑战 | 一般思路 → 由此产生的困难 → 完整解法 → 关键模块分别怎样回应困难 |
| 对比基线与实验结果 | 先说要检验的判断和指标，再说明环境、基线、原图读数与适用范围 |

逐句标记论文原意、讲者归纳或有出处的外部补充。关键方法和主要对照优先展示论文原图。程序可以检查声明的证据有没有出现在正确页，科学解释是否成立仍须回读原文。[技能工作卡](logical-ppt/SKILL.md) · [句式与算例](logical-ppt/references/sentence-patterns.md) · [原图与机制核验](logical-ppt/references/method-figures.md)

## 安装和使用

从[GitHub Releases](https://github.com/schrolemons/logicalPPT/releases)下载`logicalPPT.skill`，按ZIP解压到Codex的`~/.codex/skills/`。解压后应能看到`~/.codex/skills/logical-ppt/SKILL.md`。也可以直接把仓库中的`logical-ppt`目录复制到同一位置。开始一轮新对话，提供论文PDF即可。

> 用logical-ppt把这篇论文做成15分钟的课题组精读，采用faithful风格，附逐页口播稿。

> 用logical-ppt读这篇论文，只交四问、逐页内容、口播稿和可复验的规则，免渲染。

核心解释器使用Python标准库。开发和发布在Python 3.12下验证。离线VS Code扩展可从同一Release下载，在“Extensions: Install from VSIX…”中打开`pptlogic-rules.vsix`。核验扩展的开发测试还需要Node.js。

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
