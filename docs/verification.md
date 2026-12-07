# 开发与验证

以下命令从仓库根目录运行。日常准备组会可直接采用[首页用法](../README.md)。

## 大纲生成与交接

```text
python -B logical-ppt/scripts/logic_tree.py init 底稿.json
python -B logical-ppt/scripts/logic_tree.py run 底稿.json --stage answers --receipt 问答回执.json
python -B logical-ppt/scripts/logic_tree.py serve 底稿.json
python -B logical-ppt/scripts/logic_tree.py run 底稿.json --stage content --receipt 内容回执.json
python -B logical-ppt/scripts/logic_tree.py handoff 底稿.json 内容回执.json 逐页内容大纲.md
```

浏览器可逐层查看页、组件和分句，点击“运行检查”后下载回执。确定性检查通过才调用已登录的Codex CLI复核语义。仅核对结构时使用`check`，需要命令行取得完整回执时使用`run --receipt 内容回执.json`。

试用只读界面可先运行 `python -B logical-ppt/scripts/tree_demo.py 示例`，再运行 `python -B logical-ppt/scripts/logic_tree.py serve 示例/sample.json`。合成示例用于展示结构和诊断。

[新会话启动提示词](../logical-ppt/references/start-prompt.md) · [逻辑树工作卡](../logical-ppt/references/workflow-layout.md) · [结构层级示意](../docs/figures/four-levels.svg) · [图文定位示意](../docs/figures/figure-links.svg)

核心解释器使用Python标准库，项目在Python 3.12下验证。核验扩展的开发测试还需要Node.js。可从[发布页](https://github.com/schrolemons/logicalPPT/releases)下载离线VSIX及独立解释器。

## 把一条讲解要求写成程序

例如，用户要求“预告比较两个版本，就让读者看到每个版本与谁比、在哪里看到结果”。在FlashAttention例子里，用同一个函数分别检查密集和稀疏两条分支。稀疏分支的规则如下。

~~~lisp
(assert "稀疏分支的变体对照"
  (展开到证据 "p15" "p16" "p18"
    "密集和块稀疏注意力分别与相应基线计时"
    "表11另在相同长度下对照密集版与块稀疏版"
    "块稀疏FlashAttention为0.89毫秒"))
~~~

函数检查前两页相邻，三段引文分别出现在预告页、对照设计页和结果页。删掉表11的稀疏读数，这条有名字的断言会失败。作者根据论文决定这组对照能回答什么；同一个函数可以换用其他论文的页码和引文。[函数源码](../logical-ppt/examples/bridge-obligations.pptl)

## 历史底稿和验证语言

下面的命令用于重放仓库中的历史PPTLogic示例。新汇报使用上面的逻辑树入口。

~~~shell
python -B logical-ppt/scripts/export_materials.py talk.json handoff
python -B handoff/pptlogic.pyz check handoff/talk.pptlogic --screen handoff/screen.json --receipt screen-receipt.json
~~~

写讲稿前先选定每句要解释什么、用什么事实回答、给下文留下什么问题，保存`speech_intent.json`。制作好可编辑PPT和独立讲稿后，用同一底稿复验两个文件。成品核对表登记组件、小要点原名和紧接一句的回答短引。核验时同时检查预定论据在实稿中的用法，包括比较理由能否区分路线、代价是否影响任务、评测量是否被误作决策输入。[预写卡](../logical-ppt/references/speech-intent.md) · [成品核对](../logical-ppt/references/speech-coverage.md)

~~~shell
python -B logical-ppt/scripts/verify_run.py talk.json --preflight handoff/底稿回执.json --pptx talk.pptx --docx speech.docx --visual-manifest visuals.json --speech-map speech_coverage.json --require-speech-coverage --receipt delivery.json
python -B logical-ppt/scripts/publish_verified.py delivery.json talk.pptx speech.docx 已验收交付
~~~

[MapReduce完整例子](../examples/mapreduce/talk.json)在每个正文子项中登记了页码、屏显引文和论证分支。检查器会在导出底稿和核验PPTX时分别查找这些依据，见[角色、顺序和成对解法](../logical-ppt/references/visible-arguments.md)。[一致性哈希](../examples/jump-hash/talk.json)、[FlashAttention](../examples/flash-attention/talk.json)和[缝裁剪](../examples/seam-carving/talk.json)保留发布时的底稿及冻结规则，供重放旧版转场试验。旧回执对新增的正文角色检查显示为未评估。另有素性判定算法的四页节选供快速试跑。

`verify_run.py`的成品回执把真实放映页、备注和DOCX逐页对齐，列出规则失败的页面、引文和原因。具体的数值矛盾可使验收失败，含义不唯一的比较进入复读清单。论文结论是否得到原图支持、陌生读者能否接上翻页，需要分别回到论文和独立读者处检验。

- [技能入口与交付约定](../logical-ppt/SKILL.md)
- [用户要求如何覆盖默认设计](../logical-ppt/references/design-brief.md)
- [核心算法原图、流程图与实际放映核验](../logical-ppt/references/method-figures.md)，以及[MapReduce图例清单](../examples/mapreduce/visuals.json)与[图算法重绘清单](../examples/dijkstra/visuals.json)。复验例子时将对应论文保存为清单同目录的paper.pdf。MapReduce提供[六幅原图及子图的提取脚本](../examples/mapreduce/extract_figures.py)，使用pypdfium2和Pillow读取本地PDF。将通过指纹核验的PNG置于清单旁。不同版本的渲染器可能生成不同字节，须核对原文后再登记新指纹。
- [图算法的论证底稿](../examples/dijkstra/talk.json)与[两条证明的前提和中间理由](../examples/dijkstra/proof.pptl)
- [PPTLogic规则、解释器与诊断](../logical-ppt/references/language.md)
- [页内的节点与边](../logical-ppt/references/native-content.md)
- [相邻两页的交接](../logical-ppt/references/page-handover.md)
- [本版测试证据](../EVALUATION.md)

## 开发与构建

```shell
python -B tools/release.py test
python -B tools/release.py build --out dist
```

构建输出技能压缩包、独立解释器、离线VSIX及SHA-256清单。模板来自同一作者维护的[ACAD_humanlikePPT排版仓库](https://github.com/schrolemons/ACAD_humanlikePPT)。
