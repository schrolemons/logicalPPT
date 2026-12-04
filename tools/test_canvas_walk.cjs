/* Walk the live controls of every graph. Optional third argument saves a visual contact-sheet source. */
const assert=require("node:assert/strict");
const {chromium}=require("playwright");
const fs=require("node:fs"),path=require("node:path");
(async()=>{
 const b=await chromium.launch({executablePath:process.env.CHROME_PATH||undefined});
 try{
  const p=await b.newPage({viewport:{width:1550,height:990}}),errors=[];p.on("pageerror",e=>errors.push(e.message));
  await p.goto(process.argv[2]);await p.waitForSelector("[data-page]");
  const dest=process.argv[3];if(dest)fs.mkdirSync(dest,{recursive:true});
  const tally={pages:0,components:0,statements:0,dialogs:0,proofs:0,citations:0,links:0,regions:0,frames:0};
  async function shot(name){if(dest){await p.screenshot({path:path.join(dest,name+".jpg"),type:"jpeg",quality:54});tally.frames++;}}
  async function members(key,hostId){
   const audit=await p.evaluate(async ({key,hostId})=>{
    const root=document.getElementById(hostId),level=data.logic.levels[key],bar=document.getElementById(hostId==="scroll"?"deckModes":"detailModes");
    let dialogs=0,proofs=0,citations=0,links=0;
    const mode=bar.querySelector('[data-mode=member]');if(mode)mode.click();
    for(const [i,d] of level.diamonds.entries()){
      const control=root.querySelector('[data-graph-key=":relation:'+i+'"]');
      if(!control)throw Error(key+" missing relation control");control.click();
      const modal=document.querySelector("#preview");
      if(!modal.open)throw Error(key+" failed to open "+d.label);
      const chips=[...modal.querySelectorAll("[data-member]")], refs=d.bindings.map(b=>b.node);
      if(chips.length!==refs.length||chips.some(c=>!refs.includes(c.dataset.member)))throw Error(key+" blank/incorrect relation");
      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
      const svg=modal.querySelector(".process-wires"),frame=svg.getBoundingClientRect();
      const arrows=[...svg.querySelectorAll("path[data-from]")];
      const routes=d.edgeIds.map(id=>level.edges.find(e=>e.id===id));
      if(arrows.length!==routes.length)throw Error(key+" missing arrows in "+d.label);
      for(const edge of routes){
        const arrow=arrows.find(a=>a.dataset.from===edge.from&&a.dataset.to===edge.to);
        const src=chips.find(c=>c.dataset.member===edge.from).getBoundingClientRect();
        const dst=chips.find(c=>c.dataset.member===edge.to).getBoundingClientRect();
        if(!arrow)throw Error(key+" wrong endpoints in "+d.label);
        const a=arrow.getPointAtLength(0),b=arrow.getPointAtLength(arrow.getTotalLength());
        if(Math.abs(frame.left+a.x-src.right)>2||Math.abs(frame.left+b.x-dst.left)>2||
           frame.top+a.y<src.top||frame.top+a.y>src.bottom||frame.top+b.y<dst.top||frame.top+b.y>dst.bottom)
          throw Error(key+" detached arrow in "+d.label);
      }
      const boxes=chips.map(c=>c.getBoundingClientRect());
      if(boxes.some((a,i)=>boxes.slice(i+1).some(b=>Math.min(a.right,b.right)-Math.max(a.left,b.left)>1&&Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>1)))throw Error(key+" overlapping cards in "+d.label);
      for(const summary of modal.querySelectorAll(".proof>summary")){summary.click();if(!summary.parentElement.open)throw Error("proof not expandable");summary.click();proofs++;}
      document.getElementById("dismiss").click();dialogs++;
    }
    if(root.querySelector(".nodelinks button"))throw Error(key+" duplicate card links");
    const source=bar.querySelector(".scope-citations");
    if(source){
      source.click();const modal=document.querySelector("#preview");
      if(!modal.open||!modal.querySelector(".source-record"))throw Error(key+" missing grouped sources");
      document.getElementById("dismiss").click();citations++;
    }
    return {dialogs,proofs,citations,links,statements:level.level==="分句"?level.nodes.length:0};
   },{key,hostId});for(const [k,v] of Object.entries(audit))tally[k]+=v;
  }
  async function openNode(key,selector,deck){
    await p.evaluate(({key,deck})=>(deck?deckCanvas:popupCanvas).center(key),{key,deck});
    const btn=p.locator(selector+" .nodeopen");await btn.click({timeout:4800});
  }
  async function ensureGraph(){
    const toggle=p.locator("#nodeMode");
    if(await toggle.isVisible()&&await toggle.getAttribute("aria-pressed")!=="true")await toggle.click();
  }
  await members("deck","scroll");
  const libraryAudit=await p.evaluate(async ()=>{
    let entries=0,spaces=0,uses=0;
    for(const tab of [...document.querySelectorAll("#catalogTabs .layer-tab")].map(b=>b.textContent)){
      [...document.querySelectorAll("#catalogTabs button")].find(b=>b.textContent===tab).click();
      for(const s of document.querySelectorAll("#catalogBody .catalog-entry summary")){s.click();s.click();entries++;}
    }
    for(const kind of ["nouns","verbs","figures"]){
      const k=Object.keys(kindName).indexOf(kind);document.querySelectorAll("#tabs button")[k].click();
      const size=document.querySelectorAll("#resources .resource").length;
      for(let i=0;i<size;i++){
        const row=document.querySelectorAll("#resources .resource")[i];row.firstElementChild.click();
        const active=document.querySelector("#resources .resource.active");
        if(!active)throw Error(kind+" entry failed "+i);
        const image=active.querySelector(".figlink");if(image){image.click();document.getElementById("dismiss").click();}
        const select=active.querySelector(".usage-page");
        for(const option of select?[...select.options].slice(1):[]){
          select.value=option.value;select.dispatchEvent(new Event("change"));
          if(kind==="figures"){if(!document.querySelector("#preview").open)throw Error("missing figure usage");document.getElementById("dismiss").click();}
          else{if(selected!==option.value)throw Error("wrong term occurrence");closeDrawer();}
          uses++;
        }
        await new Promise(requestAnimationFrame);spaces++;
      }
    }
    drawCatalog("deck");library="nouns";resource=null;drawLibrary();mark();return {libraryEntries:spaces,usageJumps:uses,catalogEntries:entries};
  });
  Object.assign(tally,libraryAudit);
  const pages=await p.evaluate(()=>plan.deck.pages.map(p=>[p.id,p.components.map(c=>c.id)]));
  for(const [pid,ids] of pages){
    await openNode(pid,'#scroll [data-page="'+pid+'"]',true);tally.pages++;await shot(pid);
    if(await p.locator("#inside .asset-gallery").count()){
      const n=await p.locator("#inside").evaluate(root=>{
        let count=0;
        const select=()=>{
          for(const tab of root.querySelectorAll(".region-tab")){
            tab.click();
            if(tab.getAttribute("aria-pressed")!=="true")throw Error("region not activated");
            const expectedTitle="区域"+tab.querySelector("b").textContent+"　"+tab.querySelector("span").textContent;
            if(root.querySelector(".target-heading")?.textContent!==expectedTitle)throw Error("unexpected region heading: "+expectedTitle);
            count++;
          }
        };
        const choices=[...root.querySelectorAll(".asset-choices button")];
        if(choices.length){for(let j=0;j<choices.length;j++){root.querySelectorAll(".asset-choices button")[j].click();select();}}
        else select();return count;
      });tally.regions+=n;
    }
    await ensureGraph();
    await members("page:"+pid,"inside");
    const bindings=await p.locator("#inside .figure-reference").evaluateAll(bs=>bs.map(b=>[b.closest("[data-comp]").dataset.comp,b.dataset.asset,b.dataset.region]));
    for(const [cid,fid,rid] of bindings){
      await p.evaluate(id=>popupCanvas.center(id),cid);
      const target=p.locator('#inside [data-comp="'+cid+'"] .figure-reference[data-asset="'+fid+'"][data-region="'+rid+'"]');
      await target.click();const modal=p.locator("#preview");
      const selected=await modal.locator(".region-tab[aria-pressed=true] b").innerText();
      const ordinal=await p.evaluate(([pid,fid,rid])=>data.logic.figureAssets[pid].find(f=>f.id===fid).regions.find(r=>r.id===rid).number,[pid,fid,rid]);
      assert.equal(Number(selected),ordinal);
      const targetIndex=await p.evaluate(([pid,fid,rid,cid])=>data.logic.figureAssets[pid].find(f=>f.id===fid).regions.find(r=>r.id===rid).targets.findIndex(t=>t.component===cid),[pid,fid,rid,cid]);
      assert.ok(targetIndex>=0);const zoom=modal.locator(".region-zoom");
      if(await zoom.count()){await zoom.locator("summary").click();await zoom.locator("canvas").waitFor();}
      await modal.locator(".target-link").nth(targetIndex).click();
      assert.ok(await p.locator('#inside [data-comp="'+cid+'"].match').count(),cid+" figure backlink");
      tally.references=(tally.references||0)+1;
    }
    for(const cid of ids){
      await openNode(cid,'#inside [data-comp="'+cid+'"]',false);tally.components++;await shot(cid);
      await ensureGraph();
      if(await p.locator("#inside .canvasarea").count())await members("page:"+pid+"/component:"+cid,"inside");
      else {
        const n=await p.locator("#inside").innerText();if(!n.trim())throw Error("Empty reading surface: "+cid);
        if(await p.locator("#inside .plain-reading").count())tally.statements+=await p.locator("#inside .plain-reading .term-line").count();
      }
      await p.locator("#back").click();await ensureGraph();
    }
    await p.locator("#close").click();
  }
  assert.deepEqual(errors,[]);console.log(JSON.stringify(tally));
 }finally{await b.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
