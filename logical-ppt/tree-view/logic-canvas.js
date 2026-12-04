"use strict";
/* Every relation is a vertex. Directed stars are exact: splitting a chain
   prevents a shared diamond from inventing paths between unrelated members. */
const LogicCanvas = (() => {
  const svgNS="http://www.w3.org/2000/svg";
  function sv(tag,attrs){
    const el=document.createElementNS(svgNS,tag);for(const [k,v] of Object.entries(attrs||{}))el.setAttribute(k,v);return el;
  }
  let serial=0;
  function create(host,{items,groups,flowEdges,contextQuestion,card,width=198,depth,explain,initial,save,modeBar}) {
    host.replaceChildren();
    const area=document.createElement("div");area.className="canvasarea";area.tabIndex=0;
    area.setAttribute("aria-label",depth+"逻辑画布，可拖动和缩放");
    const world=document.createElement("div");world.className="canvasworld";area.append(world);host.append(area);
    const serialId=++serial, arrow="arrow"+serialId;
    const wires=sv("svg",{class:"canvaswires","aria-hidden":true});
    const defs=sv("defs");const marker=sv("marker",{id:arrow,viewBox:"0 0 10 10",markerWidth:"7",markerHeight:"7",refX:"9",refY:"5",orient:"auto-start-reverse"});
    marker.append(sv("path",{d:"M1 1 L9 5 L1 9",fill:"none",stroke:"#45666d","stroke-width":"1.5"}));defs.append(marker);wires.append(defs);world.append(wires);
    const available={read:depth==="分句",member:groups.length>0,flow:flowEdges.length>0};
    let mode=available[initial?.mode]?initial.mode:(available.read&&!available.member?"read":available.member?"member":"flow"), pinned=null;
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
    function link(a,b,kind,reason,sourcePort,targetPort){
      const label=document.createElement("span");label.className="wire-note "+kind;label.textContent=reason;world.append(label);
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
    for(const e of flowEdges)link(e.from,e.to,"flow",e.reason,e.fromPort,e.toPort);
    if(items.length)dagre.layout(g);
    const single=groups.length===1?groups[0]:null;
    const compass=single?.layout==="compass" && single.bindings.every(b=>["top","left","right","bottom"].includes(b.slot));
    const sequence=single?.label==="推进"&&single.bindings.length<=6;
    function place(n,x,y){Object.assign(g.node(n.key),{x,y});}
    if(compass){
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
    if(contextQuestion&&(compass||sequence)){
      const others=[...nodes.values()].filter(n=>!n.context);
      const left=Math.min(...others.map(n=>g.node(n.key).x-n.w/2));
      const ctx=nodes.get("@scope");place(ctx,left-72-ctx.w/2,0);
    }
    for(const [key,n] of nodes){
      const layout=g.node(key);n.home={x:layout.x,y:layout.y};
      Object.assign(n,initial?.moved?.[key]||n.home);
      n.el.style.left=n.x-n.w/2+"px";n.el.style.top=n.y-n.h/2+"px";n.el.dataset.graphKey=key;
    }
    const modeButtons=new Map();
    function visible(kind){return kind===mode;}
    function highlight(key,selected){
      for(const e of links){
        const hot=selected?selected===e:key!=null&&(e.a===key||e.b===key);
        e.path.classList.toggle("hot",hot);
        e.label.classList.toggle("reveal",hot);
      }
    }
    function clearFocus(){pinned=null;highlight(null,null);}
    for(const e of links){
      const attrs={"data-from":e.a,"data-to":e.b,"data-from-port":e.sourcePort,"data-to-port":e.targetPort};
      e.path=sv("path",{...attrs,class:"canvaslink "+e.kind});
      if(e.kind==="flow")e.path.setAttribute("marker-end","url(#"+arrow+")");
      const title=sv("title");title.textContent=e.reason;e.path.append(title);
      const hit=sv("path",{...attrs,class:"wire-hit "+e.kind,tabindex:"0",role:"button","aria-label":e.reason});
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
    let layerNo=0, layers=[], unrouted=[];
    function drawLayer(){
      const visibleEdges=new Set(layers[layerNo]?.map(row=>row.e)||[]);
      for(const e of links){
        const on=visibleEdges.has(e);
        e.halo.style.display=e.path.style.display=e.hit.style.display=on?"":"none";e.label.hidden=!on;
      }
      const placed=[];
      for(const row of layers[layerNo]||[])positionLabel(row.e,row.points,row.boxes,placed);
      layersBar.replaceChildren();layersBar.hidden=layers.length<=1&&!unrouted.length;
      if(layers.length>1){
        const control=(label,delta)=>{
          const b=document.createElement("button");b.type="button";b.textContent=delta<0?"‹":"›";b.setAttribute("aria-label",label);
          b.onclick=()=>{layerNo=(layerNo+delta+layers.length)%layers.length;clearFocus();drawLayer();};return b;
        };
        const count=document.createElement("span");count.textContent="线路组 "+(layerNo+1)+" / "+layers.length;
        layersBar.append(control("上一组线路",-1),count,control("下一组线路",1));
      }
      if(unrouted.length){
        const sel=document.createElement("select");sel.setAttribute("aria-label","查看受遮挡的连接");
        sel.append(new Option("端点索引 · "+unrouted.length,""));
        unrouted.forEach((e,i)=>sel.append(new Option(e.reason,String(i))));
        sel.onchange=()=>{if(sel.value!==""){const e=unrouted[Number(sel.value)];center(e.b);sel.value="";}};
        layersBar.append(sel);
      }
      host.dataset.routeSets=String(layers.length);host.dataset.routeSet=String(layerNo+1);
    }
    function redraw(){
      for(const row of world.querySelectorAll("[data-port]"))row.classList.remove("dock-flow-right","dock-flow-left","dock-member-left","dock-member-right");
      const active=links.filter(e=>visible(e.kind)),boxes=[...nodes.values()].filter(n=>!n.el.hidden)
        .map(n=>({l:n.x-n.w/2,t:n.y-n.h/2,r:n.x+n.w/2,b:n.y+n.h/2,node:n}));
      const ports=new Map();
      function portId(n,port,side){return JSON.stringify([n.key,port,side]);}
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
        const offset=(i-(pool.length-1)/2)*Math.min(8,(n.rel?26:17)/Math.max(1,pool.length-1));
        const pt=socket(n,port,side,e.kind);return {x:pt.x,y:pt.y+offset};
      }
      layers=[];unrouted=[];
      const sorted=active.slice().sort((a,b)=>Math.abs(nodes.get(a.a).x-nodes.get(a.b).x)-Math.abs(nodes.get(b.a).x-nodes.get(b.b).x));
      for(const e of sorted){
        const a=nodes.get(e.a),b=nodes.get(e.b),side=b.x>=a.x?1:-1;
        const u=anchor(e,a,e.sourcePort,side),v=anchor(e,b,e.targetPort,-side);
        const obstacles=boxes.map(box=>{
          const pad=box.node===a||box.node===b?0:8;
          return {l:box.l-pad,t:box.t-pad,r:box.r+pad,b:box.b+pad};
        });
        const guides=(compass||sequence)?[]:g.edge(e.a,e.b,e.id).points.slice(1,-1);
        let points=WireRouter.route(u,v,side,-side,obstacles,layers[0]?.flatMap(row=>row.segments)||[],guides);
        if(WireRouter.blocked(WireRouter.segments(points),obstacles))points=WireRouter.detour(u,v,side,obstacles);
        if(!points){unrouted.push(e);e.path.removeAttribute("d");continue;}
        const segments=WireRouter.segments(points);
        let layer=layers.find(current=>current.every(row=>!WireRouter.conflicts(segments,row.segments)));
        if(!layer){layer=[];layers.push(layer);}
        layer.push({e,points,segments,boxes});const d=WireRouter.path(points);
        for(const element of [e.path,e.hit,e.halo])element.setAttribute("d",d);
        e.path.dataset.channel=String(layers.indexOf(layer)+1);
        e.path.dataset.points=JSON.stringify(points);
      }
      layerNo=Math.max(0,Math.min(layerNo,layers.length-1));drawLayer();
    }

    function positionLabel(e,points,boxes,placed){
      e.label.style.maxWidth=(e.kind==="flow"?162:94)+"px";
      const w=e.label.offsetWidth,h=e.label.offsetHeight;
      const overlap=(a,b)=>Math.max(0,Math.min(a.r,b.r)-Math.max(a.l,b.l))*Math.max(0,Math.min(a.b,b.b)-Math.max(a.t,b.t));
      let best;
      for(const s of WireRouter.segments(points)){
        for(const t of [.5,.3,.7]){
          const along=s.lo+(s.hi-s.lo)*t;
          for(const offset of [0,-1,1]){
            const x=s.h?along:s.pos+offset*(w/2+5),y=s.h?s.pos+offset*(h/2+5):along;
            const box={l:x-w/2-3,t:y-h/2-2,r:x+w/2+3,b:y+h/2+2};
            const area=[...boxes,...placed].reduce((sum,ob)=>sum+overlap(box,ob),0);
            const score=area*100+Math.max(0,(s.h?w:h)-(s.hi-s.lo))*3+Math.abs(offset)*6+Math.abs(.5-t)*6;
            if(!best||score<best.score)best={score,x,y,box};
          }
        }
      }
      if(best){e.label.style.left=best.x+"px";e.label.style.top=best.y+"px";placed.push(best.box);}
    }
    function setMode(next){
      mode=next;layerNo=0;clearFocus();host.dataset.wires=mode;
      for(const [value,b] of modeButtons)b.setAttribute("aria-pressed",String(value===mode));
      for(const e of links){
        const on=visible(e.kind);
        e.halo.style.display=e.path.style.display=e.hit.style.display=on?"":"none";e.label.hidden=!on;
      }
      for(const n of nodes.values())if(n.rel)n.el.hidden=!visible("member");else if(n.context)n.el.hidden=!visible("flow");
      redraw();
    }
    modeBar.replaceChildren();modeBar.hidden=Object.values(available).filter(Boolean).length<2;
    for(const [value,name] of [["read","分句"],["member","结构"],["flow","承接"]]){
      if(!available[value])continue;
      const b=document.createElement("button");b.type="button";b.textContent=name;b.dataset.mode=value;
      b.title={read:"按句法阅读原文，切换到结构或承接可逐项核对关系",member:"看各成员在菱形中承担的角色",flow:"看前后内容怎样衔接，选择连线可查看理由"}[value];
      b.onclick=()=>{setMode(value);save(state());};modeButtons.set(value,b);modeBar.append(b);
    }
    setMode(mode);
    let x=0,y=0,k=1;
    function apply(){
      world.style.transform="translate("+x+"px,"+y+"px) scale("+k+")";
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
      const small=(compass||sequence||nodes.size<=6);
      k=full?Math.max(.035,Math.min(1.04,byWidth,byHeight)):small?Math.max(.78,Math.min(1,byWidth,byHeight)):1;
      const first=items.length?nodes.get(items[0].id):null;
      x=full||r.w*k+36<=w?(w-r.w*k)/2-r.l*k:24-(first?first.x-first.w/2:r.l)*k;
      y=full||r.h*k+52<=h?(h-r.h*k)/2-r.t*k:(first?h/2-first.y*k:24-r.t*k);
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
    observer.observe(area);
    return {center,state,fit,nodes,dispose(){observer.disconnect();if(frame)cancelAnimationFrame(frame);}};
  }
  return {create};
})();
