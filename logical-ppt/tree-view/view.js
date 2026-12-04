"use strict";
const $ = id => document.getElementById(id);
const list = x => Array.isArray(x) ? x : [];
function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
function button(label, fn, cls) {
  const b = el("button",label,cls);
  b.type = "button"; b.addEventListener("click",fn); return b;
}
let data, plan, pages, lex, usage, selected, openComp, resource, library = "nouns";
let revision, pending = false;
const pageCards = new Map();
const kindName = {nouns:"名词库",figures:"图片库",verbs:"动词库"};
const allEdges = node => [...list(node.edges),...list(node.diamonds).flatMap(d=>list(d.edges))];
const figureIDs = comp => [...new Set([...list(comp.figures),comp.ui?.figure,...list(comp.parallel?.members).map(m=>m.figure)].filter(Boolean))];
const textOf = c => c.text || list(c.tokens).map(t=>typeof t==="string" ? t :
  lex[t.n?"nouns":"verbs"]?.[t.n || t.v]?.word || "").join("");
const nameOf = comp => comp.title || list(comp.ui?.labels).join(" · ") || comp.ui?.kind || comp.id;
const roleOf = n => n.role || Object.values(n.position || {}).map(r=>typeof r==="string"?r:r.label||r.role).filter(Boolean).join("、");
const pg = p => String(pages.indexOf(p)+1).padStart(2,"0");
const pageBy = id => pages.find(p=>p.id===id);
const safeImage = src => typeof src==="string" && /^data:image\/(?:png|jpeg|webp|gif);base64,/i.test(src);
function thumb(id) {
  const f = lex.figures?.[id]; if (!f || !safeImage(f.src)) return null;
  const im = document.createElement("img");im.src=f.src;im.alt=f.word || f.purpose || id;return im;
}
const figureSelections=new Map();
function assetsOf(p){return p?data.logic.figureAssets?.[p.id]||[]:[];}
function openTarget(p,cid){
  if($("preview").open)$("preview").close();
  openPage(p.id,false,null,null,"graph");
  const n=popupCanvas?.nodes.get(cid);if(n){n.el.classList.add("match");popupCanvas.center(cid);}
}
function figureGallery(host,p,fid){
  const assets=assetsOf(p);host.replaceChildren();
  if(!assets.length)return;
  const asset=assets.find(f=>f.id===fid)||assets.find(f=>f.id===figureSelections.get(p.id))||assets[0];
  figureSelections.set(p.id,asset.id);
  const gallery=el("section",null,"asset-gallery");gallery.setAttribute("aria-label","独立图片素材");
  if(assets.length>1){
    const choices=el("nav",null,"asset-choices");choices.setAttribute("aria-label","本页图片");
    for(const f of assets){const b=button(null,()=>figureGallery(host,p,f.id));const im=thumb(f.id);if(im)b.append(im);b.append(el("span",f.title));b.setAttribute("aria-pressed",String(f===asset));choices.append(b);}
    gallery.append(choices);
  }
  const header=el("div",null,"asset-heading");header.append(el("h3",asset.title),el("small",asset.source));gallery.append(header);
  const image=thumb(asset.id),frame=el("div",null,"asset-frame"),stage=el("div",null,"asset-image");
  if(image){
    const size=()=>{if(image.naturalWidth)stage.style.setProperty("--ratio",String(image.naturalWidth/image.naturalHeight));};
    image.addEventListener("load",size,{once:true});size();stage.append(image);frame.append(stage);gallery.append(frame);
  }
  const key=p.id+"/"+asset.id,controls=el("nav",null,"region-tabs"),targets=el("section",null,"region-targets");
  controls.setAttribute("aria-label","图中分区");targets.setAttribute("aria-live","polite");
  const tags=[],boxes=[];
  const native=asset.kind==="原生形状图";
  if(native)gallery.classList.add("native-diagram");
  function choose(region){
    figureSelections.set(key,region.id);
    for(const [id,b] of [...boxes,...tags])b.setAttribute("aria-pressed",String(id===region.id));
    targets.replaceChildren();const lead=el("div",null,"target-heading");
    lead.append(el("strong","区域"+region.number+"　"+region.label),el("small",region.status));targets.append(lead);
    if(native&&image){
      const zoom=el("details",null,"region-zoom");zoom.append(el("summary","放大此区域"));
      zoom.addEventListener("toggle",async()=>{
        if(!zoom.open||zoom.querySelector("canvas"))return;
        try{await image.decode();}catch{return;}
        if(!zoom.open||!zoom.isConnected||zoom.querySelector("canvas"))return;
        const [x,y,w,h]=region.box,canvas=el("canvas");canvas.className="region-detail";canvas.setAttribute("role","img");canvas.setAttribute("aria-label",region.label);
        canvas.width=Math.round(w*image.naturalWidth);canvas.height=Math.round(h*image.naturalHeight);
        canvas.getContext("2d").drawImage(image,x*image.naturalWidth,y*image.naturalHeight,w*image.naturalWidth,h*image.naturalHeight,0,0,canvas.width,canvas.height);
        zoom.append(canvas);
      });
      targets.append(zoom);
    }
    for(const link of region.targets){
      const c=p.components.find(c=>c.id===link.component);if(!c)continue;
      const b=button(null,()=>openTarget(p,c.id),"target-link");
      b.append(el("strong",nameOf(c)+" ↗"),el("span",link.quote));targets.append(b);
    }
    if(!region.targets.length)targets.append(el("p","本页尚无对应的文字组件。","refnote"));
    if(region.reason)targets.append(el("p",region.reason,"readnote"));
  }
  asset.regions.forEach((r,i)=>{
    const label=String(r.number??i+1);
    const b=button(null,()=>choose(r),"region-tab");b.append(el("b",label),el("span",r.label));tags.push([r.id,b]);controls.append(b);
    if(image&&Array.isArray(r.box)&&r.box.length===4){
      const box=button(null,()=>choose(r),"region-anchor");box.title=r.label;box.setAttribute("aria-label",label+" "+r.label);
      ["left","top","width","height"].forEach((k,j)=>box.style[k]=100*r.box[j]+"%");box.append(el("b",label));stage.append(box);boxes.push([r.id,box]);
    }
  });
  if(tags.length){gallery.append(controls,targets);choose(asset.regions.find(r=>r.id===figureSelections.get(key))||asset.regions[0]);}
  host.append(gallery);
}
function picture(id,chosenPage,regionId){
  const uses=pages.filter(p=>assetsOf(p).some(f=>f.id===id));const p=uses.includes(chosenPage)?chosenPage:uses[0];
  if(!p)return;
  if(regionId)figureSelections.set(p.id+"/"+id,regionId);
  const dlg=$("preview"),body=$("modalBody");body.replaceChildren();$("previewTitle").textContent="图片素材";
  if(uses.length>1){
    const pick=el("select");pick.setAttribute("aria-label","图片使用页");
    for(const use of uses){const option=el("option","P"+pg(use)+" "+use.title);option.value=use.id;option.selected=use===p;pick.append(option);}
    body.append(pick);pick.onchange=()=>figureGallery(stage,pageBy(pick.value),id);
  }
  const stage=el("div");body.append(stage);figureGallery(stage,p,id);
  dlg.classList.add("is-figure");dlg.addEventListener("close",()=>dlg.classList.remove("is-figure"),{once:true});
  if(!dlg.open)dlg.showModal();
}

