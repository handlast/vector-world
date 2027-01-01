// RAWLOG02-R2 topology, adapted to the real manual part local frame and wood UVs.
// The rectangular canonical source is an edit envelope, not rendered/pickable geometry.
import {isCanonicalManualPart, resolvePartLocalFrame, stableSubpartSeed} from './material_local.mjs';

const N=9, RINGS=3, TAU=2*Math.PI;
const sub=(a,b)=>a.map((x,i)=>x-b[i]);
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
const unit=v=>{const len=Math.hypot(...v);if(!(len>0&&Number.isFinite(len)))throw Error('INVALID_RAW_LOG_NORMAL');return v.map(x=>x/len);};

export function rawLogProfile(seed,{wall=false}={}){
  if(!Number.isFinite(seed))throw Error('INVALID_RAW_LOG_SEED');
  const variation=k=>stableSubpartSeed(String(seed),`raw${k}`,'wood');
  return {taper:wall ? .86+.10*variation('taper') : .74+.14*variation('taper'),phase:variation('phase')*TAU,factors:Array.from({length:N},(_,s)=>.89+.11*variation(s))};
}

export function bakeRawLog(p){
  if(p.role!=='wood'||!isCanonicalManualPart(p)||p.poly.length!==4||!(p.room===0||p.room==null))throw Error('RAW_LOG_REQUIRES_MANUAL_WOOD');
  const frame=resolvePartLocalFrame(p);
  const [a,b,,d]=p.poly, w=Math.hypot(...sub(b,a)),h=Math.hypot(...sub(d,a)),depth=p.z[1]-p.z[0];
  if(![w,h,depth].every(v=>v>=.008&&v<=500))throw Error('INVALID_RAW_LOG_SPAN');
  const seed=p.seedVal;
  if(!Number.isFinite(seed))throw Error('INVALID_RAW_LOG_SEED');
  // Stable profile derived from recorded seed; no changes under edits, undo, reload or copy.
  const {taper,phase,factors:factor}=rawLogProfile(seed);
  const rx=w/2,rz=depth/2;
  const origin=frame.originW.map((x,i)=>x+frame.Lx[i]*rx+frame.Lz[i]*rz);
  const transform=([x,y,z],vector=false)=>frame.Lx.map((a,i)=>(vector?0:origin[i])+a*x+frame.Ly[i]*y+frame.Lz[i]*z);
  const at=(s,t)=>{
    const a=(s%N)*TAU/N+phase,f=factor[s%N]*(1+(taper-1)*t);
    return [rx*Math.cos(a)*f,t*h,rz*Math.sin(a)*f];
  };
  // Real polygon normals: average neighboring face normals, with taper and anisotropic scale.
  const normals=Array.from({length:N},(_,s)=>{
    const curr=at(s,0),prev=at(s+N-1,0),next=at(s+1,0),rise=sub(at(s,1),curr);
    const n0=cross(rise,sub(curr,prev)),n1=cross(rise,sub(next,curr));
    return unit(n0.map((x,i)=>x+n1[i]));
  });
  const perimeter=[0];
  for(let j=1;j<=N;j++)perimeter.push(perimeter[j-1]+Math.hypot(...sub(at(j,.5),at(j-1,.5))));

  const vertices=[], indices=[];
  function emit(local,normal,uv,cap){
    const pos=transform(local).map(Math.fround), nor=unit(transform(normal,true));
    if(![...pos,...nor,...uv].every(x=>Number.isFinite(Math.fround(x)))||pos.some(x=>Math.abs(x)>10000))throw Error('RAW_LOG_WORLD_COORD');
    vertices.push({pos,nor,uv,cap});
  }
  for(let i=0;i<RINGS;i++)for(let j=0;j<=N;j++){
    const t=i/(RINGS-1);
    emit(at(j,t),normals[j%N],[t*h,perimeter[j]],false);
  }
  const stride=N+1;
  for(let i=0;i<RINGS-1;i++)for(let j=0;j<N;j++){
    const a=i*stride+j,b=a+1,c=a+stride,d=c+1;
    indices.push(a,c,b,b,c,d);
  }
  for(const t of [0,1]){
    const base=vertices.length, normal=[0,t?1:-1,0];
    emit([0,t*h,0],normal,[.11,0],true);
    for(let j=0;j<N;j++){
      const p=at(j,t);
      emit(p,normal,[p[0]+.11,-p[2]],true);
      const a=base+1+j,b=base+1+(j+1)%N;
      if(t)indices.push(base,b,a);else indices.push(base,a,b);
    }
  }
  // Validate what enters Float32 buffers, including winding and effective world-space area.
  if(vertices.length!==RINGS*(N+1)+2*(N+1)||indices.length!==N*(2*(RINGS-1)+2)*3)throw Error('RAW_LOG_BUFFER_SHAPE');
  for(let k=0;k<indices.length;k+=3){
    const a=vertices[indices[k]],b=vertices[indices[k+1]],c=vertices[indices[k+2]];
    const n=cross(sub(b.pos,a.pos),sub(c.pos,a.pos));
    if(!(Math.hypot(...n)>1e-9&&dot(n,a.nor)>0))throw Error('RAW_LOG_COLLAPSED_TRIANGLE');
  }
  return {vertices,indices};
}
