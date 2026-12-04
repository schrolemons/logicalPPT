/* LeWM reading regression. Run with the same browser environment as test_canvas_paint.cjs. */
const assert=require("node:assert/strict");
const {chromium}=require("playwright");
const path=require("node:path");
(async()=>{
  const b=await chromium.launch({executablePath:process.env.CHROME_PATH||undefined});
  try{
    const p=await b.newPage();const errors=[];p.on("pageerror",e=>errors.push(e.message));
    await p.goto(process.argv[2]);await p.waitForSelector("[data-page=p24]");
    for(const [pid,cid] of [["p21","p21c1"],["p22","p22c1"]]){
      await p.evaluate(([page,component])=>openPage(page,false,component),[pid,cid]);
      assert.ok(await p.locator("#inside .asset-gallery img").first().isVisible(),cid+" must show the actual source figure");
      assert.ok(await p.locator("#surfaces").isHidden(),cid+" has no paragraph graph");
    }
    await p.evaluate(()=>openPage("p8",false,"p8c3"));
    const paragraph=p.locator("#inside");
    const terms=await paragraph.locator(".term-ref").evaluateAll(nodes=>nodes.map(n=>[n.textContent,n.dataset.term,getComputedStyle(n,"::after").content]));
    for(const [word,id] of [["编码","v03"],["观测","n06"],["动作","n47"],["预测","v26"],["表示空间","n10"],["评分","v39"]])
      assert.ok(terms.some(t=>t[0]===word&&t[1]===id&&t[2].includes(id)),word+" visible dictionary ID");
    assert.equal(await paragraph.locator("button.term-ref,.nodelinks,[data-graph-key='@scope']").count(),0);
    assert.ok(await p.locator("#scopeQuestion").isVisible());
    assert.equal(await paragraph.locator(".wire-note.flow[data-placed=true]").count(),2);
    const wire=paragraph.locator(".wire-hit.flow").first();
    await wire.focus();await p.keyboard.press("Enter");assert.equal(await wire.getAttribute("aria-pressed"),"true");
    assert.match(await paragraph.locator(".edge-inspector p").innerText(),/编码所得表示/);
    await p.keyboard.press("Escape");assert.equal(await wire.getAttribute("aria-pressed"),"false");
    const seedTest=await p.evaluate(()=>data.logic.levels["page:p22"].edges.map(e=>[e.from,e.to]));
    assert.deepEqual(seedTest,[["p22c2","p22c3"]]);
    const report=[];
    for(const width of [1500,960,430]){
      await p.setViewportSize({width,height:900});
      await p.evaluate(()=>openPage("p5",false,"p5c3",null,"graph"));
      const paragraph=p.locator("#inside");
      const field=await paragraph.locator(".term-line").allTextContents();
      assert.ok(field.some(t=>t.includes("累计奖励")));assert.ok(field.some(t=>t.includes("部署时")));
      assert.match(await p.locator("#pageMeta").innerText(),/段落逻辑/);
      assert.equal(await p.locator(".syntax-track,.syntax-unit,.point-syntax").count(),0);
      const inks=await paragraph.evaluate(h=>["n","v"].map(k=>getComputedStyle(h.querySelector(".lex-"+k)).color));assert.notEqual(...inks);
      const p5Edges=await paragraph.locator(".canvaslink.flow:visible").evaluateAll(ps=>ps.map(p=>p.dataset.from+"~"+p.dataset.to));
      assert.ok(p5Edges.includes("p5c3s2~p5c3s3"));
      await p.evaluate(()=>openPage("p7",false,"p7c3"));
      const native=p.locator("#inside .native-diagram");
      assert.equal(await native.locator(".asset-image>img").count(),1);
      assert.equal(await native.locator(".region-anchor").count(),4);
      assert.match(await p.locator("#pageMeta").innerText(),/示意图 · 区域2/);
      await native.locator(".region-zoom summary").click();
      await p.waitForSelector("#inside canvas.region-detail");
      const diagramData=await p.evaluate(()=>{
        const a=data.logic.figureAssets.p7[0],r=a.regions.find(r=>r.number===2);
        const nodes=data.logic.levels["page:p7/component:p7c3"].nodes;
        return {members:r.members.length,anchors:r.shapeLabels.length,leaked:nodes.filter(n=>r.shapeLabels.some(s=>s.id===n.id)).length};
      });
      assert.deepEqual(diagramData,{members:18,anchors:5,leaked:0});
      if(width===1500&&process.argv[3]){
        await native.locator(".region-zoom summary").click();
        await native.screenshot({path:path.join(process.argv[3],"P07_原生形状示意图.png")});
      }
      await p.evaluate(()=>openPage("p14",false,null,null,"graph"));
      const expected=await p.evaluate(()=>data.logic.levels["page:p14"].edges.map(e=>e.from+"~"+e.to).sort());
      const cols=await paragraph.evaluate(h=>[1,2,3,4,5].map(i=>{const r=h.querySelector('[data-comp=p14c'+i+']').getBoundingClientRect();return [r.x,r.y,r.width,r.height];}));
      assert.ok(cols[0][0]<cols[1][0]&&cols[1][0]<cols[2][0]&&cols[2][0]===cols[3][0]&&cols[3][0]<cols[4][0]);
      const button=p.locator("#detailModes .process-detail");await button.click();
      const modal=p.locator("#preview");
      await p.waitForFunction(()=>document.querySelectorAll("#preview .process-wires path[data-from]").length===5);
      const audit=await modal.evaluate(root=>{
        const frame=root.querySelector(".process-map").getBoundingClientRect();
        const box=id=>root.querySelector('[data-member="'+id+'"]').getBoundingClientRect();
        const chips=[...root.querySelectorAll("[data-member]")].map(e=>e.getBoundingClientRect());
        const overlaps=chips.some((a,i)=>chips.slice(i+1).some(b=>Math.min(a.right,b.right)-Math.max(a.left,b.left)>0.1&&Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>0.1));
        const links=[...root.querySelectorAll(".process-wires path[data-from]")].map(p=>{
          const a=box(p.dataset.from),b=box(p.dataset.to);
          const u=p.getPointAtLength(0),v=p.getPointAtLength(p.getTotalLength());
          const dx=Math.max(Math.abs(u.x+frame.x-a.right),Math.abs(v.x+frame.x-b.left));
          return {key:p.dataset.from+"~"+p.dataset.to,dx,forward:a.right<b.left,attached:u.y+frame.y>=a.top&&u.y+frame.y<=a.bottom&&v.y+frame.y>=b.top&&v.y+frame.y<=b.bottom};
        });
        return {overlaps,links,scrollable:root.querySelector(".relation-map").scrollWidth>root.querySelector(".relation-map").clientWidth};
      });
      assert.equal(audit.overlaps,false);assert.deepEqual(audit.links.map(e=>e.key).sort(),expected);
      assert.ok(audit.links.every(e=>e.dx<1&&e.forward&&e.attached),JSON.stringify(audit));
      if(width===1500&&process.argv[3])await modal.screenshot({path:path.join(process.argv[3],"P14_并行训练流程.png")});
      await modal.locator("#dismiss").click();
      await p.evaluate(()=>openPage("p17",false,null,null,"graph"));
      const refs=paragraph.locator("[data-comp=p17c2] .figure-reference");
      assert.deepEqual(await refs.evaluateAll(rs=>rs.map(r=>r.dataset.region)),["r2","r4","r5"]);
      for(const region of ["r2","r4","r5"]){
        const ref=paragraph.locator('[data-comp=p17c2] .figure-reference[data-region="'+region+'"]');
        await ref.click();assert.equal(await modal.locator(".region-tab[aria-pressed=true] b").textContent(),region.slice(1));
        assert.ok(await modal.locator(".region-anchor[aria-pressed=true]").isVisible());
        const backlink=modal.locator(".target-link").filter({hasText:"CEM搜索候选"});assert.equal(await backlink.count(),1);
        if(width===1500&&region==="r5"&&process.argv[3])await modal.screenshot({path:path.join(process.argv[3],"P17_图4区域5.png")});
        await backlink.click();assert.ok(await paragraph.locator('[data-comp=p17c2].match').isVisible());
      }
      report.push({width,arrows:audit.links.length,pictureRegions:3,scrollable:audit.scrollable});
    }
    const index=await p.evaluate(()=>Object.entries(data.logic.figureAssets).flatMap(([id,figs])=>figs.flatMap(f=>f.regions.flatMap(r=>r.targets.map(t=>{
      const n=data.logic.levels["page:"+id].nodes.find(n=>n.id===t.component);
      return n?.figureInputs.some(v=>v.asset===f.id&&v.region===r.id&&v.number===r.number&&v.quote===t.quote);
    })))));
    assert.ok(index.length&&index.every(Boolean));assert.deepEqual(errors,[]);console.log(JSON.stringify({report,regionReferences:index.length}));
  }finally{await b.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
