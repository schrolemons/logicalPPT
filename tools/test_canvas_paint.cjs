/* Browser regression on a running logic_tree viewer or an exported file:// canvas.
   node tools/test_canvas_paint.cjs URL [page id]
   Requires Playwright. CHROME_PATH can point to an installed Chromium browser. */
const assert = require("node:assert/strict");
const {chromium} = require("playwright");

async function verifyScopeGraphs(page){
  return page.evaluate(()=>{
    let scopes=0,wires=0,bridges=0,labels=0;
    function check(key,host,modes){
      const model=data.logic.levels[key];
      const pair=(a,b)=>JSON.stringify([a,b]);
      const membership=model.diamonds.flatMap((d,i)=>d.bindings.map(b=>{
        const id=":relation:"+i;
        return b.side==="from"?pair(b.node,id):pair(id,b.node);
      }));
      const flow=[...model.edges,...(host.dataset.context==="heading"?[]:(model.contextEdges||[]))].map(e=>pair(e.from,e.to));
      scopes++;
      for(const button of modes.querySelectorAll("[data-mode]")){
        button.click();
        const mode=button.dataset.mode,expected=mode==="member"?membership:mode==="flow"?flow:[];
        const visible=[...host.querySelectorAll(".canvaslink")].filter(p=>getComputedStyle(p).display!=="none"&&getComputedStyle(p).visibility==="visible");
        const actual=visible.map(p=>pair(p.dataset.from,p.dataset.to));
        if(JSON.stringify(actual.sort())!==JSON.stringify([...expected].sort()))throw Error(key+" / "+mode+": missing or extra projected wire");
        if(host.dataset.routeSet!=="all")throw Error(key+" did not open with all wires");
        let crosses=0;const drawn=[];
        for(const path of visible){
          if(path.getTotalLength()<=0)throw Error(key+": empty path");
          const points=JSON.parse(path.dataset.points);
          const svg=path.ownerSVGElement.viewBox.baseVal;
          if(points.some(p=>p.x<svg.x||p.y<svg.y||p.x>svg.x+svg.width||p.y>svg.y+svg.height))throw Error(key+": clipped SVG viewport");
          for(const [end,id] of [[points[0],path.dataset.from],[points.at(-1),path.dataset.to]]){
            const diamond=host.querySelector('[data-graph-key="'+CSS.escape(id)+'"].relation');
            if(!diamond)continue;
            const left=parseFloat(diamond.style.left),top=parseFloat(diamond.style.top);
            const dx=Math.abs(end.x-left-diamond.offsetWidth/2)/(diamond.offsetWidth*.493);
            const dy=Math.abs(end.y-top-diamond.offsetHeight/2)/(diamond.offsetHeight*.49);
            if(Math.abs(dx+dy-1)>.025)throw Error(key+" / "+id+": detached diamond");
          }
          const segments=WireRouter.segments(points);
          for(const s of segments)for(const t of drawn){
            if(s.h===t.h){
              if(Math.abs(s.pos-t.pos)<1.6&&Math.min(s.hi,t.hi)-Math.max(s.lo,t.lo)>2)throw Error(key+" / "+mode+": overlapping wires");
            }else{
              const h=s.h?s:t,v=s.h?t:s;
              const gap=Math.min(v.pos-h.lo,h.hi-v.pos,h.pos-v.lo,v.hi-h.pos);
              if(gap>.1)crosses++;
              else if(gap>=-.01)throw Error(key+" / "+mode+": wires touch at elbow");
            }
          }
          drawn.push(...segments);
        }
        if(host.querySelectorAll(".wire-jump").length!==crosses)throw Error(key+": unmarked crossing");
        const gaps=[];
        const world=host.querySelector(".canvasworld"),base=world.getBoundingClientRect();
        const scale=base.width/world.offsetWidth;
        const nodes=[...host.querySelectorAll(".graphnode:not([hidden])")].map(n=>n.getBoundingClientRect());
        const intersects=(a,b)=>a.left<b.right&&a.right>b.left&&a.top<b.bottom&&a.bottom>b.top;
        for(const tag of host.querySelectorAll(".wire-note:not([hidden])[data-placed=true]")){
          if(getComputedStyle(tag).visibility==="hidden")continue;
          const r=tag.getBoundingClientRect();
          if(nodes.some(n=>intersects(n,r))||gaps.some(n=>intersects(n,r)))throw Error(key+": label covers a member or a label");
          gaps.push(r);
          for(const s of drawn){
            const along=(v,x)=>v*scale+(x?base.left:base.top);
            const bounds=s.h?{left:along(s.lo,true),right:along(s.hi,true),top:along(s.pos,false)-1,bottom:along(s.pos,false)+1}:
              {left:along(s.pos,true)-1,right:along(s.pos,true)+1,top:along(s.lo,false),bottom:along(s.hi,false)};
            if(intersects(r,bounds))throw Error(key+": label crosses a wire");
          }
        }
        labels+=gaps.length;
        bridges+=crosses;wires+=visible.length;
      }
    }
    const deck=document.querySelector("#scroll"),inside=document.querySelector("#inside"),detail=document.querySelector("#detailModes");
    check("deck",deck,document.querySelector("#deckModes"));
    for(const p of pages){
      openPage(p.id,false,null,null,"graph");check("page:"+p.id,inside,detail);
      for(const c of p.components){
        openPage(p.id,false,c.id,null,"graph");
        check("page:"+p.id+"/component:"+c.id,inside,detail);
      }
    }
    closeDrawer();
    return {scopes,wires,bridges,labels};
  });
}

