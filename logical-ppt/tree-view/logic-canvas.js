"use strict";
/* Every relation is a vertex. Directed stars are exact: splitting a chain
   prevents a shared diamond from inventing paths between unrelated members. */
const LogicCanvas = (() => {
  const svgNS="http://www.w3.org/2000/svg";
  function sv(tag,attrs){
    const el=document.createElementNS(svgNS,tag);for(const [k,v] of Object.entries(attrs||{}))el.setAttribute(k,v);return el;
  }
  // Each rank can start only after all of its declared predecessors.
  function stages(ids,edges){
    const rank=new Map(), waiting=new Set(ids), parents=new Map(ids.map(id=>[id,[]]));
    for(const e of edges)if(parents.has(e.from)&&parents.has(e.to))parents.get(e.to).push(e.from);
    while(waiting.size){
      const ready=[...waiting].filter(id=>parents.get(id).every(x=>rank.has(x)));
      if(!ready.length)return null;
      for(const id of ready){rank.set(id,Math.max(-1,...parents.get(id).map(x=>rank.get(x)))+1);waiting.delete(id);}
    }
    const cols=[];for(const id of ids)(cols[rank.get(id)]??=[]).push(id);
    return cols;
  }
  let serial=0;
  function create(host,{items,groups,flowEdges,contextQuestion,card,width=198,depth,explain,initial,save,modeBar}) {
    host.replaceChildren();
    const area=document.createElement("div");area.className="canvasarea";area.tabIndex=0;
    area.setAttribute("aria-label",depth+"逻辑画布，可拖动和缩放");
    const world=document.createElement("div");world.className="canvasworld";area.append(world);host.append(area);
    const serialId=++serial, arrow="arrow"+serialId;
    const wires=sv("svg",{class:"canvaswires",role:"group","aria-label":"逻辑连接"});
    const defs=sv("defs");const marker=sv("marker",{id:arrow,viewBox:"0 0 10 10",markerWidth:"7",markerHeight:"7",refX:"9",refY:"5",orient:"auto-start-reverse"});
    marker.append(sv("path",{d:"M1 1 L9 5 L1 9",fill:"none",stroke:"#45666d","stroke-width":"1.5"}));defs.append(marker);wires.append(defs);world.append(wires);
    const single=groups.length===1?groups[0]:null;
    const processKinds=["并行处理流程","流程","推进","方法与结论","实验设置","实验解释","贡献与边界","观察与判断"];
    const primary=(depth==="页间"&&!single)?null:groups.find(r=>processKinds.includes(r.label)&&r.edges.length);
    const process=Boolean(primary);

    const available={member:groups.length>0,flow:flowEdges.length>0};
    let mode=available[initial?.mode]?initial.mode:(process||!available.member?"flow":"member"), pinned=null;
    const g=new dagre.graphlib.Graph({multigraph:true}).setGraph({rankdir:"LR",ranksep:100,nodesep:56,edgesep:18,marginx:32,marginy:32}).setDefaultEdgeLabel(()=>({}));
    const nodes=new Map(),links=[];
    function append(key,element,w,rel){
      element.classList.add("graphnode");element.style.width=w+"px";world.append(element);
      const n={key,el:element,w,h:element.offsetHeight,rel};nodes.set(key,n);
      g.setNode(key,{width:w,height:n.h});
    }
    items.forEach(item=>append(item.id,card(item),width,null));
    if(contextQuestion){
      const source=document.createElement("article");source.className="scope-source";
      const title=document.createElement("strong");title.textContent="上位问题";
      const question=document.createElement("p");question.dataset.port="hook";question.textContent=contextQuestion;
      source.append(title,question);append("@scope",source,182,null);nodes.get("@scope").context=true;
    }
    function link(a,b,kind,reason,sourcePort,targetPort,caption=reason){
      const label=document.createElement("span");label.className="wire-note "+kind;label.textContent=caption;world.append(label);
      const id="wire"+links.length;
      g.setEdge(a,b,{weight:kind==="flow"?1:3},id);
      links.push({a,b,kind,id,label,reason,sourcePort,targetPort});
    }
    groups.forEach((r,i)=>{
      const id=":relation:"+i, b=document.createElement("button");b.type="button";b.className="relation";
      b.dataset.relation=r.label;b.setAttribute("aria-label","逻辑关系："+r.label+(r.axis?"，"+r.axis:""));
      b.title=[r.label,r.axis].filter(Boolean).join(" · ");
      const shape=sv("svg",{viewBox:"0 0 100 100",preserveAspectRatio:"none","aria-hidden":true});
      shape.append(sv("polygon",{points:"50,1 99.3,50 50,99 .7,50","vector-effect":"non-scaling-stroke"}));
      const t=document.createElement("span");t.textContent=r.label;b.append(shape,t);
      b.addEventListener("click",()=>explain(r,b));append(id,b,90,r);
      for(const binding of r.bindings){
        const port=binding.portId||"position"+r.id, label=binding.label||binding.role;
        if(binding.side==="from")link(binding.node,id,"member",label,port,"in");
        else link(id,binding.node,"member",label,"out",port);
      }
    });
    for(const e of flowEdges)link(e.from,e.to,"flow",e.from==="@scope"&&e.answerQuote?e.hook+" "+e.answerQuote:e.reason,e.fromPort,e.toPort,e.label||e.type);
    // Size high-degree fields before layout so each line gets a separate socket.
    const degree=new Map();
    for(const e of links)for(const [key,port] of [[e.a,e.sourcePort],[e.b,e.targetPort]]){
      const n=nodes.get(key),field=n.rel?n.el:n.el.querySelector('[data-port="'+CSS.escape(port)+'"]');
      if(!field)continue;
      const counts=degree.get(field)||{member:0,flow:0};counts[e.kind]++;degree.set(field,counts);
      const num=Math.max(counts.member,counts.flow);
      if(num>2)field.style.minHeight=Math.max(n.rel?48:20,(num-1)*8*(n.rel?1.5:1)+14)+"px";
    }
    for(const n of nodes.values()){n.h=n.el.offsetHeight;g.node(n.key).height=n.h;}
    if(items.length)dagre.layout(g);
    const compass=single?.layout==="compass" && single.bindings.every(b=>["top","left","right","bottom"].includes(b.slot));
    const sequence=single?.label==="推进"&&single.bindings.length<=6;
    function place(n,x,y){Object.assign(g.node(n.key),{x,y});}
    if(process){
      const cols=stages(items.map(n=>n.id),flowEdges);
      if(cols){
        const gap=120,rowGap=36;
        for(const [index,ids] of cols.entries()){
          const height=ids.reduce((sum,id)=>sum+nodes.get(id).h,0)+(ids.length-1)*rowGap;
          let top=-height/2;
          for(const id of ids){
            const node=nodes.get(id);place(node,index*(width+gap),top+node.h/2);top+=node.h+rowGap;
          }
        }
        const top=Math.min(...items.map(item=>g.node(item.id).y-nodes.get(item.id).h/2));
        groups.forEach((r,i)=>place(nodes.get(":relation:"+i),i*(width+gap),top-62));
      }
    }else if(compass){
      const slots=Object.fromEntries(single.bindings.map(b=>[b.slot,nodes.get(b.node)]));
      const diamond=nodes.get(":relation:0"), gap=56;
      const middleX=slots.top?width+gap+diamond.w/2:diamond.w/2;
      place(diamond,middleX,0);
      if(slots.top)place(slots.top,width/2,0);
      const branchX=middleX+diamond.w/2+gap+width/2;
      const branches=[slots.left,slots.right].filter(Boolean);
      const split=branches.length===2;
      branches.forEach((n,i)=>place(n,branchX,split?(i===0?-1:1)*(n.h/2+34):0));
      if(slots.bottom)place(slots.bottom,branchX+width+gap+22,0);
    }else if(sequence){
      const [intro,...steps]=single.bindings.map(b=>nodes.get(b.node));
      const diamond=nodes.get(":relation:0"),gap=64;
      place(intro,intro.w/2,0);place(diamond,intro.w+gap+diamond.w/2,0);
      steps.forEach((n,i)=>place(n,intro.w+gap*2+diamond.w+n.w/2+i*(n.w+gap),0));
    }
    if(contextQuestion&&(process||compass||sequence)){
      const others=[...nodes.values()].filter(n=>!n.context);
      const left=Math.min(...others.map(n=>g.node(n.key).x-n.w/2));
      const ctx=nodes.get("@scope");place(ctx,left-72-ctx.w/2,0);
    }
    for(const [key,n] of nodes){
      const layout=g.node(key);n.home={x:layout.x,y:layout.y};
      Object.assign(n,initial?.moved?.[key]||n.home);
      n.el.style.left=n.x-n.w/2+"px";n.el.style.top=n.y-n.h/2+"px";n.el.dataset.graphKey=key;
    }
    const titles=new Map(items.map(item=>[item.id,item.summaryTitle||item.screen]));
    titles.set("@scope","上位问题");
    groups.forEach((r,i)=>titles.set(":relation:"+i,r.label));
    const inspector=document.createElement("aside");
    inspector.className="edge-inspector";inspector.hidden=true;host.append(inspector);
    const endpointsLabel=document.createElement("strong"),why=document.createElement("p");
    const dismiss=document.createElement("button");dismiss.type="button";dismiss.textContent="×";dismiss.title="取消选中连线";dismiss.setAttribute("aria-label",dismiss.title);
    dismiss.onclick=()=>{const hit=pinned?.hit;clearFocus();area.focus({preventScroll:true});hit?.setAttribute("aria-pressed","false");};
    inspector.append(endpointsLabel,why,dismiss);
    const modeButtons=new Map();
    function visible(kind){return kind===mode;}
    function highlight(key,selected){
      for(const e of links){
        const hot=selected?selected===e:key!=null&&(e.a===key||e.b===key);
        e.path.classList.toggle("hot",hot);
        e.label.classList.toggle("reveal",e===selected);
        e.hit.setAttribute("aria-pressed",String(pinned===e));
      }
      inspector.hidden=!selected;
      if(selected){
        endpointsLabel.textContent=titles.get(selected.a)+" → "+titles.get(selected.b);
        why.textContent=selected.reason||selected.label.textContent;
        dismiss.hidden=pinned!==selected;
      }
    }
    function clearFocus(){pinned=null;highlight(null,null);}
    for(const e of links){
      const attrs={"data-from":e.a,"data-to":e.b,"data-from-port":e.sourcePort,"data-to-port":e.targetPort};
      e.path=sv("path",{...attrs,class:"canvaslink "+e.kind});
      if(e.kind==="flow")e.path.setAttribute("marker-end","url(#"+arrow+")");
      const title=sv("title");title.textContent=e.reason;e.path.append(title);
      const hit=sv("path",{...attrs,class:"wire-hit "+e.kind,tabindex:"0",role:"button","aria-pressed":"false","aria-label":titles.get(e.a)+" → "+titles.get(e.b)+"，"+e.reason});
      e.halo=sv("path",{class:"wire-halo","aria-hidden":"true"});
      wires.append(e.halo,e.path,hit);e.hit=hit;
      const show=()=>highlight(null,pinned||e);
      hit.addEventListener("pointerenter",show);hit.addEventListener("focus",show);
      hit.addEventListener("pointerleave",()=>highlight(null,pinned));hit.addEventListener("blur",()=>highlight(null,pinned));
      function pin(){pinned=pinned===e?null:e;highlight(null,pinned);}
      hit.addEventListener("click",pin);
      hit.addEventListener("keydown",ev=>{if(ev.key==="Enter"||ev.key===" "){ev.preventDefault();pin();}});
      e.label.classList.toggle("quiet",e.kind==="member"?groups.length>4:flowEdges.length>4);
    }
    for(const [key,n] of nodes){
      n.el.addEventListener("pointerenter",()=>{if(!pinned)highlight(key);});
      n.el.addEventListener("pointerleave",()=>highlight(null,pinned));
      n.el.addEventListener("focusin",()=>{if(!pinned)highlight(key);});
      n.el.addEventListener("focusout",()=>highlight(null,pinned));
    }
    area.addEventListener("keydown",ev=>{if(ev.key==="Escape"&&pinned){ev.stopPropagation();clearFocus();}});
    function socket(n,port,side,kind){
      const edgeX=n.x+side*n.w/2;
      if(n.rel)return {x:edgeX,y:n.y};
      const row=n.el.querySelector('[data-port="'+CSS.escape(port)+'"]');
      if(!row)throw new Error("画布端口缺失："+n.key+" / "+port);
      row.classList.add("dock-"+kind+"-"+(side>0?"right":"left"));
      const box=row.getBoundingClientRect(),card=n.el.getBoundingClientRect(),scale=card.width/n.w;
      return {x:edgeX,y:n.y-n.h/2+(box.top-card.top+box.height/2)/scale};
    }
    const layersBar=document.createElement("div");layersBar.className="route-pages";host.append(layersBar);
    const bridges=sv("g",{class:"wire-bridges","aria-hidden":"true","pointer-events":"none"});wires.append(bridges);
    let layerNo=-1, layers=[], unrouted=[];

    function drawLayer(){
      const rows=layerNo<0?layers.flat():layers[layerNo]||[];
      const visibleEdges=new Set(rows.map(row=>row.e));
      for(const e of links){
        const on=visibleEdges.has(e);
        e.halo.style.display=e.path.style.display=e.hit.style.display=on?"":"none";e.label.hidden=!on;
      }
      // One small line jump marks a true crossing, with no ink shared by the two wires.
      bridges.replaceChildren();
      const crossings=WireRouter.crossingsFor(rows);
      for(const row of rows){
        const e=row.e,marks=crossings.get(e),d=WireRouter.path(row.points,marks);
        for(const element of [e.path,e.hit,e.halo])element.setAttribute("d",d);
        if(!marks)continue;
        for(const spans of marks.values())for(const m of spans){
          const hop=WireRouter.bridgePath(m.x,m.y,m.r);
          bridges.append(sv("path",{class:"wire-jump-halo",d:hop}),sv("path",{class:"wire-jump "+e.kind,d:hop}));
        }
      }
      const placed=[];
      const lanes=rows.flatMap(row=>row.segments);
      for(const row of rows)positionLabel(row,lanes,placed);
      layersBar.replaceChildren();layersBar.hidden=layers.length<=1&&!unrouted.length;
      if(layers.length>1){
        const select=document.createElement("select");select.setAttribute("aria-label","选择显示的线路");
        select.append(new Option("全部连线 · "+layers.flat().length,"-1"));
        layers.forEach((set,i)=>select.append(new Option("单看线路组 "+(i+1)+" / "+layers.length,String(i))));
        select.value=String(layerNo);
        select.onchange=()=>{layerNo=Number(select.value);clearFocus();drawLayer();};
        layersBar.append(select);
      }
      if(unrouted.length){
        const sel=document.createElement("select");sel.setAttribute("aria-label","查看受遮挡的连接");
        sel.append(new Option("端点索引 · "+unrouted.length,""));
        unrouted.forEach((e,i)=>sel.append(new Option(e.reason,String(i))));
        sel.onchange=()=>{if(sel.value!==""){const e=unrouted[Number(sel.value)];center(e.b);sel.value="";}};
        layersBar.append(sel);
      }
      host.dataset.routeSets=String(layers.length);host.dataset.routeSet=layerNo<0?"all":String(layerNo+1);
    }
    function redraw(){
      for(const row of world.querySelectorAll("[data-port]"))row.classList.remove("dock-flow-right","dock-flow-left","dock-member-left","dock-member-right");
      const active=links.filter(e=>visible(e.kind)),boxes=[...nodes.values()].filter(n=>!n.el.hidden)
        .map(n=>({l:n.x-n.w/2,t:n.y-n.h/2,r:n.x+n.w/2,b:n.y+n.h/2,node:n}));
      const ports=new Map();
      function portId(n,port,side){return JSON.stringify([n.key,n.rel?"outline":port,side]);}
      for(const e of active){
        const a=nodes.get(e.a),b=nodes.get(e.b),sgn=b.x>=a.x?1:-1;
        for(const [node,port,side,peer] of [[a,e.sourcePort,sgn,b],[b,e.targetPort,-sgn,a]]){
          const id=portId(node,port,side);if(!ports.has(id))ports.set(id,[]);
          ports.get(id).push({e,y:peer.y});
        }
      }
      for(const pool of ports.values())pool.sort((a,b)=>a.y-b.y);
      function anchor(e,n,port,side){
        const pool=ports.get(portId(n,port,side)),i=pool.findIndex(v=>v.e===e);
        const room=n.rel?n.h*.66:n.el.querySelector('[data-port="'+CSS.escape(port)+'"]').offsetHeight-6;
        const offset=(i-(pool.length-1)/2)*Math.min(8,room/Math.max(1,pool.length-1));
        const pt=socket(n,port,side,e.kind);return {x:pt.x,y:pt.y+offset};
      }
      layers=[];unrouted=[];const occupied=[];
      const sorted=active.slice().sort((a,b)=>Math.abs(nodes.get(a.a).x-nodes.get(a.b).x)-Math.abs(nodes.get(b.a).x-nodes.get(b.b).x));
      const endpoints=new Map(),leads=[];
      for(const e of active){
        const a=nodes.get(e.a),b=nodes.get(e.b),side=b.x>=a.x?1:-1;
        const u=anchor(e,a,e.sourcePort,side),v=anchor(e,b,e.targetPort,-side);
        endpoints.set(e,{a,b,side,u,v});
        for(const [pt,sgn] of [[u,side],[v,-side]]){
          const far=pt.x+sgn*24;
          leads.push({e,h:true,pos:pt.y,lo:Math.min(far,pt.x),hi:Math.max(far,pt.x)});
        }
      }
      for(const e of sorted){
        const {a,b,side,u,v}=endpoints.get(e);
        const reserved=occupied.concat(leads.filter(l=>l.e!==e));
        const obstacles=boxes.map(box=>{
          const pad=box.node===a||box.node===b?0:8;
          return {l:box.l-pad,t:box.t-pad,r:box.r+pad,b:box.b+pad};
        });
        const guides=(process||compass||sequence)?[]:g.edge(e.a,e.b,e.id).points.slice(1,-1);
        let points=WireRouter.route(u,v,side,-side,obstacles,[],guides);
        const first=WireRouter.segments(points);
        if(WireRouter.blocked(first,obstacles)||WireRouter.conflicts(first,reserved)){
          points=WireRouter.corridor(u,v,side,obstacles,reserved) ||
            WireRouter.corridor(u,v,side,obstacles,reserved,340) ||
            WireRouter.route(u,v,side,-side,obstacles,reserved,guides);
        }
        const crosses=WireRouter.crossingCount(points,occupied);
        if(crosses){
          const outer=WireRouter.corridor(u,v,side,obstacles,reserved,420);
          if(outer&&WireRouter.crossingCount(outer,occupied)<crosses)points=outer;
        }
        if(WireRouter.blocked(WireRouter.segments(points),obstacles))points=WireRouter.detour(u,v,side,obstacles);
        if(!points){unrouted.push(e);e.path.removeAttribute("d");continue;}
        // The router clears the diamond's bounds; extend the lead to its sloped, painted edge.
        const rim=(n,pt,s)=>{
          const yScale=Math.min(1,Math.abs(pt.y-n.y)/(n.h*.49));
          return {x:n.x+s*n.w*.493*(1-yScale),y:pt.y};
        };
        if(a.rel)points.unshift(rim(a,u,side));
        if(b.rel)points.push(rim(b,v,-side));
        points=WireRouter.simplify(points);
        const segments=WireRouter.segments(points);
        occupied.push(...segments);
        let layer=layers.find(current=>current.every(row=>!WireRouter.conflicts(segments,row.segments)));
        if(!layer){layer=[];layers.push(layer);}
        layer.push({e,points,segments,boxes});
        e.path.dataset.channel=String(layers.indexOf(layer)+1);
        e.path.dataset.points=JSON.stringify(points);
      }
      // Give the actual drawing an SVG viewport even when it lies far from the origin.
      const bounds=layers.flat().flatMap(row=>row.points);
      if(bounds.length){
        let l=Infinity,t=Infinity,r=-Infinity,b=-Infinity;
        for(const pt of bounds){l=Math.min(l,pt.x);t=Math.min(t,pt.y);r=Math.max(r,pt.x);b=Math.max(b,pt.y);}
        l=Math.floor(l)-10;t=Math.floor(t)-10;
        const width=Math.ceil(r)-l+10,height=Math.ceil(b)-t+10;
        Object.assign(wires.style,{left:l+"px",top:t+"px",width:width+"px",height:height+"px"});
        wires.setAttribute("viewBox",[l,t,width,height].join(" "));
      }
      layerNo=Math.max(-1,Math.min(layerNo,layers.length-1));drawLayer();
    }

    function positionLabel(row,lanes,placed){
      const {e,boxes,segments}=row,note=e.label;
      note.dataset.placed="false";
      // The inbound arrow already identifies a paragraph's parent. Its generic label adds no information.
      if(!note.textContent||(e.a==="@scope"&&["正文","上位问题展开","段落主题"].includes(note.textContent)))return;
      const w=note.offsetWidth,h=note.offsetHeight;
      if(!w||w>172)return;
      const overlaps=(a,b,pad)=>a.l<b.r+pad&&a.r>b.l-pad&&a.t<b.b+pad&&a.b>b.t-pad;
      function hitsLane(box,s){
        const rect=s.h?{l:s.lo,r:s.hi,t:s.pos,b:s.pos}:{l:s.pos,r:s.pos,t:s.lo,b:s.hi};
        return overlaps(box,rect,3);
      }
      const ordered=segments.slice().sort((a,b)=>Number(b.h)-Number(a.h)||(b.hi-b.lo)-(a.hi-a.lo));
      for(const s of ordered){
        const size=s.h?w:h;
        if(s.hi-s.lo<size+12)continue;
        for(const fraction of [.5,.32,.68]){
          const along=Math.min(s.hi-size/2-6,Math.max(s.lo+size/2+6,s.lo+(s.hi-s.lo)*fraction));
          for(const side of (s.h?[-1,1]:[1,-1])){
            const x=s.h?along:s.pos+side*(w/2+7),y=s.h?s.pos+side*(h/2+6):along;
            const box={l:x-w/2,r:x+w/2,t:y-h/2,b:y+h/2};
            if(boxes.some(b=>overlaps(box,b,6))||placed.some(b=>overlaps(box,b,6))||lanes.some(lane=>hitsLane(box,lane)))continue;
            note.style.left=x+"px";note.style.top=y+"px";note.dataset.placed="true";placed.push(box);return;
          }
        }
      }
    }
    function setMode(next){
      mode=next;layerNo=-1;clearFocus();host.dataset.wires=mode;
      for(const [value,b] of modeButtons)b.setAttribute("aria-pressed",String(value===mode));
      for(const e of links){
        const on=visible(e.kind);
        e.halo.style.display=e.path.style.display=e.hit.style.display=on?"":"none";e.label.hidden=!on;
      }
      for(const n of nodes.values())if(n.rel)n.el.hidden=!visible("member");else if(n.context)n.el.hidden=!visible("flow");
      redraw();
    }
    modeBar.replaceChildren();modeBar.hidden=Object.values(available).filter(Boolean).length<2;
    for(const [value,name] of [["member",depth==="分句"?"段落结构":"结构"],["flow",process?"流程":depth==="分句"?"段落承接":"承接"]]){
      if(!available[value])continue;
      const b=document.createElement("button");b.type="button";b.textContent=name;b.dataset.mode=value;
      b.title={member:"看各成员在菱形中承担的角色",flow:"看前后内容怎样衔接，选择连线可查看理由"}[value];
      b.onclick=()=>{setMode(value);save(state());};modeButtons.set(value,b);modeBar.append(b);
    }
    if(process){
      const detail=document.createElement("button");detail.type="button";detail.className="process-detail";detail.textContent="◇ "+primary.label;
      detail.title="展开流程图";detail.onclick=()=>explain(primary,detail);modeBar.append(detail);modeBar.hidden=false;
    }
    setMode(mode);
    let x=0,y=0,k=1;
    function apply(){
      world.style.transform="translate("+x+"px,"+y+"px) scale("+k+")";
      world.style.setProperty("--wire-width",Math.max(1.1,1.8*k)+"px");
      world.style.setProperty("--wire-halo",Math.max(2.5,4*k)+"px");
      percent.textContent=Math.round(k*100)+"%";
    }
    function state(){
      const moved={};for(const [key,n] of nodes)if(n.home.x!==n.x||n.home.y!==n.y)moved[key]={x:n.x,y:n.y};
      return {x,y,k,moved,mode};
    }
    function bounds() {
      if(!nodes.size)return {l:0,t:0,w:1,h:1};
      let l=Infinity,t=Infinity,r=-Infinity,b=-Infinity;
      for(const n of nodes.values()){if(n.el.hidden)continue;l=Math.min(l,n.x-n.w/2);t=Math.min(t,n.y-n.h/2);r=Math.max(r,n.x+n.w/2);b=Math.max(b,n.y+n.h/2);}
      return {l,t,w:r-l,h:b-t};
    }
    function fit(full=false){
      const r=bounds(),w=area.clientWidth,h=area.clientHeight;
      const byWidth=(w-36)/Math.max(1,r.w),byHeight=(h-58)/Math.max(1,r.h);
      const small=(depth!=="页间"||compass||sequence||nodes.size<=6);
      k=full?Math.max(.035,Math.min(1.04,byWidth,byHeight)):small?Math.max(w<600?.7:.52,Math.min(1,byWidth,byHeight)):1;
      const first=items.length?nodes.get(items[0].id):null;
      x=full||r.w*k+36<=w?(w-r.w*k)/2-r.l*k:24-(first?first.x-first.w/2:r.l)*k;
      y=full||r.h*k+52<=h?(h-r.h*k)/2-r.t*k:(depth==="页间"&&first?h/2-first.y*k:24-r.t*k);
      apply();save(state());
    }
    function zoom(factor,px=area.clientWidth/2,py=area.clientHeight/2){
      const next=Math.max(.05,Math.min(2.5,k*factor));x=px-(px-x)*next/k;y=py-(py-y)*next/k;k=next;apply();save(state());
    }
    function center(key){
      const n=nodes.get(key);if(!n)return;
      x=area.clientWidth/2-n.x*k;y=area.clientHeight/2-n.y*k;apply();
    }
    const toolbar=document.createElement("div");toolbar.className="canvascontrols";
    function tool(v,label,fn){const b=document.createElement("button");b.textContent=v;b.type="button";b.title=label;b.setAttribute("aria-label",label);b.onclick=fn;toolbar.append(b);return b;}
    tool("−","缩小画布",()=>zoom(1/1.2));const percent=tool("100%","恢复阅读比例",()=>fit(false));
    tool("+","放大画布",()=>zoom(1.2));tool("⛶","查看全图",()=>fit(true));host.append(toolbar);
    if(initial){({x,y,k}=initial);apply();}else fit(false);
    if(!nodes.size){const empty=document.createElement("p");empty.className="canvasempty";empty.textContent="此层尚无逻辑成员。";host.append(empty);}
    let frame=0;
    function scheduleDraw(){if(!frame)frame=requestAnimationFrame(()=>{frame=0;if(area.isConnected)redraw();});}
    let gesture=null,ignoreClick=false;const fingers=new Map();
    area.addEventListener("pointerdown",ev=>{
      if(ev.button!==0 || ev.target.closest(".wire-hit"))return;
      fingers.set(ev.pointerId,{x:ev.clientX,y:ev.clientY});
      if(fingers.size===2){
        const [a,b]=[...fingers.values()];const rect=area.getBoundingClientRect();
        gesture={pinch:true,start:Math.max(1,Math.hypot(a.x-b.x,a.y-b.y)),k,x:((a.x+b.x)/2-rect.left-x)/k,y:((a.y+b.y)/2-rect.top-y)/k};
        area.setPointerCapture(ev.pointerId);ignoreClick=true;return;
      }
      const n=nodes.get(ev.target.closest(".graphnode")?.dataset.graphKey);
      gesture={id:ev.pointerId,sx:ev.clientX,sy:ev.clientY,n,ox:n?n.x:x,oy:n?n.y:y,drag:false};
    });
    area.addEventListener("pointermove",ev=>{
      if(!fingers.has(ev.pointerId)||!gesture)return;
      fingers.set(ev.pointerId,{x:ev.clientX,y:ev.clientY});
      if(gesture.pinch){
        if(fingers.size!==2)return;const [a,b]=[...fingers.values()],rect=area.getBoundingClientRect();
        k=Math.max(.05,Math.min(2.5,gesture.k*Math.hypot(a.x-b.x,a.y-b.y)/gesture.start));
        x=(a.x+b.x)/2-rect.left-gesture.x*k;y=(a.y+b.y)/2-rect.top-gesture.y*k;apply();return;
      }
      if(gesture.id!==ev.pointerId)return;
      const dx=ev.clientX-gesture.sx,dy=ev.clientY-gesture.sy;
      if(!gesture.drag && Math.hypot(dx,dy)<4)return;
      if(!gesture.drag){area.setPointerCapture(ev.pointerId);gesture.drag=true;area.classList.add("dragging");}
      if(gesture.n){
        const n=gesture.n;n.x=gesture.ox+dx/k;n.y=gesture.oy+dy/k;
        n.el.style.left=n.x-n.w/2+"px";n.el.style.top=n.y-n.h/2+"px";
        scheduleDraw();
      }else{x=gesture.ox+dx;y=gesture.oy+dy;apply();}
    });
    function up(ev){
      fingers.delete(ev.pointerId);
      if(!gesture)return;ignoreClick=!!(gesture.drag||gesture.pinch);gesture=null;
      area.classList.remove("dragging");save(state());setTimeout(()=>{ignoreClick=false;},0);
    }
    area.addEventListener("pointerup",up);area.addEventListener("pointercancel",up);
    area.addEventListener("click",e=>{if(ignoreClick){e.stopImmediatePropagation();e.preventDefault();}},true);
    area.addEventListener("wheel",e=>{
      e.preventDefault();const rect=area.getBoundingClientRect();
      if(e.ctrlKey||e.metaKey)zoom(Math.exp(-e.deltaY*.004),e.clientX-rect.left,e.clientY-rect.top);
      else{x-=e.shiftKey?e.deltaY:e.deltaX;y-=e.shiftKey?0:e.deltaY;apply();save(state());}
    },{passive:false});
    area.addEventListener("keydown",e=>{
      const offsets={ArrowLeft:[65,0],ArrowRight:[-65,0],ArrowUp:[0,65],ArrowDown:[0,-65]};
      if(offsets[e.key]){e.preventDefault();x+=offsets[e.key][0];y+=offsets[e.key][1];apply();save(state());}
      else if(e.key==="+"||e.key==="=")zoom(1.2);else if(e.key==="-")zoom(1/1.2);else if(e.key==="Home"){e.preventDefault();fit(false);}
    });
    area.addEventListener("focusin",e=>{
      if(!e.target.matches(":focus-visible"))return;
      const key=e.target.closest(".graphnode")?.dataset.graphKey,box=e.target.getBoundingClientRect(),r=area.getBoundingClientRect();
      if(key && (box.top<r.top||box.bottom>r.bottom||box.left<r.left||box.right>r.right))center(key);
    });
    let last=area.clientWidth;
    const observer=new ResizeObserver(()=>{if(!area.isConnected){observer.disconnect();return;}
      const w=area.clientWidth;if(last>0 && w>0 && last!==w){x+=(w-last)/2;apply();}last=w;});
    const cardObserver=new ResizeObserver(entries=>{
      let changed=false;
      for(const {target} of entries){
        const n=nodes.get(target.dataset.graphKey),height=target.offsetHeight;
        if(!n||!height||height===n.h)continue;
        n.h=height;target.style.top=n.y-n.h/2+"px";changed=true;
      }
      if(changed)scheduleDraw();
    });
    for(const n of nodes.values())cardObserver.observe(n.el);
    observer.observe(area);
    return {center,state,fit,nodes,dispose(){observer.disconnect();cardObserver.disconnect();if(frame)cancelAnimationFrame(frame);}};
  }
  return {create,stages};
})();
