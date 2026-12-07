# 内容的原生结构

论文、讲者和内容规则先决定每页讲什么、组件怎样关联。ACAD_humanlikePPT选择版式、字体、配色、位置及参考模块。使用其他制作技能时，复用同一份逐页制作提示及逻辑程序。组件ID是可引用的对象名，换布局时保持稳定。

完整报告在talk.json中使用`content_graph.mode="full"`。封面、总目录、各章分目录及正文、结论都有明确角色。总目录使用章名；每张分目录至少列出本章首个主题，其余条目按实际展开次序列出。分目录的条目在对应正文标题或组件中可见。每张正文页的subtitle是可见的小标题，包含在该页title或某个blocks.anchor中。section保存稳定的章ID，subtitle可以是章内更细的定位。两部分制保留基础入门和四问精读的名称。出于演示或回归目的截取单页或短段时，显式使用excerpt，并在交付时标明节选。

下面演示两条前提共同支持一个判断。block从0计数。每一个block对应一个节点。省略nodes时，按阅读顺序自动命名为b1、b2等。

```json
{
  "mode":"full",
  "overview":"p02",
  "sections":[
    {"id":"basics","title":"读懂观察","agenda":"p03","items":[{"page":"p04","label":"观察单位"}]},
    {"id":"paper","title":"通读论文","agenda":"p05","items":[{"page":"p06","label":"研究问题"}]}
  ],
  "pages":{
    "p01":{"role":"cover"},
    "p02":{"role":"overview"},
    "p03":{"role":"agenda","section":"basics","subtitle":"读懂观察"},
    "p04":{"role":"content","section":"basics","subtitle":"观察单位"},
    "p05":{"role":"agenda","section":"paper","subtitle":"通读论文"},
    "p06":{"role":"content","section":"paper","subtitle":"研究问题",
      "nodes":[{"id":"A","block":0},{"id":"B","block":1},{"id":"C","block":2}],
      "edges":[{"from":"A","to":"C","relation":"支撑"},{"from":"B","to":"C","relation":"支撑"}]},
    "p07":{"role":"conclusion"}
  }
}
```

这两条关系可以表现为连线，也可以用图注明确说明两项前提共同支持哪个结论。采用图注时，给节点的label登记画面上使用的名称，给该边的witness登记包含两端名称与关系的完整原话。制作为原生PowerPoint图时，可给节点形状命名`pptlogic.node.A`，给连接符命名`pptlogic.edge.支撑`，连接符的起、止端实际吸附到对应节点。解释器核对显式箭头画在哪一端。没有箭头、关系在图片内，或复杂组合导致可见性无法从文件确定时，回执保留目视复核项。线条端点在DrawingML中有独立的起止样式。[Microsoft Open XML说明](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.drawing.linepropertiestype)

无渲染时，用`scripts/export_materials.py`导出带节点和关系的screen.json。换页、掉节点、反转连接或缺少分目录，应在独立屏显或成品复核中显示出来。完整规则见[规则语言](language.md)。

命名节点时，让节点自身显示登记的label。若两个图框调换了标签，即使两个词仍出现在同一页，解释器也会指出错绑的节点。屏显底稿中的节点也要绑定到实际显示该文字的组件。