function indexUsage() {
  const index={nouns:new Map(),verbs:new Map(),figures:new Map()};
  function add(kind,id,p,c,clause) {
    if (!id || !lex[kind]?.[id]) return;
    if (!index[kind].has(id)) index[kind].set(id,[]);
    index[kind].get(id).push({p,c,clause});
  }
  for (const p of pages) for (const c of list(p.components)) {
    for (const id of figureIDs(c)) add("figures",id,p,c);
    const texts=new Map(list(c.clauses).map(s=>[s.id,s]));
    const found=new Set();
    for(const n of data.logic.levels["page:"+p.id+"/component:"+c.id]?.nodes||[]){
      const seen=new Set();
      for(const t of n.terms||[]){
        const key=t.pos+"/"+t.id;
        if(!t.id||seen.has(key))continue;
        seen.add(key);found.add(key);add(t.pos==="n"?"nouns":"verbs",t.id,p,c,texts.get(n.id));
      }
    }
    const node=data.logic.levels["page:"+p.id]?.nodes.find(n=>n.id===c.id);
    for(const text of [...(node?.description||[]),...(c.tables||[]).flat(2)]){
      for(const t of data.logic.sourceTerms?.[text]||[]){
        const key=t.pos+"/"+t.id;
        if(!t.id||found.has(key))continue;
        found.add(key);add(t.pos==="n"?"nouns":"verbs",t.id,p,c);
      }
    }
  }
  for(const p of pages)for(const f of assetsOf(p))if(!(index.figures.get(f.id)||[]).some(x=>x.p===p))add("figures",f.id,p,null);
  return index;
}
function drawLibrary() {
  const tabs = $("tabs");tabs.replaceChildren();
  Object.entries(kindName).forEach(([k,label])=>{
    const b=button(label,()=>{library=k;resource=null;drawLibrary();mark();},"tab");
    b.setAttribute("aria-pressed",String(k===library));tabs.append(b);
  });
  const target=$("resources");target.replaceChildren();
  const entries = Object.entries(lex[library] || {}).filter(([id])=>plan.view!=="pptx" || usage[library].has(id));
  entries.sort((a,b)=>(usage[library].get(b[0])?.length||0)-(usage[library].get(a[0])?.length||0));
  for (const [id,item] of entries) {
    const refs = usage[library].get(id)||[], active = id===resource;
    const row=el("div",null,"resource"+(active?" active":""));
    const b=button(null,()=>{resource=active?null:id;drawLibrary();mark();});
    b.setAttribute("aria-expanded",String(active));
    if(library==="figures"){const im=thumb(id);if(im)b.append(im);}
    b.append(el("span",item.word || item.purpose || item.locator || id),
      el("span",library==="figures"?(refs[0]?"P"+pg(refs[0].p):""):String(refs.length)+" 处","uses"));
    if(library!=="figures"){
      row.dataset.term=id;
      b.prepend(el("span",id,"bank-code "+(library==="nouns"?"lex-n":"lex-v")));
    }
    row.append(b);
    if(active) {
      const description=[item.type,item.meaning || item.locator].filter(Boolean).join(" · ");
      if(description)row.append(el("p",description));
      const pagesUsed=[...new Set(refs.map(r=>r.p))];
      const hasImage=library==="figures"&&safeImage(item.src);
      if(hasImage)row.append(button("查看原图",()=>picture(id,pagesUsed[0]),"figlink"));
      if(pagesUsed.length&&!(hasImage&&pagesUsed.length===1)){
        const select=el("select",null,"usage-page");select.setAttribute("aria-label","定位“"+item.word+"”的使用页");
        select.append(new Option("使用页（"+pagesUsed.length+"）",""));
        for(const page of pagesUsed)select.append(new Option("P"+pg(page)+"　"+page.title,page.id));
        select.onchange=()=>{
          const hit=refs.find(r=>r.p.id===select.value);if(!hit)return;
          select.value="";if(innerWidth<900)setLibrary(false);
          if(library==="figures")picture(id,hit.p);else openPage(hit.p.id,true,hit.c.id,hit.clause?.id);
        };
        row.append(select);
      }
    }
    target.append(row);
  }
  if (!entries.length)target.append(el("p","当前底稿没有登记此类资源。","refnote"));
}
function setLibrary(visible){$("library").hidden=!visible;$("showLib").hidden=visible;}
let deckCanvas, popupCanvas;
const views=new Map();
function mark(){
  const used=new Set((usage[library].get(resource)||[]).map(r=>r.p.id));
  for(const [id,b] of pageCards){
    b.classList.toggle("match",used.has(id));b.setAttribute("aria-expanded",String(selected===id));
  }
}
function fields(node,sharedGoal){
  const dl=el("dl",null,"logicfields");
  function row(label,value,port,kind,context=""){
    const field=el("div");field.dataset.port=port;field.dataset.field=kind;
    const dt=el("dt",label),dd=el("dd",value);
    if(kind==="position")dt.title="逻辑类型/当前成分所处于的逻辑位置";
    if(context)dd.title=context;
    field.append(dt,dd);dl.append(field);
  }
  const normalize=value=>(value||"").replace(/[\s。；，？！]/g,"");
  const duplicate=node.terms&&node.description.some(line=>normalize(line)===normalize(node.goal));
  if(!node.inferredRoleTitle&&!(node.terms&&(node.goal===sharedGoal||duplicate)))row("目标",node.goal,"goal","goal");
  if(node.links.outgoing.length)row("逻辑承接点",node.hook,"hook","hook");
  const memberships=list(node.memberships);
  if(!memberships.length&&(!node.terms||!["本层成员","正文"].includes(node.position)))row("逻辑类型/位置",node.position,"position","position");
  for(const m of memberships){
    const role=m.label||m.role, pattern=m.pattern||"", label=pattern?pattern+" · "+role:role;
    const duplicate=memberships.some(x=>x!==m && x.pattern===m.pattern && (x.label||x.role)===role);
    const value=duplicate?label+"（"+(m.axis||m.diamond.slice(1))+ "）":label;
    row("逻辑类型/位置",value,m.portId||"position"+m.diamond,"position",[m.axis,node.position].filter(Boolean).join(" · "));
  }
  return dl;
}
const levelNames={deck:"页间组织",page:"页内组件",paragraph:"段落论证"};
let catalogLevel="deck";
function setCatalog(open){
  $("catalogPanel").hidden=!open;$("toggleCatalog").setAttribute("aria-expanded",String(open));
  if(open&&innerWidth<760)setLibrary(false);
}
function drawCatalog(layer=catalogLevel){
  catalogLevel=layer;
  const tabs=$("catalogTabs"),body=$("catalogBody");tabs.replaceChildren();body.replaceChildren();
  for(const [key,title] of Object.entries(levelNames)){
    const b=button(title,()=>drawCatalog(key),"layer-tab");b.setAttribute("aria-pressed",String(key===layer));tabs.append(b);
  }
  const graph=data.logic;
  const scope=layer==="deck"?"deck":layer==="page"&&selected?"page:"+selected:layer==="paragraph"&&openComp?"page:"+selected+"/component:"+openComp:null;
  const applicable=new Set((scope&&graph.levels[scope]?.diamonds||[]).map(d=>d.label));
  const names=[...graph.catalogs[layer]].sort((a,b)=>Number(applicable.has(b))-Number(applicable.has(a))||Number(!!graph.meetingPatterns[b])-Number(!!graph.meetingPatterns[a]));
  const header=el("div",null,"catalog-caption");header.append(el("strong",levelNames[layer]),el("small",names.length+" 种范式"));body.append(header);
  const basics=el("details",null,"general-patterns");basics.append(el("summary",applicable.size?"其他范式":"全部范式"));
  const inScope=layer==="deck"||layer==="page"&&selected||layer==="paragraph"&&openComp;
  if(!inScope)basics.open=true;
  let first=true;
  for(const name of names){
    const entry=el("details",null,"catalog-entry"),summary=el("summary"),recipe=graph.meetingPatterns[name];
    const roles=recipe?.[1]||graph.catalog[name]||[];
    summary.append(el("i",recipe?"◇":"·","pattern-symbol"),el("span",name),el("span","⌄","disclosure"));entry.append(summary);
    const parts=el("div",null,"catalog-parts");
    for(const term of roles){
      const chip=el("span",null,"role-chip");
      chip.append(document.createTextNode(term.replace(/[?+*]$/,"")));
      if(/[?+*]$/.test(term))chip.append(el("small",term.endsWith("?")?"可选":term.endsWith("*")?"可选·可重复":"可重复"));
      parts.append(chip);
    }
    entry.append(parts);entry.open=first&&applicable.size===1&&applicable.has(name);first=false;(applicable.has(name)?body:basics).append(entry);
  }
  if(basics.childElementCount>1)body.append(basics);
}
function relationMap(rel,level){
  const names=new Map(level.nodes.map(n=>[n.id,n]));
  const byId=new Map(rel.bindings.map(v=>[v.node,v]));
  const diagram=el("section",null,"relation-map");
  const ids=rel.bindings.map(b=>b.node), edges=rel.edges||[];
  const columns=edges.length?LogicCanvas.stages(ids,edges):ids.map(id=>[id]);
  if(!columns)return diagram;
  const process=el("div",null,"process-map"),svgNS="http://www.w3.org/2000/svg";
  const svg=document.createElementNS(svgNS,"svg");svg.classList.add("process-wires");svg.setAttribute("aria-hidden","true");
  process.style.minWidth="max(100%, "+(columns.length*114+(columns.length-1)*44)+"px)";
  process.append(svg);diagram.append(process);
  const chips=new Map();
  for(const ids of columns){
    const col=el("div",null,"process-column");process.append(col);
    for(const id of ids){
      const node=names.get(id), role=byId.get(id), title=node.summaryTitle||node.screen;
      const box=el("div",null,"map-node");box.dataset.member=id;
      if(role.role!==title)box.append(el("span",role.role,"map-role"));
      box.append(el("strong",role.label&&role.label!==role.role?role.label:title));col.append(box);chips.set(id,box);
    }
  }
  const reflow=()=>{
    if(!process.isConnected||!process.clientWidth)return;
    const frame=process.getBoundingClientRect();
    svg.setAttribute("viewBox","0 0 "+frame.width+" "+frame.height);svg.replaceChildren();
    const rects=new Map([...chips].map(([id,box])=>{const r=box.getBoundingClientRect();return [id,{l:r.left-frame.left,r:r.right-frame.left,t:r.top-frame.top,b:r.bottom-frame.top}];}));
    const occupied=[];
    function port(id,other,out){
      const box=rects.get(id), peers=edges.filter(e=>(out?e.from:e.to)===id).map(e=>out?e.to:e.from);
      peers.sort((a,b)=>rects.get(a).t-rects.get(b).t);
      const step=Math.min(10,(box.b-box.t-10)/peers.length);
      return {x:out?box.r:box.l,y:(box.b+box.t)/2+(peers.indexOf(other)-(peers.length-1)/2)*step};
    }
    for(const e of edges){
      const a=port(e.from,e.to,true),b=port(e.to,e.from,false);
      const boxes=[...rects.values()];
      let pts=WireRouter.route(a,b,1,-1,boxes,occupied,[]);
      if(WireRouter.blocked(WireRouter.segments(pts),boxes)||WireRouter.conflicts(WireRouter.segments(pts),occupied))
        pts=WireRouter.corridor(a,b,1,boxes,occupied)||pts;
      occupied.push(...WireRouter.segments(pts));
      const path=document.createElementNS(svgNS,"path");path.dataset.from=e.from;path.dataset.to=e.to;
      path.setAttribute("d",pts.map((pt,i)=>(i?"L":"M")+pt.x+" "+pt.y).join(" "));svg.append(path);
      const head=document.createElementNS(svgNS,"path");head.setAttribute("d","M"+(b.x-5)+" "+(b.y-3)+" l5 3 -5 3");svg.append(head);
    }
  };
  const ro=new ResizeObserver(reflow);ro.observe(process);for(const box of chips.values())ro.observe(box);requestAnimationFrame(reflow);
  $("preview").addEventListener("close",()=>ro.disconnect(),{once:true});
  return diagram;
}
function relationDialog(rel,level){
  const body=$("modalBody");body.replaceChildren();$("preview").classList.add("is-relation");
  $("preview").addEventListener("close",()=>$("preview").classList.remove("is-relation"),{once:true});
  $("previewTitle").textContent=rel.label;
  if(rel.axis)body.append(el("h3",rel.axis,"relation-axis"));
  body.append(relationMap(rel,level));
  if(rel.edges.length){
    const group=el("section",null,"proof-list");group.append(el("h4","连线依据"));
    const names=new Map(level.nodes.map(n=>[n.id,n.summaryTitle]));
    for(const [idx,e] of rel.edges.entries()){
      const entry=el("details",null,"proof"),summary=el("summary");
      summary.append(el("span",String(idx+1).padStart(2,"0"),"proof-number"),el("span",e.type||names.get(e.from)),el("span","⌄","disclosure"));
      const proof=el("div",null,"proof-content");
      if(e.reason)proof.append(el("p",e.reason));
      const facts=el("dl",null,"proof-facts");
      for(const [label,value] of [["上游依据",e.prefixEvidence?.map(x=>x[1]).join("、")],["承接问题",e.hook],["屏显回答",e.answerQuote]]){
        if(value){facts.append(el("dt",label),el("dd",value));}
      }
      proof.append(facts);entry.append(summary,proof);group.append(entry);
    }
    body.append(group);
  }
  $("preview").showModal();
}

