"use strict";
// Orthogonal wires leave the field horizontally. Related wires may share a
// socket. Away from the socket, reserve separate lanes around cards.
const WireRouter=(()=>{
  const same=(a,b)=>a.x===b.x&&a.y===b.y;
  function simplify(points){
    const out=[];
    for(const p of points){
      if(out.length && same(out.at(-1),p))continue;
      while(out.length>1){
        const u=out.at(-2),v=out.at(-1);
        if((u.x===v.x&&v.x===p.x&&(v.y-u.y)*(p.y-v.y)>=0)||(u.y===v.y&&v.y===p.y&&(v.x-u.x)*(p.x-v.x)>=0))out.pop();
        else break;
      }
      out.push(p);
    }
    return out;
  }
  function segments(points){
    return points.slice(1).map((p,i)=>{
      const q=points[i],h=p.y===q.y;
      return {h,pos:h?p.y:p.x,lo:Math.min(h?q.x:q.y,h?p.x:p.y),hi:Math.max(h?q.x:q.y,h?p.x:p.y)};
    });
  }
  function score(points,boxes,drawn){
    let hits=0,cross=0,overlap=0,length=0;
    for(const a of segments(points)){
      length+=a.hi-a.lo;
      for(const box of boxes){
        const [u,v,l,r]=a.h?[box.t,box.b,box.l,box.r]:[box.l,box.r,box.t,box.b];
        if(a.pos>u && a.pos<v && a.hi>l && a.lo<r)hits++;
      }
      for(const b of drawn){
        if(a.h!==b.h){
          if(b.pos>a.lo+.1 && b.pos<a.hi-.1 && a.pos>b.lo+.1 && a.pos<b.hi-.1)cross++;
        }else if(Math.abs(a.pos-b.pos)<8){
          overlap+=Math.max(0,Math.min(a.hi,b.hi)-Math.max(a.lo,b.lo)-3);
        }
      }
    }
    return hits*1e9+cross*1e5+overlap*11+length+Math.max(0,points.length-2)*17;
  }
  function route(a,b,signA,signB,boxes,drawn,guides=[]){
    const u={x:a.x+signA*16,y:a.y},v={x:b.x+signB*16,y:b.y};
    const minX=Math.min(u.x,v.x),maxX=Math.max(u.x,v.x),minY=Math.min(u.y,v.y),maxY=Math.max(u.y,v.y);
    const local=boxes.filter(r=>r.r>=minX-65&&r.l<=maxX+65&&r.t<=maxY+320&&r.b>=minY-320);
    const xs=new Set([u.x,v.x,(u.x+v.x)/2]),ys=new Set([u.y,v.y,(u.y+v.y)/2,minY-28,maxY+28]);
    for(const r of local){
      if(r.r>=minX && r.l<=maxX){ys.add(r.t-12);ys.add(r.b+12);}
      if(r.b>=minY && r.t<=maxY){xs.add(r.l-12);xs.add(r.r+12);}
    }
    for(const p of guides){xs.add(p.x);ys.add(p.y);}
    let best=null,price=Infinity;
    function tryPath(middle){
      const path=simplify([a,u,...middle,v,b]);
      const cost=score(path,boxes,drawn);
      if(cost<price){best=path;price=cost;}
    }
    if(u.y===v.y)tryPath([]);
    for(const x of xs)tryPath([{x,y:u.y},{x,y:v.y}]);
    for(const y of ys){
      for(const offset of [0,12,26]){
        const l=u.x+signA*offset,r=v.x+signB*offset;
        tryPath([{x:l,y:u.y},{x:l,y},{x:r,y},{x:r,y:v.y}]);
      }
    }
    if(price>=1e5){
      // For a congested edge, search independent entry and exit lanes.
      // Include directions that pass above or below a previously routed wire.
      for(const s of drawn){
        if(s.h && s.hi>=minX-64 && s.lo<=maxX+64 && s.pos>=minY-340 && s.pos<=maxY+340){
          ys.add(s.pos-14);ys.add(s.pos+14);
        }
      }
      for(const r of local){ys.add(r.t-38);ys.add(r.b+38);}
      const exits=[0,13,31,51,79];
      for(const y of ys)for(const left of exits)for(const right of exits){
        const l=u.x+signA*left,r=v.x+signB*right;
        tryPath([{x:l,y:u.y},{x:l,y},{x:r,y},{x:r,y:v.y}]);
      }
    }
    return best;
  }
  // Test whole corridors, including elbows and endpoints. Scoring alone cannot
  // guarantee separation when a graph has no planar embedding in this layout.
  function conflicts(as,bs,gap=5){
    const interval=(lo,hi,lo2,hi2)=>Math.max(0,lo-hi2,lo2-hi);
    for(const a of as)for(const b of bs){
      if(a.h===b.h){
        if(Math.abs(a.pos-b.pos)<gap && interval(a.lo,a.hi,b.lo,b.hi)<gap)return true;
      }else if(b.pos>=a.lo-gap && b.pos<=a.hi+gap && a.pos>=b.lo-gap && a.pos<=b.hi+gap)return true;
    }
    return false;
  }
  function blocked(seg,boxes){
    return seg.some(a=>boxes.some(r=>a.h?
      a.pos>r.t+.01&&a.pos<r.b-.01&&a.hi>r.l+.01&&a.lo<r.r-.01:
      a.pos>r.l+.01&&a.pos<r.r-.01&&a.hi>r.t+.01&&a.lo<r.b-.01));
  }
  // A sparse rectilinear grid around box boundaries is needed only after the
  // inexpensive channel search cannot get past an obstacle.
  function detour(a,b,sign,boxes){
    const u={x:a.x+sign*10,y:a.y},v={x:b.x-sign*10,y:b.y};
    const xs=[...new Set([u.x,v.x,...boxes.flatMap(r=>[r.l-5,r.r+5])])].sort((x,y)=>x-y);
    const ys=[...new Set([u.y,v.y,...boxes.flatMap(r=>[r.t-5,r.b+5])])].sort((x,y)=>x-y);
    const key=(i,j)=>j*xs.length+i, point=k=>({x:xs[k%xs.length],y:ys[Math.floor(k/xs.length)]});
    const start=key(xs.indexOf(u.x),ys.indexOf(u.y)),end=key(xs.indexOf(v.x),ys.indexOf(v.y));
    const prev=new Map([[start,null]]),queue=[start];
    for(let i=0;i<queue.length&&!prev.has(end);i++){
      const at=queue[i],col=at%xs.length,row=Math.floor(at/xs.length);
      for(const [x,y] of [[col+1,row],[col-1,row],[col,row+1],[col,row-1]]){
        if(x<0||y<0||x>=xs.length||y>=ys.length)continue;
        const next=key(x,y);
        if(prev.has(next)||blocked(segments([point(at),point(next)]),boxes))continue;
        prev.set(next,at);queue.push(next);
      }
    }
    if(!prev.has(end))return null;
    const middle=[];for(let k=end;k!==null;k=prev.get(k))middle.push(point(k));
    const result=simplify([a,...middle.reverse(),b]);return blocked(segments(result),boxes)?null:result;
  }

  function path(points){
    const fmt=p=>p.x.toFixed(2)+","+p.y.toFixed(2);
    let d="M"+fmt(points[0]);
    for(let i=1;i<points.length-1;i++){
      const p=points[i],a=points[i-1],b=points[i+1];
      const left=Math.hypot(a.x-p.x,a.y-p.y),right=Math.hypot(b.x-p.x,b.y-p.y);
      const radius=Math.min(2,left/2,right/2);
      const toward=(q,r)=>({x:p.x+(q.x-p.x)*radius/r,y:p.y+(q.y-p.y)*radius/r});
      d+=" L"+fmt(toward(a,left))+" Q"+fmt(p)+" "+fmt(toward(b,right));
    }
    return d+" L"+fmt(points.at(-1));
  }
  return {route,path,score,segments,blocked,detour,conflicts};
})();
