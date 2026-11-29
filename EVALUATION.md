# v1.0.0验收记录

本轮检验的对象是课题组读者能否只凭投影，解释为什么要从上一页讲到下一页。论文作者代理只获得一篇PDF及技能包，中途没有接收补充提示。读者代理另起上下文，只能看屏显。论文试作均免渲染。这里的读者评分来自AI模拟，真实组会听众和投影视距仍需单独验证。

## 两篇计算机论文暴露了什么

| 论文 | 机器检查与读者判断的差异 | 对照修复 |
| --- | --- | --- |
| [Jump Consistent Hash](https://arxiv.org/abs/1406.2294)，20页 | 冻结首稿第5→6、6→7、10→11页的局部转场均被旧检查器放行，读者三次均给1分。整份首稿另因第19→20页的引文失配被拦截 | 写清迁移应满足的性质、作者额外采用的连续编号设定、由桶数确定的候选集合。单键轨迹教读者辨认跳点，尾概率推导承担分布论证 |
| [FlashAttention](https://arxiv.org/abs/2205.14135)，21页 | 首次转场检查在第5页因对象词未出现而中止。修正后的全稿通过机器检查，独立读者仍无法从第15→16页找到块稀疏分支的对照 | 补上表11中相同设置下的密集版和块稀疏版。序列长度1024、含掩码和dropout的前后向合计耗时分别为2.55和0.89毫秒，两种计算所允许的连接不同 |

一致性哈希的同一份冻结屏显用两个版本重放。新版对第10→11页给出“一般性检验转到单一算例”的提示，另外两处在通用扫描中依然安静。独立读者之间也有分歧。另一名读者对修正了末页引文的版本给出19/19处可复原。因此保留具体引文和分歧，并把确认值得保护的关系写成可执行断言。

另一位读者对两份修改后的屏显逐对复查，又找到两处需要补理由的页面。一致性哈希在第18→19页切换缓存条件，原文只说明已扣除循环开销，没有单列额外读操作的扣时方式。FlashAttention在第13→14页讲两种阶段的读写复杂度，屏显需要标明按块扫描的计数针对前向，附录C定理5另证反向。两项均已补入屏显和口播。同一读者复读后，一致性哈希19/19处、FlashAttention20/20处均能由相邻两页恢复。一次读者给满分不能推出其他读者也能恢复全部前提。

## 留出测试：计算机图形学

两篇论文完成规则修订后，换用Avidan与Shamir的[Seam Carving for Content-Aware Image Resizing](https://www.merl.com/publications/TR2007-087)。试作代理只得到PDF和冻结的候选技能。19页首稿在候选解释器和发布解释器上都通过222项契约检查和207条内容规则。读者第一次给18组相邻页打出35/36分。

第15→16页的横轴写“减去的宽度”，但全局删点基线允许各行长度不等。读者无法判断不规则输出的宽度如何与其他曲线相比。原文没有给出全局法横坐标的具体换算，修订稿保留这个未知，同时明确区分讲者推导的等效口径：图高H行，总共删去K个像素，平均每行减少K/H个像素。读者还要求标明图3中梯度重算细节的证据边界，明确图8每步增宽的百分比相对于哪一步。第一次修订后，18处跨页都能接上，读者仍指出一项页内推断需要补前提。保持像素能量不变时，移除均值低于原均值的一组像素才可推出剩余均值升高。最终规则分别保护比较坐标、百分比分母和均值推断前提。合并回执也可登记页内未决项，即使所有翻页满分，页内未决项仍会要求复核。

最终屏显由原读者复读，18/18处相邻页均能复原，三项页内口径均有逐字引文，状态为resolved。[图形学最终读屏记录](evaluation/seam-carving/reader.json)

## 复现一次机器放行、读者存疑

在仓库根目录运行。第一条检查预期通过。第二条命令预期以1退出，定位第15→16页。

~~~shell
python -B ppt-prestep/scripts/pptlogic.py check evaluation/flash-attention/before.pptlogic --screen evaluation/flash-attention/before.screen.json --receipt before-machine.json
python -B ppt-prestep/scripts/review_alignment.py evaluation/flash-attention/before.screen.json before-machine.json evaluation/flash-attention/before.reader.json before-alignment.json
~~~

三个例子的最终底稿位于examples目录，独立屏显和读者原评位于evaluation目录。执行`python -B tools/test_examples.py`会用最终底稿编译规则，再读取冻结屏显复验，并逐次删除一条证据。10次变异均要求对应名称的论证断言失败。旧版一致性哈希的before.pptlogic来自只修订末页后的已编译底稿，针对冻结首稿重放时整份回执预期失败，逐页的转场结果仍可核对。

## 解释器与成品路径

- 在两份真实Office文件上验收过备注、DOCX正文和可见页。增加“2至9毫秒在3至8毫秒内”这项屏显断言后，原发布入口仍放行；新入口从PPTX重新提取段落，在第1→2页报告矛盾。
- 命名图框交换内容、JSON屏显交换组件、连接符反向、藏在不可见形状里的证据、读数GB和Gb互换、把GB/s错记为GB，均有负例。风险无法唯一定位时，回执保留需复核的原句。
- 冻结考古首稿的区间矛盾仍被拦截，修订稿的“要缩小范围”不再被当作测得的结果。冻结物理论文中观察到的潜在对照对象错配仍产生复核提示，修订稿消除提示。过往跨领域材料保留于本地，公开仓库收录本轮基于公开计算机论文的例子。
- 发布测试通过94项unittest用例，另运行两个过程式测试入口，其中包括实际发布验收的正反控制。VSIX在Node测试宿主中调用了扩展的真实提供器和本地Python进程。视觉布局、桌面编辑器交互及真实听众的理解不在这组自动测试的覆盖范围内。

## 自定义时长、来源归属和实际交付

新选Dean与Ghemawat的[MapReduce原文](https://research.google/pubs/mapreduce-simplified-data-processing-on-large-clusters/)，围绕备份任务准备两份限时节选。两份都从新构建的技能压缩包解压，在未安装第三方Python包的新虚拟环境导出交接材料并核验成品。研究与编稿由Codex完成；本轮用python-pptx与python-docx制作Office文件，以LibreOffice渲染检查。压缩包内可直接复跑[105秒底稿](ppt-prestep/examples/mapreduce-backup.json)。

|排练预算|实际页数|讲解内容|成品验收|
|---|---:|---|---|
|60秒|2|尾部任务的备份机制和一次排序对照|逐页投影、备注、DOCX及交接包通过|
|105秒|4|补充Reduce分区、百分比分母和后续Hadoop调度研究|逐页投影、备注、DOCX及交接包通过|

原文图3(a,b)及§5.3–5.4给出891秒与1283秒。原文的44%以开启备份为分母；讲者计算的30.6%以关闭备份为分母。另读[Zaharia等的OSDI 2008论文](https://www.usenix.org/legacy/event/osdi08/tech/full_papers/zaharia/zaharia.pdf) §2–4，在第4页明确相关调度假设属于后续Hadoop研究。核验了这些引文及运算；来源字段的机器检查覆盖类型、出处、定位和推导依据，事实归属仍须读原文。

基线版本会接受“用户要求480秒、底稿预算及页面总计均为900秒”的成品验收请求；新版在底稿检查阶段报告两项预算。另对新论文逐项移走口播底本、换入另一轮材料、改变目标时间、移走外部引文的节号、改写一页备注，五组负例均失败。三个已有的900秒完整报告（一致性哈希、FlashAttention、Seam Carving）均通过底稿回归。

查看[可编辑PPTX](evaluation/mapreduce-backup/MapReduce.pptx)、[逐页讲稿](evaluation/mapreduce-backup/MapReduce.docx)和[投影PDF](evaluation/mapreduce-backup/MapReduce.pdf)。时长是编排预算；本轮没有真人计时或独立听众理解度数据。

## PPT输入的第二部分组件验收

前述105秒四页讲稿作为本轮的内容PPT输入。从参考第二部分第11–24页提取14种可编辑骨架，按实际论证选用11、12、13、14、17、23、24，重排为七页。60秒版使用12、13、14、23，重排为四页。原始输入和输出页数可以不同，保持各自总时长。6张卡片组成的流程、同尺寸原生表格、并列面板、章节导航、图注及底部结论条均随页型继承。第六页使用2004年论文图3(a,b)的输出速率曲线，第七页使用Zaharia等2008年论文图3的异构集群排序图。下载本目录中的PPTX、DOCX及PDF可查看105秒的新版成品。

用 [内容PPT](evaluation/mapreduce-backup/MapReduce-input.pptx) 与 [组件底稿](evaluation/mapreduce-backup/layout.json) 复现：

~~~shell
python ppt-prestep/scripts/reference_deck.py render evaluation/mapreduce-backup/MapReduce-input.pptx evaluation/mapreduce-backup/layout.json out.pptx --docx speech.docx
python ppt-prestep/scripts/reference_deck.py check evaluation/mapreduce-backup/MapReduce-input.pptx evaluation/mapreduce-backup/layout.json out.pptx --docx speech.docx
~~~

两版均核对了实际文件中的组件、图片、表格、逐页备注及独立讲稿。使用适合中文的字体替代渲染为PDF，逐页核对可编辑文字均能在渲染页找到。另以移动表格的负例验证组件位置检查。此处测试的是制作结果与参考结构的对应关系，听众理解及实际口播用时仍需现场检验。