function graph(host,key,make,width){
  const level=data.logic.levels[key];
  const edges=new Map(level.edges.map(e=>[e.id,e]));
  const groups=level.diamonds.map(d=>({...d,edges:d.edgeIds.map(id=>edges.get(id))}));
  const modeBar=$(key==="deck"?"deckModes":"detailModes");
  const entries=level.contextEdges||[];
  // One paragraph with a single entry reads as a heading followed by the first step.
  const introductory=level.level==="分句"&&entries.length===1&&level.edges.length>0;
  host.dataset.context=introductory?"heading":"node";
  if(introductory){
    const question=$("scopeQuestion");question.textContent=level.contextQuestion;question.hidden=false;
  }
  const canvas=LogicCanvas.create(host,{items:level.nodes,groups,flowEdges:[...(introductory?[]:entries),...level.edges],contextQuestion:!introductory&&entries.length?level.contextQuestion:null,depth:level.level,width,card:make,modeBar,
    initial:views.get(key),save:state=>views.set(key,state),explain:r=>relationDialog(r,level)});
  const citations=new Map();
  for(const node of level.nodes){
    const ref=node.links.source;if(!ref)continue;
    if(!citations.has(ref))citations.set(ref,new Set());
    citations.get(ref).add(node.summaryTitle||node.screen);
  }
  if(citations.size){
    const source=button("出处",()=>{
      $("previewTitle").textContent="本层出处";
      const body=$("modalBody");body.replaceChildren();
      for(const [ref,names] of citations){
        const group=el("div",null,"source-record");
        group.append(el("strong",[...names].join("、")),el("p",ref));body.append(group);
      }
      $("preview").showModal();
    },"scope-citations");
    modeBar.append(source);modeBar.hidden=false;
  }
  return canvas;
}
function termContent(terms){
  const content=document.createDocumentFragment();
  for(const t of terms){
    if(!t.id){content.append(document.createTextNode(t.text));continue;}
    const word=el("span",t.text,"term-ref lex-"+t.pos);
    word.dataset.term=t.id;
    word.title=(t.pos==="n"?"名词库":"动词库")+" · "+t.id+" · "+t.text;
    word.setAttribute("aria-label",word.title);
    content.append(word);
  }
  return content;
}
function printedContent(text){
  const tokens=data.logic.sourceTerms?.[text];
  return tokens?termContent(tokens):document.createTextNode(text);
}
function termLine(terms){
  const line=el("p",null,"term-line");line.append(termContent(terms));return line;
}

