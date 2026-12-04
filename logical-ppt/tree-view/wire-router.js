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
        if((u.x===v.x&&v.x===p.x)||(u.y===v.y&&v.y===p.y))out.pop();
        else break;
      }
      if(!out.length||!same(out.at(-1),p))out.push(p);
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

  // Search a rectilinear grid of free lanes. A perpendicular crossing carries a
  // large cost; running along another wire or touching its elbow is forbidden.
  function corridor(a,b,sign,boxes,occupied,margin=100,lead=12){
    const u={x:a.x+sign*lead,y:a.y},v={x:b.x-sign*lead,y:b.y};
    const xmin=Math.min(u.x,v.x)-margin,xmax=Math.max(u.x,v.x)+margin;
    const ymin=Math.min(u.y,v.y)-margin,ymax=Math.max(u.y,v.y)+margin;
    const nearby=boxes.filter(q=>q.r>=xmin&&q.l<=xmax&&q.b>=ymin&&q.t<=ymax);
    const tracks=occupied.filter(s=>s.h?s.pos>=ymin-9&&s.pos<=ymax+9&&s.hi>=xmin-9&&s.lo<=xmax+9:
      s.pos>=xmin-9&&s.pos<=xmax+9&&s.hi>=ymin-9&&s.lo<=ymax+9);
    const xs=new Set([xmin,xmax,u.x,v.x]),ys=new Set([ymin,ymax,u.y,v.y]);
    function lanes(set,candidates,low,high){for(const x of candidates)if(x>=low&&x<=high)set.add(x);}
    for(const q of nearby){lanes(xs,[q.l-8,q.r+8],xmin,xmax);lanes(ys,[q.t-8,q.b+8],ymin,ymax);}
    for(const s of tracks){
      const along=s.h?xs:ys,across=s.h?ys:xs;
      lanes(along,[s.lo-8,s.hi+8],s.h?xmin:ymin,s.h?xmax:ymax);
      lanes(across,[s.pos-8,s.pos+8],s.h?ymin:xmin,s.h?ymax:xmax);
    }
    const X=[...xs].sort((a,b)=>a-b),Y=[...ys].sort((a,b)=>a-b),W=X.length,N=W*Y.length;
    const H=new Int16Array(N),V=new Int16Array(N);
    function range(values,lower,upper,touch){
      let lo=0,hi=values.length;
      while(lo<hi){const m=(lo+hi)>>1;if(values[m]<lower)lo=m+1;else hi=m;}
      const start=lo-(touch?1:0);lo=0;hi=values.length;
      while(lo<hi){const m=(lo+hi)>>1;if(values[m]<=upper)lo=m+1;else hi=m;}
      return [Math.max(0,start),Math.min(values.length-(touch?2:1),lo-1)];
    }
    function stamp(bank,l,t,r,b,h,penalty){
      const [x1,x2]=range(X,l,r,h),[y1,y2]=range(Y,t,b,!h);
      for(let y=y1;y<=y2;y++)for(let x=x1;x<=x2;x++){const i=y*W+x;if(penalty<0)bank[i]=-1;else if(bank[i]>=0)bank[i]+=penalty;}
    }
    for(const q of nearby){
      stamp(H,q.l+.02,q.t+.02,q.r-.02,q.b-.02,true,-1);
      stamp(V,q.l+.02,q.t+.02,q.r-.02,q.b-.02,false,-1);
    }
    for(const s of tracks){
      const thin=3,tip=5;
      if(s.h){
        stamp(H,s.lo-thin,s.pos-thin,s.hi+thin,s.pos+thin,true,-1);
        stamp(V,s.lo,s.pos-.01,s.hi,s.pos+.01,false,1);
        for(const x of [s.lo,s.hi])stamp(V,x-tip,s.pos-tip,x+tip,s.pos+tip,false,-1);
      }else{
        stamp(V,s.pos-thin,s.lo-thin,s.pos+thin,s.hi+thin,false,-1);
        stamp(H,s.pos-.01,s.lo,s.pos+.01,s.hi,true,1);
        for(const y of [s.lo,s.hi])stamp(H,s.pos-tip,y-tip,s.pos+tip,y+tip,true,-1);
      }
    }
    const start=Y.indexOf(u.y)*W+X.indexOf(u.x),end=Y.indexOf(v.y)*W+X.indexOf(v.x);
    const D=new Float64Array(2*N).fill(Infinity),P=new Int32Array(2*N).fill(-1),heap=[];
    function push(row){
      let i=heap.length;heap.push(row);
      while(i){const j=(i-1)>>1;if(heap[j][0]<=row[0])break;heap[i]=heap[j];i=j;}heap[i]=row;
    }
    function pop(){
      const out=heap[0],tail=heap.pop();if(!heap.length)return out;
      let i=0;
      while(2*i+1<heap.length){
        let j=2*i+1;if(j+1<heap.length&&heap[j+1][0]<heap[j][0])j++;
        if(heap[j][0]>=tail[0])break;heap[i]=heap[j];i=j;
      }
      heap[i]=tail;return out;
    }
    const lower=i=>Math.abs(X[i%W]-v.x)+Math.abs(Y[Math.floor(i/W)]-v.y);
    D[2*start]=0;push([lower(start),2*start,0]);
    while(heap.length){
      const [,state,cost]=pop();if(cost!==D[state])continue;
      const i=state>>1,x=i%W,y=Math.floor(i/W);
      if(i===end){
        const middle=[];for(let k=state;k>=0;k=P[k]){const j=k>>1;middle.push({x:X[j%W],y:Y[Math.floor(j/W)]});}
        const result=simplify([a,...middle.reverse(),b]);
        return blocked(segments(result),boxes)?null:result;
      }
      for(const [j,dir,charge] of [[i-1,0,x>0?H[i-1]:-1],[i+1,0,x<W-1?H[i]:-1],
        [i-W,1,y>0?V[i-W]:-1],[i+W,1,y<Y.length-1?V[i]:-1]]){
        if(charge<0)continue;
        const next=2*j+dir,step=Math.abs(X[j%W]-X[x])+Math.abs(Y[Math.floor(j/W)]-Y[y]);
        const d=cost+step+((state&1)!==dir?10:0)+charge*1e6;
        if(d>=D[next])continue;
        D[next]=d;P[next]=state;push([d+lower(j),next,d]);
      }
    }
    return lead>5?corridor(a,b,sign,boxes,occupied,margin,5):null;
  }

  function crossing(a,b){
    if(a.h===b.h)return null;
    const h=a.h?a:b,v=a.h?b:a,x=v.pos,y=h.pos;
    const clearance=Math.min(x-h.lo,h.hi-x,y-v.lo,v.hi-y);
    return clearance>.1?{x,y,clearance}:null;
  }
  function crossingCount(points,others){
    let count=0;
    for(const s of segments(points))for(const t of others)if(crossing(s,t))count++;
    return count;
  }

  function bridgePath(x,y,r,dir=1){
    return "M"+(x-dir*r)+","+y+" q"+(dir*r)+","+(-2*r)+" "+(2*dir*r)+",0";
  }
  function crossingsFor(rows){
    const profile=new Map();
    for(let i=0;i<rows.length;i++)for(let j=0;j<i;j++){
      for(const a of rows[i].segments)for(const b of rows[j].segments){
        const cross=crossing(a,b);if(!cross)continue;
        const row=a.h?rows[i]:rows[j],flat=a.h?a:b;
        if(!profile.has(row.e))profile.set(row.e,new Map());
        const bySegment=profile.get(row.e);
        const index=row.segments.indexOf(flat);
        if(!bySegment.has(index))bySegment.set(index,[]);
        bySegment.get(index).push({...cross,r:Math.min(5,cross.clearance*.45)});
      }
    }
    for(const bySegment of profile.values())for(const marks of bySegment.values()){
      marks.sort((a,b)=>a.x-b.x);
      marks.forEach((m,i)=>{if(i)m.r=Math.min(m.r,(m.x-marks[i-1].x)*.4);if(i+1<marks.length)m.r=Math.min(m.r,(marks[i+1].x-m.x)*.4);});
    }
    return profile;
  }
  function path(points,marks){
    const fmt=p=>p.x.toFixed(2)+","+p.y.toFixed(2);
    let out="M"+fmt(points[0]);
    for(let i=1;i<points.length;i++){
      const a=points[i-1],p=points[i],b=points[i+1],dir=Math.sign(p.x-a.x);
      const jumps=marks?.get(i-1);
      if(jumps)for(const m of dir>0?jumps:[...jumps].reverse()){
        out+=" L"+fmt({x:m.x-dir*m.r,y:m.y})+" q"+(dir*m.r)+","+(-2*m.r)+" "+(2*dir*m.r)+",0";
      }
      if(!b){out+=" L"+fmt(p);break;}
      const left=Math.hypot(a.x-p.x,a.y-p.y),right=Math.hypot(b.x-p.x,b.y-p.y);
      const radius=Math.min(2,left/2,right/2);
      const toward=(q,r)=>({x:p.x+(q.x-p.x)*radius/r,y:p.y+(q.y-p.y)*radius/r});
      out+=" L"+fmt(toward(a,left))+" Q"+fmt(p)+" "+fmt(toward(b,right));
    }
    return out;
  }

  return {route,path,bridgePath,crossingsFor,corridor,simplify,crossing,crossingCount,score,segments,blocked,detour,conflicts};
})();
