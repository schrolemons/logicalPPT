# logicalPPT

**为论文组会制作完整、可核验的PPT内容大纲。** 从首页和总目录写到正文与结论，逐页交代屏显文字、图片分区、研究证据和讲述要点。排版工具接收同一份内容清单，只调整位置、字号和视觉样式，并按描述绘制选定的关键逻辑图。页序和内容元素保持一致。

![从资料收集、论文解构到完整大纲及排版交接](docs/figures/outline-workflow.svg)

[人类阅读版](logical-ppt/references/human-reading.md) · [新会话启动提示词](logical-ppt/references/start-prompt.md) · [三处逻辑与填写规范](logical-ppt/references/workflow-layout.md) · [下载技能包](https://github.com/schrolemons/logicalPPT/releases/latest)

## 沿着论证逐层展开

**正式流程从论文PDF及人工问题集出发。logicalPPT交付三处逻辑（页间、页内组件、段落内）、原素材、关键段落和重要分句。** 参考PPT的反解画布用于检验上述表达方式。页码、角标、来源行和重复导航由下游工具自行安排。

原生形状绘制的流程图、路线和方法示意作为完整图件保留，图签与连线维持原位，组件卡按图号和区域序号定位。流程从左向右展开，先后、并行与汇合均由实际依赖决定。

页间画布展示研究的论证脉络。点击某页可以查看组件关系，再点组件可以阅读关键段落。原文中的专有名词和动词分色显示，右下角的编号对应资源库里的同一词条。箭头旁保留简短的承接依据，点击连线可查看完整理由和两端的原文。右侧逻辑库优先展示当前图使用的范式。制作幻灯片时，只需绘制选定的关键关系。

![页间组织、页内组件、段落论证与术语复用](docs/figures/four-levels.svg)

例如，方法总览可以分别展开训练与规划。两条支路独立讨论，随后归入共同结论。点击“分总”菱形会看到两支汇合到同一结论的图，展开某条连接可核对上游依据、承接问题与屏显回答。默认显示当前模式的全部连线。各线优先分别绕行，密集处用跨线弧区分穿过的两条线；可以单看一组线路。

## 从一个要点读懂一项设计

列出设计特征时，画布将每个要点名与本项释义放在同一行。例如“配置简单”对应需要调节哪些权重，“训练稳定”对应哪项约束抑制坍缩。完整的条件、动作和结果留在同一句中。进入“分句图”可以核对每句话的归属。

研究问题在同一页上也可以经过两层论证。领域问题先收窄为本文问题，再展开为数项同级要求，最后汇合为研究意义。目录、结构菱形与要点清单分别承载相应的关系。

## 从图中一个区域追到一句话

论文图作为独立素材展示。每个框选区域可追加多条链接，分别指向同页文字组件和实际引文。读图时点击标注框即可定位组件，缺少对应文字的分区也保留在图上。

![示意图中耗时和成功率各自链接到不同的解释组件](docs/figures/figure-links.svg)

比较的对象和口径须连续。例如，同一张图的规划耗时可支持计算代价的判断，等计算量下的成功率则支持控制效果的判断。核验时保留两条论证各自的实验条件。

## 从资料到交付

默认从[人工问题集](logical-ppt/references/论文解构问卷.md)和[逻辑树工作卡](logical-ppt/references/workflow-layout.md)开始。宏观讲清问题、解法和局限，用论文黑体标题核对结构。优先用原文图表、流程图和逻辑图，鼓励各页有图。原图可以按子图裁切，关键文字加粗标红。

```text
python -B logical-ppt/scripts/logic_tree.py init 底稿.json
python -B logical-ppt/scripts/logic_tree.py run 底稿.json --stage answers --receipt 问答回执.json
python -B logical-ppt/scripts/logic_tree.py serve 底稿.json
python -B logical-ppt/scripts/logic_tree.py run 底稿.json --stage content --receipt 内容回执.json
python -B logical-ppt/scripts/logic_tree.py handoff 底稿.json 内容回执.json 逐页内容大纲.md
```

浏览器可逐层查看页、组件和分句，点击“运行检查”后下载回执。确定性检查通过才调用已登录的Codex CLI复核语义。仅核对结构时使用`check`，需要命令行取得完整回执时使用`run --receipt 内容回执.json`。

试用只读界面可先运行 `python -B logical-ppt/scripts/tree_demo.py 示例`，再运行 `python -B logical-ppt/scripts/logic_tree.py serve 示例/sample.json`。合成示例用于展示结构和诊断。

## 安装和使用

从[GitHub Releases](https://github.com/schrolemons/logicalPPT/releases)下载`logicalPPT.skill`，按ZIP解压到Codex的`~/.codex/skills/`。解压后应能看到`~/.codex/skills/logical-ppt/SKILL.md`。也可以直接把仓库中的`logical-ppt`目录复制到同一位置。开始一轮新对话，提供论文PDF即可。

> 用logicalPPT把这篇论文整理为15分钟组会的完整PPT内容大纲，含首页、目录、逐页讲述要点和需要绘制的关键关系。成品交给faithful排版。

> 用logical-ppt读这篇论文，只交五问、逐页制作稿和口播稿，免渲染。

`handoff`导出的Markdown含有排版用内容清单和要绘制的关系清单。逐页论点、数据与原素材在此确定。页码、角标、来源行等阅读辅助信息由后续制作补充。

核心解释器使用Python标准库。开发和发布在Python 3.12下验证。离线VS Code扩展可从同一Release下载，在“Extensions: Install from VSIX…”中打开`pptlogic-rules.vsix`。核验扩展的开发测试还需要Node.js。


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

## 历史底稿和验证语言

下面的命令用于重放仓库中的历史PPTLogic示例。新汇报使用上面的逻辑树入口。

~~~shell
python -B logical-ppt/scripts/export_materials.py talk.json handoff
python -B handoff/pptlogic.pyz check handoff/talk.pptlogic --screen handoff/screen.json --receipt screen-receipt.json
~~~

写讲稿前先选定每句要解释什么、用什么事实回答、给下文留下什么问题，保存`speech_intent.json`。制作好可编辑PPT和独立讲稿后，用同一底稿复验两个文件。成品核对表登记组件、小要点原名和紧接一句的回答短引。核验时同时检查预定论据在实稿中的用法，包括比较理由能否区分路线、代价是否影响任务、评测量是否被误作决策输入。[预写卡](logical-ppt/references/speech-intent.md) · [成品核对](logical-ppt/references/speech-coverage.md)

~~~shell
python -B logical-ppt/scripts/verify_run.py talk.json --preflight handoff/底稿回执.json --pptx talk.pptx --docx speech.docx --visual-manifest visuals.json --speech-map speech_coverage.json --require-speech-coverage --receipt delivery.json
python -B logical-ppt/scripts/publish_verified.py delivery.json talk.pptx speech.docx 已验收交付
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