function nodeCard(node,lead,open,sharedGoal){
  const b=el("article",null,"contentnode");
  if(open)b.addEventListener("click",e=>{if(!e.target.closest("button,a"))open();});
  if(lead && lead!==node.summaryTitle && !["屏显原文","要点名","组件","分句","正文"].includes(lead))b.append(el("small",lead,"nodekicker"));
  const title=open?button(node.summaryTitle,open,"nodetitle nodeopen"):el("strong",node.summaryTitle,"nodetitle");
  const titleIsText=node.terms&&node.screen.trim()===node.summaryTitle.trim();
  if(titleIsText){title.replaceChildren(termContent(node.terms));b.append(title);}
  else if(!node.terms||!["要点","分句","屏显原文","解释要点","正文"].includes(node.summaryTitle))b.append(title);
  const description=node.description.filter(text=>text.trim()!==node.summaryTitle.trim());
  if(node.terms){b.classList.add("is-clause");if(!titleIsText)b.append(termLine(node.terms));}
  else if(description.length){
    const body=el("p",null,"description");
    for(const [i,text] of description.entries()){if(i)body.append("　");body.append(printedContent(text));}
    b.append(body);
  }
  const inputs=node.figureInputs||[];
  if(inputs.length){
    const regionLinks=el("nav",null,"component-regions");regionLinks.setAttribute("aria-label","本组件解释的图中区域");
    const page=pageBy(selected),assets=assetsOf(page);
    for(const ref of new Map(inputs.map(r=>[r.asset+"/"+r.region,r])).values()){
      const index=assets.findIndex(a=>a.id===ref.asset),asset=assets[index];
      if(!asset)continue;
      const figure=asset.title.match(/(?:图|Fig(?:ure)?\.?)[\s]*\d+[A-Za-z]?/i)?.[0]||"本页图"+(index+1);
      const chip=button(figure+" · 区域"+ref.number+"　"+ref.label,()=>picture(ref.asset,page,ref.region),"figure-reference");
      chip.dataset.asset=ref.asset;chip.dataset.region=ref.region;chip.title=ref.quote;regionLinks.append(chip);
    }
    b.append(regionLinks);
  }
  b.append(fields(node,sharedGoal));
  if(!b.querySelector("[data-port=goal]"))(b.querySelector(".description,.term-line")||title).dataset.port="goal";
  return b;
}

