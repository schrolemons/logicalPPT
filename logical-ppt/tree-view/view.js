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
  function choose(region){
    figureSelections.set(key,region.id);
    for(const [id,b] of [...boxes,...tags])b.setAttribute("aria-pressed",String(id===region.id));
    targets.replaceChildren();const lead=el("div",null,"target-heading");
    lead.append(el("strong",region.label),el("small",region.status));targets.append(lead);
    for(const link of region.targets){
      const c=p.components.find(c=>c.id===link.component);if(!c)continue;
      const b=button(null,()=>openTarget(p,c.id),"target-link");
      b.append(el("strong",nameOf(c)+" ↗"),el("span",link.quote));targets.append(b);
    }
    if(!region.targets.length)targets.append(el("p","本页尚无对应的文字组件。","refnote"));
    if(region.reason)targets.append(el("p",region.reason,"readnote"));
  }
  asset.regions.forEach((r,i)=>{
    const label=String(i+1);
    const b=button(null,()=>choose(r),"region-tab");b.append(el("b",label),el("span",r.label));tags.push([r.id,b]);controls.append(b);
    if(image&&Array.isArray(r.box)&&r.box.length===4){
      const box=button(null,()=>choose(r),"region-anchor");box.title=r.label;box.setAttribute("aria-label",label+" "+r.label);
      ["left","top","width","height"].forEach((k,j)=>box.style[k]=100*r.box[j]+"%");box.append(el("b",label));stage.append(box);boxes.push([r.id,box]);
    }
  });
  if(tags.length){gallery.append(controls,targets);choose(asset.regions.find(r=>r.id===figureSelections.get(key))||asset.regions[0]);}
  host.append(gallery);
}
function picture(id,chosenPage){
  const uses=pages.filter(p=>assetsOf(p).some(f=>f.id===id));const p=uses.includes(chosenPage)?chosenPage:uses[0];
  if(!p)return;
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
    for (const s of list(c.clauses)) for (const t of list(s.tokens)) {
      if (t?.n) add("nouns",t.n,p,c,s);
      if (t?.v) add("verbs",t.v,p,c,s);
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
    row.append(b);
    if(active) {
      const description=[item.type,item.meaning || item.locator].filter(Boolean).join(" · ");
      if(description)row.append(el("p",description));
      if(library==="figures" && safeImage(item.src))row.append(button("查看原图",()=>picture(id),"figlink"));
      const links=el("div",null,"usage");
      for(const p of new Set(refs.map(r=>r.p))){
        const hit=refs.find(r=>r.p===p);
        links.append(button("P"+pg(p),()=>{if(innerWidth<=620)setLibrary(false);if(library==="figures")picture(id,p);else openPage(p.id,true,hit.c.id,hit.clause?.id);}));
      }
      row.append(links);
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
  const duplicate=node.syntax&&node.description.some(line=>normalize(line)===normalize(node.goal));
  if(node.syntax&&(node.goal===sharedGoal||duplicate)){
    const port=el("span",null,"shared-goal-port");port.dataset.port="goal";port.title=node.goal;dl.append(port);
  }else row("目标",node.goal,"goal","goal");
  if(node.links.outgoing.length||!node.syntax)row("逻辑承接点",node.hook,"hook","hook");
  const memberships=list(node.memberships);
  if(!memberships.length&&(!node.syntax||node.position!=="本层成员"))row("逻辑类型/位置",node.position,"position","position");
  for(const m of memberships){
    const role=m.label||m.role, pattern=m.pattern||"", label=pattern?pattern+" · "+role:role;
    const duplicate=memberships.some(x=>x!==m && x.pattern===m.pattern && (x.label||x.role)===role);
    const value=duplicate?label+"（"+(m.axis||m.diamond.slice(1))+ "）":label;
    row("逻辑类型/位置",value,m.portId||"position"+m.diamond,"position",[m.axis,node.position].filter(Boolean).join(" · "));
  }
  return dl;
}
const levelNames={deck:"页间组织",page:"页内组件",paragraph:"段落论证",clause:"分句语法"};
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
  const graph=data.logic,grammar=layer==="clause",specs=graph.catalogs[layer];
  const names=grammar?Object.keys(specs):[...specs].sort((a,b)=>Number(!!graph.meetingPatterns[b])-Number(!!graph.meetingPatterns[a]));
  const header=el("div",null,"catalog-caption");header.append(el("strong",levelNames[layer]),el("small",names.length+(grammar?" 种句式":" 种范式")));body.append(header);
  const basics=el("details",null,"general-patterns");basics.append(el("summary","通用逻辑关系"));
  let first=true;
  for(const name of names){
    const entry=el("details",null,"catalog-entry"),summary=el("summary"),recipe=graph.meetingPatterns[name];
    const roles=grammar?specs[name]:(recipe?.[1]||graph.catalog[name]||[]);
    summary.append(el("i",grammar?"·":recipe?"◇":"·","pattern-symbol"),el("span",name),el("span","⌄","disclosure"));entry.append(summary);
    const parts=el("div",null,"catalog-parts");
    for(const term of roles){
      const chip=el("span",null,"role-chip");
      if(grammar){
        const terms=term.trim().split(/\s+/);
        for(const symbol of terms)chip.append(el("i",symbol==="n"?"名词":"动词",symbol==="n"?"noun":"verb"));
      }else{
        chip.append(document.createTextNode(term.replace(/[?+*]$/,"")));
        if(/[?+*]$/.test(term))chip.append(el("small",term.endsWith("?")?"可选":term.endsWith("*")?"可选·可重复":"可重复"));
      }
      parts.append(chip);
    }
    entry.append(parts);entry.open=first;first=false;(grammar||recipe?body:basics).append(entry);
  }
  if(basics.childElementCount>1)body.append(basics);
}
function relationMap(rel,level){
  const names=new Map(level.nodes.map(n=>[n.id,n]));
  const byId=new Map(rel.bindings.map(v=>[v.node,v]));
  const diagram=el("section",null,"relation-map");
  const chip=id=>{
    const n=names.get(id),r=byId.get(id),box=el("div",null,"map-node");
    if(r)box.append(el("span",r.label||r.role,"map-role"));
    box.append(el("strong",n.summaryTitle||n.screen));return box;
  };
  const edges=rel.edges||[],left=[...new Set(edges.map(e=>e.from))],right=[...new Set(edges.map(e=>e.to))];
  function stage(...columns){
    const row=el("div",null,"map-stage"), rails=[], stacks=[];
    if(columns.length>2){
      row.classList.add("multi-stage");
      row.style.gridTemplateColumns=columns.map(()=> "minmax(86px,1fr)").join(" minmax(22px,.23fr) ");
    }
    for(const ids of columns){
      if(stacks.length){
        const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
        svg.setAttribute("aria-hidden","true");svg.classList.add("map-wires");rails.push(svg);row.append(svg);
      }
      const stack=el("div",null,"map-stack");stacks.push(stack);ids.forEach(id=>stack.append(chip(id)));row.append(stack);
    }
    diagram.append(row);
    const reflow=()=>{
      if(!row.isConnected)return;
      const h=row.clientHeight, start=row.getBoundingClientRect().top;
      const ports=stack=>Array.from(stack.children,x=>{const r=x.getBoundingClientRect();return r.top+r.height/2-start;});
      rails.forEach((svg,k)=>{
        const w=svg.clientWidth;if(!w||!h)return;
        const l=ports(stacks[k]),r=ports(stacks[k+1]);svg.setAttribute("viewBox","0 0 "+w+" "+h);svg.replaceChildren();
        const count=Math.max(l.length,r.length);
        for(let i=0;i<count;i++){
          const spread=(i-(count-1)/2)*Math.min(6,30/count);
          const y=l.length===1?l[0]+spread:l[i],z=r.length===1?r[0]+spread:r[i];
          const path=document.createElementNS(svg.namespaceURI,"path");
          path.setAttribute("d",`M0 ${y} C${w*.45} ${y},${w*.55} ${z},${w-6} ${z} m-4 -3 4 3 -4 3`);svg.append(path);
        }
      });
    };
    const ro=new ResizeObserver(reflow);ro.observe(row);$("preview").addEventListener("close",()=>ro.disconnect(),{once:true});
  }
  if(["总分总","并行处理流程"].includes(rel.label)){
    const sequence=rel.label==="总分总"?["类别总起","分项","归纳结论"]:["共享环节","流程总览","处理要点","流程输出"];
    const columns=sequence.map(role=>rel.bindings.filter(b=>b.role===role).map(b=>b.node)).filter(a=>a.length);
    stage(...columns);return diagram;
  }

  if(!edges.length){
    const peers=el("div",null,"peer-nodes");rel.bindings.forEach(v=>peers.append(chip(v.node)));diagram.append(peers);
  }else if(left.length===1||right.length===1){stage(left,right);}
  else{for(const edge of edges)stage([edge.from],[edge.to]);}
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
  return LogicCanvas.create(host,{items:level.nodes,groups,flowEdges:[...(level.contextEdges||[]),...level.edges],contextQuestion:level.contextEdges?.length?level.contextQuestion:null,depth:level.level,width,card:make,modeBar:$(key==="deck"?"deckModes":"detailModes"),
    initial:views.get(key),save:state=>views.set(key,state),explain:r=>relationDialog(r,level)});
}
function clauseSyntax(s){
  const wrap=el("section",null,"clause-syntax");
  wrap.setAttribute("aria-label","分句结构");
  if(s.cell)wrap.append(el("header",s.cell.row+" · "+s.cell.column,"syntax-cell"));
  const source=s.tokens.map(t=>t.text).join("");
  if(s.constituents.length){
    const track=el("div",null,"syntax-track");let offset=0;
    for(const c of s.constituents){
      const start=Number.isInteger(c.start)?c.start:source.indexOf(c.text,offset);
      if(start<offset)continue;
      const glue=source.slice(offset,start);if(glue)track.append(el("span",glue,"syntax-glue"));
      const part=el("span",null,"syntax-unit");part.dataset.role=c.role;
      part.append(el("strong",c.text),el("small",c.role));track.append(part);offset=start+c.text.length;
    }
    if(offset<source.length)track.append(el("span",source.slice(offset),"syntax-glue"));
    wrap.append(track);
  }else{
    const line=el("p",null,"syntax-line");
    for(const t of s.tokens){
      if(!t.id){line.append(document.createTextNode(t.text));continue;}
      const word=el("span",t.text,"lex-"+t.pos);word.title=t.id+(t.class?" · "+t.class:"");line.append(word);
    }
    wrap.append(line);
  }
  const atoms=s.tokens.filter(t=>t.id);
  if(atoms.length)wrap.append(button("词元 "+new Set(atoms.map(t=>t.id)).size,()=>{
    $("previewTitle").textContent="本句词元";const body=$("modalBody");body.replaceChildren(el("p",source,"quoted-clause"));
    const grid=el("div",null,"atom-grid");
    for(const t of new Map(atoms.map(a=>[a.id,a])).values()){
      const atom=el("div",null,"atom");atom.append(el("small",t.pos==="n"?"名词":"动词 · "+t.class),el("strong",t.text),el("code",t.id));grid.append(atom);
    }
    body.append(grid);$("preview").showModal();
  },"atom-link"));
  return wrap;
}

function nodeCard(node,lead,open,sharedGoal){
  const b=el("article",null,"contentnode");
  if(open)b.addEventListener("click",e=>{if(!e.target.closest("button,a"))open();});
  if(lead && lead!==node.summaryTitle && !["屏显原文","要点名","组件","分句","正文"].includes(lead))b.append(el("small",lead,"nodekicker"));
  const title=open?button(node.summaryTitle,open,"nodetitle nodeopen"):el("strong",node.summaryTitle,"nodetitle");
  if(!node.syntax||!["要点","分句","屏显原文","解释要点","正文"].includes(node.summaryTitle))b.append(title);
  const description=node.description.filter(text=>text.trim()!==node.summaryTitle.trim());
  if(node.syntax){b.classList.add("is-clause");b.append(clauseSyntax(node.syntax));}
  else if(description.length)b.append(el("p",description.join("　"),"description"));
  b.append(fields(node,sharedGoal));
  const links=el("div",null,"nodelinks");
  if(open && !node.figure)links.append(button(node.type==="页间"?"组件图 ↗":"分句图 ↗",open));
  if(!node.syntax)for(const id of node.links.figures)if(lex.figures?.[id])links.append(button("图片素材 ↗",()=>picture(id,pageBy(selected))));
  if(node.links.source)links.append(button("出处",()=>{
    $("previewTitle").textContent=node.summaryTitle+" · 出处";$("modalBody").replaceChildren(el("p",node.links.source));$("preview").showModal();
  }));
  if(node.links.outgoing.length)links.append(button("承接 "+node.links.outgoing.length,()=>{
    const key=node.type==="页间"?"deck":node.type==="页内"?"page:"+selected:"page:"+selected+"/component:"+openComp;
    const g=data.logic.levels[key];if(!g)return;
    const names=new Map(g.nodes.map(n=>[n.id,n.summaryTitle]));$("previewTitle").textContent="承接关系";
    const body=$("modalBody");body.replaceChildren();
    for(const link of node.links.outgoing){const e=g.edges.find(e=>e.id===link.edge);
      body.append(button(names.get(link.node),()=>{$("preview").close();(key==="deck"?deckCanvas:popupCanvas).center(link.node);}),el("p",e.reason,"edgeproof"));}
    $("preview").showModal();
  }));
  b.append(links);return b;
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
    row.append(el("h4",title));
    const body=el("div",null,"point-body");
    for(const node of linked.length?linked:[item]){
      if(node.screen!==title)body.append(el("p",node.screen));
      if(node.syntax && (node.syntax.constituents.length||node.syntax.tokens.some(t=>t.id))){
        const detail=el("details",null,"point-syntax");
        detail.append(el("summary","查看句内结构"),clauseSyntax(node.syntax));body.append(detail);
      }
    }
    row.append(body);panel.append(row);
  }
}