async function paintedEnds(page,id,mode){
  const samples=await page.evaluate(({id,mode})=>{
    const host=document.querySelector("#scroll"),bar=document.querySelector("#deckModes");
    if(host.dataset.wires!==mode)bar.querySelector('[data-mode="'+mode+'"]').click();
    deckCanvas.center(id);
    const area=host.querySelector(".canvasarea").getBoundingClientRect();
    return [...host.querySelectorAll(".canvaslink."+mode)].filter(p=>p.dataset.from===id||p.dataset.to===id).map(p=>{
      const length=p.getTotalLength(),from=p.dataset.from===id,coords=[];
      for(const offset of [4,7,10,15,20,27]){
        if(offset>length)continue;
        const v=p.getPointAtLength(from?offset:length-offset).matrixTransform(p.getScreenCTM());
        if(v.x>area.left+2&&v.x<area.right-2&&v.y>area.top+2&&v.y<area.bottom-2)coords.push([Math.round(v.x),Math.round(v.y)]);
      }
      return {edge:p.dataset.from+" → "+p.dataset.to,coords};
    });
  },{id,mode});
  assert.ok(samples.length,"No registered "+mode+" connections on "+id);
  const withInk=await page.screenshot();
  const style=await page.addStyleTag({content:"#scroll .canvaswires {visibility:hidden !important}"});
  const withoutInk=await page.screenshot();await style.evaluate(e=>e.remove());
  const reports=await page.evaluate(async({a,b,samples})=>{
    async function pixels(base64){
      const image=new Image();image.src="data:image/png;base64,"+base64;await image.decode();
      const canvas=document.createElement("canvas");canvas.width=image.width;canvas.height=image.height;
      const ctx=canvas.getContext("2d");ctx.drawImage(image,0,0);return [canvas.width,ctx.getImageData(0,0,canvas.width,canvas.height).data];
    }
    const [w,shown]=await pixels(a),[,blank]=await pixels(b);
    return samples.map(({edge,coords})=>{
      const hits=coords.filter(([x,y])=>{
        for(let dy=-1;dy<=1;dy++)for(let dx=-1;dx<=1;dx++){
          const i=((y+dy)*w+x+dx)*4;
          if(Math.max(...[0,1,2].map(k=>blank[i+k]-shown[i+k]))>36)return true;
        }
        return false;
      }).length;
      return {edge,hits,total:coords.length};
    });
  },{a:withInk.toString("base64"),b:withoutInk.toString("base64"),samples});
  for(const r of reports)assert.ok(r.total>=2&&r.hits>=Math.ceil(.65*r.total),JSON.stringify(r));
  return reports.length;
}

(async()=>{
  const [url,id]=process.argv.slice(2);
  if(!url)throw Error("Usage: node tools/test_canvas_paint.cjs URL [page id]");
  const browser=await chromium.launch({...(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{}),headless:true});
  try{
    const page=await browser.newPage({viewport:{width:1500,height:960}});
    const errors=[];page.on("pageerror",e=>errors.push(e.message));
    await page.goto(url);await page.waitForSelector("#scroll .pagecard");await page.evaluate(()=>document.fonts.ready);
    const target=id||await page.locator("#scroll .pagecard").first().getAttribute("data-page");
    const result=await verifyScopeGraphs(page);
    let pixelChecks=0;
    for(const width of [1500,960,430]){
      await page.setViewportSize({width,height:900});
      for(const steps of [-2,0,2]){
        await page.locator('#scroll button[aria-label="恢复阅读比例"]').click();
        for(let i=0;i<Math.abs(steps);i++)await page.locator('#scroll button[aria-label="'+(steps>0?"放大画布":"缩小画布")+'"]').click();
        for(const mode of ["member","flow"])pixelChecks+=await paintedEnds(page,target,mode);
      }
    }
    assert.deepEqual(errors,[]);console.log(JSON.stringify({...result,target,pixelChecks}));
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