function renderPages(){
  deckCanvas?.dispose();pageCards.clear();
  deckCanvas=graph($("scroll"),"deck",n=>{
    const p=pageBy(n.id),b=nodeCard(n,"P"+pg(p)+"　"+roleOf(p),()=>openPage(p.id));
    b.classList.add("pagecard");b.dataset.page=p.id;pageCards.set(p.id,b);return b;
  },252);mark();
}
function navigate(id,cid){
  const hash=id?"#"+id+(cid?"/"+cid:""):"";
  if(location.hash!==hash)history.replaceState(null,"",location.href.split("#")[0]+hash);
}
function pointList(host, level, group) {
  host.replaceChildren();host.className="points-host";
  const nodes=new Map(level.nodes.map(n=>[n.id,n]));
  const links=level.edges.filter(e=>group.edgeIds.includes(e.id));
  const panel=el("section",null,"points-panel");host.append(panel);
  const heading=group.bindings.find(b=>b.role==="清单主题");
  const head=el("header",null,"points-header");head.append(el("span","要点清单","map-role"));
  head.append(el("h3",group.axis||(heading?nodes.get(heading.node).screen:"要点与释义")));panel.append(head);
  for(const binding of group.bindings.filter(b=>b.role==="要点名")){
    const item=nodes.get(binding.node);
    const row=el("article",null,"point-row");row.dataset.point=item.id;
    const linked=links.filter(e=>e.from===item.id).map(e=>nodes.get(e.to));
    const title=linked.length?item.screen:binding.label||item.summaryTitle;
    const heading=el("h4");heading.append(printedContent(title));row.append(heading);
    const body=el("div",null,"point-body");
    for(const node of linked.length?linked:[item]){
      if(node.screen!==title)body.append(node.terms?termLine(node.terms):el("p",node.screen));
    }
    row.append(body);panel.append(row);
  }
}