function inside(p,cid,highlight,surface){
  popupCanvas?.dispose();
  const comp=list(p.components).find(c=>c.id===cid),key="page:"+p.id+(comp?"/component:"+comp.id:"");
  $("pageTitle").textContent=comp?nameOf(comp):p.title;
  $("pageMeta").textContent="P"+pg(p)+"　/　"+(comp?"段落与分句":"组件关系");
  $("back").hidden=!comp;
  $("back").onclick=()=>{openPage(p.id);popupCanvas?.nodes.get(cid)?.el.focus({preventScroll:true});};
  const parent=data.logic.levels[comp?"page:"+p.id:"deck"].nodes.find(n=>n.id===(comp?comp.id:p.id));
  $("parentFields").replaceChildren(fields(parent));
  const hasAssets=assetsOf(p).length>0;
  const level=data.logic.levels[key];
  const listGroup=comp && level.diamonds.length===1 && level.diamonds[0].label==="要点清单"?level.diamonds[0]:null;
  const imageMode=!comp&&hasAssets&&surface!=="graph";
  const listMode=listGroup&&!highlight&&surface!=="graph";
  const primary=$("assetMode"), secondary=$("nodeMode");
  $("surfaces").hidden=!(listGroup||!comp&&hasAssets);
  primary.textContent=listGroup?"要点清单":"图片素材";
  secondary.textContent=listGroup?"分句图":"组件图";
  primary.setAttribute("aria-pressed",String(Boolean(imageMode||listMode)));
  secondary.setAttribute("aria-pressed",String(!imageMode&&!listMode));
  primary.onclick=()=>openPage(p.id,false,cid,null,listGroup?"list":"image");
  secondary.onclick=()=>openPage(p.id,false,cid,null,"graph");
  if(listMode){
    popupCanvas=null;$("detailModes").replaceChildren();$("detailModes").hidden=true;
    pointList($("inside"),level,listGroup);return;
  }
  if(imageMode){
    popupCanvas=null;$("inside").className="asset-host";$("detailModes").replaceChildren();$("detailModes").hidden=true;
    figureGallery($("inside"),p);return;
  }
  const display=$("inside");display.className="canvashost";
  popupCanvas=graph(display,key,node=>{
    if(!comp){
      const c=list(p.components).find(c=>c.id===node.id);
      const b=nodeCard(node,c.ui?.kind||"组件",()=>{const ids=figureIDs(c);if(ids.length&&!c.clauses.length)picture(ids[0],p);else openPage(p.id,false,c.id);});
      b.dataset.comp=c.id;
      return b;
    }
    const s=list(comp.clauses).find(s=>s.id===node.id);
    const b=nodeCard(node,node.unitKind&&node.unitKind!=="分句"?node.unitKind:s?(s.role||s.grammar||"分句"):node.type,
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
  $("close").focus({preventScroll:true});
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
setCatalog(innerWidth>=1120);setLibrary(innerWidth>=900);
(async()=>{try{
  const embedded=$("embedded");if(embedded){accept(JSON.parse(embedded.textContent));return;}
  const body=await api("/api/data");accept(body);revision=body.revision;setInterval(monitor,4000);
}catch(e){$("paper").textContent="读取失败";$("scroll").replaceChildren(el("p",e.message));}})();