function comparisonTables(host,comp,level){
  host.replaceChildren();host.className="points-host";
  const panel=el("section",null,"matrix-panel");
  for(const rows of comp.tables){
    if(!rows.length)continue;
    const table=el("table"),head=el("thead"),body=el("tbody");
    for(const [i,values] of rows.entries()){
      const tr=el("tr");
      for(const [j,value] of values.entries()){
        const cell=el(!i||!j?"th":"td");cell.append(printedContent(value));
        if(!i||!j)cell.scope=i?"row":"col";
        tr.append(cell);
      }
      (i?body:head).append(tr);
    }
    table.append(head,body);panel.append(table);
  }
  const printed=new Set(comp.tables.flat(2));
  for(const n of level.nodes){
    const row=comp.clauses.find(s=>s.id===n.id);
    if(!row||row.cell||printed.has(n.screen)||n.screen===comp.title)continue;
    panel.append(n.terms?termLine(n.terms):el("p",n.screen));
  }
  host.append(panel);
}
function inside(p,cid,highlight,surface){
  popupCanvas?.dispose();
  $("scopeQuestion").hidden=true;$("scopeQuestion").textContent="";
  const comp=list(p.components).find(c=>c.id===cid),key="page:"+p.id+(comp?"/component:"+comp.id:"");
  $("pageTitle").textContent=comp?nameOf(comp):p.title;
  $("pageMeta").textContent="P"+pg(p)+"　/　"+(comp?"段落逻辑":"组件关系");
  $("back").hidden=!comp;
  $("back").onclick=()=>{openPage(p.id);popupCanvas?.nodes.get(cid)?.el.focus({preventScroll:true});};
  const parent=data.logic.levels[comp?"page:"+p.id:"deck"].nodes.find(n=>n.id===(comp?comp.id:p.id));
  // The enclosing card already exposes its fields one level up.
  const hasAssets=assetsOf(p).length>0;
  const level=data.logic.levels[key];
  const listGroup=comp && level.diamonds.length===1 && level.diamonds[0].label==="要点清单"?level.diamonds[0]:null;
  const diagram=comp&&assetsOf(p).find(a=>{
    const linked=a.regions.some(r=>r.targets.some(t=>t.component===comp.id));
    return (a.kind==="原生形状图"&&linked)||(!level.nodes.length&&(linked||figureIDs(comp).includes(a.id)));
  });
  const imageMode=(diagram||!comp&&hasAssets)&&(surface!=="graph"||!level.nodes.length);
  if(diagram&&imageMode){
    const r=diagram.regions.find(r=>r.targets.some(t=>t.component===comp.id));
    if(r)figureSelections.set(p.id+"/"+diagram.id,r.id);
    $("pageMeta").textContent="P"+pg(p)+"　/　"+(diagram.kind==="原生形状图"?"示意图":"论文图")+(r?" · 区域"+r.number:"");
  }
  const tableMode=Boolean(comp?.tables?.length)&&!highlight&&surface!=="graph"&&!imageMode;
  if(tableMode)$("pageMeta").textContent="P"+pg(p)+"　/　对照表";
  const listMode=listGroup&&!highlight&&surface!=="graph";
  const primary=$("assetMode"), secondary=$("nodeMode");
  $("surfaces").hidden=!level.nodes.length||!(listGroup||diagram||comp?.tables?.length||!comp&&hasAssets);
  primary.textContent=listGroup?"要点清单":diagram?"示意图":comp?.tables?.length?"对照表":"图片素材";
  secondary.textContent=comp?"段落图":"组件图";
  primary.setAttribute("aria-pressed",String(Boolean(imageMode||listMode||tableMode)));
  secondary.setAttribute("aria-pressed",String(!imageMode&&!listMode&&!tableMode));
  primary.onclick=()=>openPage(p.id,false,cid,null,listGroup?"list":"image");
  secondary.onclick=()=>openPage(p.id,false,cid,null,"graph");
  const plain=comp&&!tableMode&&!listMode&&!imageMode&&surface!=="graph"&&!highlight&&level.nodes.length<=1;
  if(plain){
    popupCanvas=null;$("detailModes").replaceChildren();$("detailModes").hidden=true;
    const host=$("inside");host.className="points-host";host.replaceChildren();
    const section=el("article",null,"plain-reading");host.append(section);
    for(const n of level.nodes)section.append(n.terms?termLine(n.terms):el("p",n.screen));
    const refs=level.readingContext?.references||[];if(refs.length){const note=el("details");note.append(el("summary","原稿出处"),el("p",refs.join(" · ")));section.append(note);}
    if(!section.childElementCount)section.append(el("p",comp.title||""));
    return;
  }
  if(tableMode){popupCanvas=null;$("detailModes").replaceChildren();$("detailModes").hidden=true;comparisonTables($("inside"),comp,level);return;}
  if(listMode){
    popupCanvas=null;$("detailModes").replaceChildren();$("detailModes").hidden=true;
    pointList($("inside"),level,listGroup);return;
  }
  if(imageMode){
    popupCanvas=null;$("inside").className="asset-host";$("detailModes").replaceChildren();$("detailModes").hidden=true;
    figureGallery($("inside"),p,diagram?.id);return;
  }
  const display=$("inside");display.className="canvashost";
  popupCanvas=graph(display,key,node=>{
    if(!comp){
      const c=list(p.components).find(c=>c.id===node.id);
      const b=nodeCard(node,c.ui?.kind||"组件",()=>openPage(p.id,false,c.id));
      b.dataset.comp=c.id;
      return b;
    }
    const s=list(comp.clauses).find(s=>s.id===node.id);
    const b=nodeCard(node,node.unitKind&&node.unitKind!=="分句"?node.unitKind:s?(s.role||"分句"):node.type,
      node.figure?()=>picture(node.figure,p):null,parent.goal);
    b.dataset.sid=node.id;
    if(node.figure){const im=thumb(node.figure);if(im){im.className="nodethumb";b.insertBefore(im,b.querySelector("dl"));}}
    if(node.id===highlight)b.classList.add("match");return b;
  },comp?248:258);
  if(highlight)popupCanvas.center(highlight);
}
function openPage(id,scroll=false,cid=null,sid=null,surface=null){
  const p=pageBy(id);if(!p)return;
  if(cid&&!list(p.components).some(c=>c.id===cid))cid=null;
  selected=id;openComp=cid;$("jumpPage").value=id;drawCatalog(cid?"paragraph":"page");
  $("drawer").hidden=false;inside(p,cid,sid,surface);mark();navigate(id,cid);
  if(scroll || innerWidth>=1050)requestAnimationFrame(()=>deckCanvas.center(id));
  $("drawer").focus({preventScroll:true});
}
function closeDrawer(){
  const id=selected;selected=openComp=null;$("jumpPage").value="";drawCatalog("deck");popupCanvas?.dispose();popupCanvas=null;
  $("drawer").hidden=true;navigate(null);mark();pageCards.get(id)?.focus({preventScroll:true});
}
function deepLink(){
  const [p,c]=location.hash.slice(1).split("/");
  if(pageBy(p))openPage(p,true,c);else if(selected)closeDrawer();
}
function accept(payload){
  data=payload;plan=data.plan;lex=plan.lexicon||{};pages=list(plan.deck?.pages);usage=indexUsage();
  $("paper").textContent=plan.paper?.title||"论文分享";document.title=$("paper").textContent+" · logicalPPT";
  $("count").textContent=pages.length+"页";$("provenance").textContent=plan.view==="pptx"?"原稿提取 · 逻辑释读":"底稿声明";
  $("provenance").title=plan.paper?.file||"";$("run").hidden=plan.view==="pptx"||!data.ticket;
  const jump=$("jumpPage");jump.replaceChildren(el("option","定位页…"));
  jump.firstChild.value="";
  for(const p of pages){const opt=el("option","P"+pg(p)+"　"+p.title);opt.value=p.id;jump.append(opt);}
  jump.onchange=()=>{if(jump.value)openPage(jump.value,true);};
  drawLibrary();drawCatalog();renderPages();deepLink();
}
$("hideLib").onclick=()=>setLibrary(false);$("showLib").onclick=()=>setLibrary(true);
$("close").onclick=closeDrawer;$("dismiss").onclick=()=>$("preview").close();
$("logicFile").onclick=()=>{
  const link=document.createElement("a");const url=URL.createObjectURL(new Blob([JSON.stringify(data.logic,null,2)],{type:"application/json"}));
  link.href=url;link.download=(plan.paper?.title||"logicalPPT")+"_逻辑关系.json";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
};
document.addEventListener("keydown",e=>{
  if(e.key==="Escape"&&!$("drawer").hidden&&!$("preview").open){
    if(openComp)openPage(selected);else closeDrawer();
  }
});
$("run").onclick=async()=>{
  const run=$("run");run.disabled=true;run.textContent="正在检查";
  try{
    const resp=await fetch("/api/run",{method:"POST",headers:{"X-LogicalPPT":data.ticket,"X-LogicalPPT-Draft":data.draftDigest}});
    const report=await resp.json();if(!resp.ok)throw Error(report.error);
    $("previewTitle").textContent="检查结果";const body=$("modalBody");body.replaceChildren(el("p","结构 · "+(report.structure.ok?"通过":"需修订")),el("p","语义 · "+report.semantics.status));
    for(const f of [...list(report.structure.errors),...list(report.semantics.findings)])body.append(el("p",[f.at||f.id,f.status,f.message||f.reason].filter(Boolean).join(" · "),"refnote"));
    if(report.semantics.reason)body.append(el("p",report.semantics.reason));
    const link=el("a","下载回执");const blob=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:"application/json"}));link.href=blob;link.download="逻辑树回执.json";
    $("preview").addEventListener("close",()=>URL.revokeObjectURL(blob),{once:true});body.append(link);$("preview").showModal();
  }catch(e){$("previewTitle").textContent="检查未完成";$("modalBody").replaceChildren(el("p",e.message));$("preview").showModal();}
  finally{run.disabled=false;run.textContent="运行检查";}
};
async function api(path){const r=await fetch(path,{cache:"no-store"}),v=await r.json();if(!r.ok)throw Error(v.error||r.status);return v;}
async function monitor(){
  if(document.hidden||pending)return;pending=true;
  try{const r=await api("/api/revision");if(r.revision!==revision){const body=await api("/api/data");accept(body);revision=body.revision;}}
  catch(e){$("provenance").textContent="读取更新失败 · "+e.message;}finally{pending=false;}
}
window.addEventListener("hashchange",()=>{if(plan)deepLink();});
$("toggleCatalog").onclick=()=>setCatalog($("catalogPanel").hidden);
$("hideCatalog").onclick=()=>setCatalog(false);
$("showLib").onclick=()=>{if(innerWidth<760)setCatalog(false);setLibrary(true);};
function responsivePanel(query,panel,set){
  const media=matchMedia(query);
  let dockedOpen=true;
  set(!media.matches);
  media.addEventListener("change",()=>{
    if(media.matches){
      dockedOpen=!panel.hidden;
      set(false);
    }else set(dockedOpen);
  });
}
responsivePanel("(max-width:1119px)",$("catalogPanel"),setCatalog);
responsivePanel("(max-width:899px)",$("library"),setLibrary);
(async()=>{try{
  const embedded=$("embedded");if(embedded){accept(JSON.parse(embedded.textContent));return;}
  const body=await api("/api/data");accept(body);revision=body.revision;setInterval(monitor,4000);
}catch(e){$("paper").textContent="读取失败";$("scroll").replaceChildren(el("p",e.message));}})();
