// CPU-only experimental observer over the city's own mesh and instance buffers. Not a game adapter.
import * as T from 'three';
import { createCity } from '../web/tw-buildings/city/render.mjs';
import { bakeSector, PROP_TEMPLATES } from '../web/tw-buildings/city/bake.mjs';
import { parseOff, FEATURE_KEYS } from '../web/tw-buildings/city/flags.mjs';

const AUTH='DISPLAY_ONLY', UNKNOWN='UNKNOWN', f=Math.fround;
const dict={streetlights:'streetlight',signals:'signal',vehicles:'vehicle',vending:'vending',bollards:'bollard',treeTrunks:'treeTrunk',acUnits:'acUnit',hvacUnits:'hvacUnit',beacons:'beacon',treeCanopies:null};
const vec=(x)=>new T.Vector3(...x);
export function tuple(...parts){
  const valid=x=>Array.isArray(x)?Array.from(x).every(valid):typeof x==='string'||Number.isFinite(x);
  if(!parts.every(valid))throw Error('invalid tuple');
  return JSON.stringify(parts);
}
const fract=x=>x-Math.floor(x),mix=(a,b,t)=>a+(b-a)*t;
function hash(x,y,z){
  const p=[x,y,z].map(v=>fract(f(v*f(.1031))));
  const d=f(f(f(p[0]*f(p[2]+f(31.32)))+f(p[1]*f(p[1]+f(31.32))))+f(p[2]*f(p[0]+f(31.32))));
  return fract(f(f(f(p[0]+d)+f(p[1]+d))*f(p[2]+d)));
}
function noise(x,y,z){
  const [a,b,c]=[x,y,z].map(Math.floor),[u,v,w]=[x,y,z].map(q=>{let h=fract(q);return h*h*(3-2*h)});
  const layer=k=>mix(mix(hash(a,b,k),hash(a+1,b,k),u),mix(hash(a,b+1,k),hash(a+1,b+1,k),u),v);
  return mix(layer(c),layer(c+1),w);
}
function world(g,j,leaf){
  const a=g.attributes.iA,b=g.attributes.iB,p=g.attributes.position;
  const X=a.getX(j),Y=a.getY(j),Z=a.getZ(j), yaw=leaf?b.getW(j):a.getW(j),c=Math.cos(yaw),s=Math.sin(yaw);
  const out=new Float32Array(p.count*3);
  for(let i=0;i<p.count;i++){
    let x=p.getX(i),y=p.getY(i),z=p.getZ(i),r=1;
    if(leaf){
      const n=(v,k,q,m)=>f(f(v*f(k))+f(q*f(m)));
      r=a.getW(j)*(1+.30*(noise(n(x,2.4,X,.65),n(y,2.4,Y,.65),n(z,2.4,Z,.65))-.5)+.14*(noise(n(x,5.2,Z,1.2),n(y,5.2,Y,1.2),n(z,5.2,X,1.2))-.5));
    }
    x*=r*b.getX(j);y*=r*b.getY(j);z*=r*b.getZ(j);
    out.set([X+c*x+s*z,Y+y,Z-s*x+c*z],i*3);
  }
  return out;
}
function same(a,b){return a.length===b.length&&a.every((x,i)=>x===b[i]);}
function catalog(city,seed){
  const rows=[],occs=[],ids=new Set(),placements=new Set();
  const uid=(...s)=>tuple('TW/373b13d/display-v1',seed,...s);
  const add=(key)=>{if(ids.has(key))throw Error('duplicate source address '+key);ids.add(key);return key};
  function row(owner,kind,label,uid0,batch,instance,mesh,pos,idx,tier,offset,placement=null){
    if(!idx.length||idx.length%3)throw Error('bad or empty face range');
    const box=new T.Box3(),v=new T.Vector3();
    for(const i of idx)box.expandByPoint(v.fromArray(pos,i*3));
    rows.push({uid:add(uid0),owner,kind,label,batch,instance,mesh,pos,idx,box,tier,offset,placement});
  }
  const drawnStatic=(mesh,parts,baked)=>{
    const g=mesh.geometry,idx=g.index.array;
    const all=[...baked.lists.macro,...baked.lists.detail];
    if(!same(idx,all)||!same(g.attributes.position.array,baked.geometry.attributes.position.array))throw Error('source mesh disagrees with bake');
    for(let i=0;i<parts.length;i++){
      const r=baked.ranges[i],[owner,p]=parts[i];if(r.id!==p.id)throw Error('source order');
      const offset=r.start+(r.tier==='macro'?0:baked.lists.macro.length);
      row(owner,'static',p.id,uid('static',owner,p.id),mesh.name,0,mesh,g.attributes.position.array,idx.slice(offset,offset+r.end-r.start),r.tier,offset);
    }
  };
  for(const bb of city.blockBatches)drawnStatic(bb.mesh,city.buildings.filter(x=>x.block===bb.id).flatMap(b=>b.parts.map(p=>[b.id,p])),bb.baked);
  const sb=bakeSector(city.street.parts);
  try{drawnStatic(city.group.getObjectByName('city-streetscape'),city.street.parts.map(p=>['street',p]),sb)}finally{sb.geometry.dispose()}
  for(const b of city.buildings)for(const o of b.occluders){
    const id=add(uid('volume',b.id,o.id,o.min,o.max));occs.push(Object.freeze({uid:id,owner:b.id,source:o.id,kind:'baked-occluder',authority:AUTH,visibility:UNKNOWN}));
  }
  for(const [kind,t] of Object.entries(dict)){
    const leaf=t===null,mesh=city.group.getObjectByName(leaf?'city-tree-canopies':'city-inst-'+kind);
    const source=['acUnits','hvacUnits','beacons'].includes(kind)?city.buildings.flatMap(b=>b.instances[kind].map(p=>[b.id,p])):city.street.instances[kind==='treeTrunks'?'trees':kind].map(p=>['street',p]);
    if(!mesh){if(source.length)throw Error('missing mesh');continue}
    const g=mesh.geometry,a=g.attributes.iA,b=g.attributes.iB;
    if(g.instanceCount!==source.length)throw Error('instance length');
    const template=leaf?null:bakeSector(PROP_TEMPLATES[t]);
    try{
      if(!leaf&&(!same(g.index.array,template.geometry.index.array)||!same(g.attributes.position.array,template.geometry.attributes.position.array)))throw Error('template mesh mismatch');
      for(let j=0;j<source.length;j++){
        const [owner,o]=source[j],loc=o.pos.map(f),sc=(o.scale??[1,1,1]).map(f),yaw=f(o.yaw??0);
        if(!same([a.getX(j),a.getY(j),a.getZ(j)],loc)||!same([b.getX(j),b.getY(j),b.getZ(j)],sc)||yaw!==(leaf?b.getW(j):a.getW(j))||(leaf&&f(o.radius)!==a.getW(j)))throw Error('instance provenance');
        const inst=uid('placement',owner,kind,loc);if(placements.has(inst))throw Error('ambiguous placement');placements.add(inst);
        const pos=world(g,j,leaf);
        if(leaf){row(owner,kind,'crown',uid('surface',inst,'crown'),mesh.name,j,mesh,pos,Uint32Array.from({length:pos.length/3},(_,i)=>i),'macro',0,inst);continue;}
        for(let k=0;k<template.ranges.length;k++){
          const r=template.ranges[k],p=PROP_TEMPLATES[t][k];if(r.tier!=='macro')throw Error('unhandled template LOD');
          row(owner,kind,p.id,uid('surface',inst,p.id,p.origin,p.yaw,p.poly,p.z),mesh.name,j,mesh,pos,g.index.array.subarray(r.start,r.end),'macro',r.start,inst);
        }
      }
    }finally{template?.geometry.dispose()}
  }
  return {rows,occs,placements:placements.size};
}

// A single fixed seed/layout and source revision per session. No renderer callbacks can inject state.
// A pick is a one-use local capability, not a serialized claim of GPU visibility or authoritative damage.
export function openDisplaySession({seed=11,count=30}={}){
  if(!Number.isSafeInteger(seed)||!Number.isInteger(count)||count<1||count>30)throw Error('invalid layout');
  let generation=0,revision=0,city,cat;
  const tomb=new Set(),issued=new WeakSet(),tickets=new WeakSet();
  function take(t){if(!tickets.has(t)||t.generation!==generation||t.revision!==revision)return false;tickets.delete(t);return true;}
  const load=()=>{city=createCity({seed,count,on:parseOff(''),presetKey:'night'});try{cat=catalog(city,seed)}catch(e){city.dispose();city=null;throw e}generation++;revision++;};
  load();
  function active(r){return city&&r.mesh.visible&&!tomb.has(r.uid)&&r.offset+r.idx.length<=r.mesh.geometry.drawRange.count;}
  function check(){if(!city)throw Error('unloaded');}
  function meta(r){return {uid:r.uid,owner:r.owner,label:r.label,kind:r.kind,tier:r.tier,batch:r.batch,instance:r.instance,placement:r.placement,triangles:r.idx.length/3,authority:AUTH,presentedPixels:UNKNOWN};}
  return Object.freeze({
    ticket(){const t=Object.freeze({generation,revision});tickets.add(t);return t;},
    get generation(){return generation},get revision(){return revision},
    inventory(){check();return {authority:AUTH,presentedPixels:UNKNOWN,members:cat.rows.map(r=>({...meta(r),cpuDrawEligible:!!active(r)})),occluders:[...cat.occs],placements:cat.placements};},
    // Concrete filtered index streams; a port may re-instance/remesh. CPU plan only. Streams
    // reference source vertex numbering in the named batch; no writes to production geometry.
    streams(){check();const batches=new Map();for(const r of cat.rows){if(!active(r))continue;const key=tuple(r.batch,r.instance);
      let s=batches.get(key);if(!s)batches.set(key,s={batch:r.batch,instance:r.instance,indices:[],members:[]});
      s.members.push({uid:r.uid,start:s.indices.length,count:r.idx.length});for(const k of r.idx)s.indices.push(k);}
      return [...batches.values()].map(s=>({...s,indices:Uint32Array.from(s.indices)}));
    },
    project(origin,dir,{near=0,far=Infinity}={}){
      check();if(![origin,dir].every(a=>Array.isArray(a)&&a.length===3&&a.every(Number.isFinite))||!Number.isFinite(near)||near<0||!(far>=near)||Math.hypot(...dir)===0)throw Error('invalid ray');
      const ray=new T.Ray(vec(origin),vec(dir).normalize()),p=new T.Vector3(),q=new T.Vector3(),s=new T.Vector3(),tmp=new T.Vector3();let best=null,bestD=far;
      for(const r of cat.rows){if(!active(r)||!ray.intersectsBox(r.box))continue;
        for(let i=0;i<r.idx.length;i+=3){
          const v=ray.intersectTriangle(p.fromArray(r.pos,r.idx[i]*3),q.fromArray(r.pos,r.idx[i+1]*3),s.fromArray(r.pos,r.idx[i+2]*3),true,tmp);
          if(!v)continue;const d=ray.origin.distanceTo(v);
          if(d>=near&&(d<bestD||(d===bestD&&(!best||r.uid<best.uid)))){best=r;bestD=d;}
        }}
      if(!best)return null;
      const hit=Object.freeze({...meta(best),distance:bestD,generation,revision,authority:AUTH,presentedPixels:UNKNOWN});issued.add(hit);return hit;
    },
    removeObservation(hit){if(!city||!issued.has(hit)||hit.generation!==generation||hit.revision!==revision||tomb.has(hit.uid))return false;
      issued.delete(hit);tomb.add(hit.uid);revision++;return true;},
    setFlags(t,flags){if(!city||!flags||!Object.entries(flags).every(([k,v])=>FEATURE_KEYS.includes(k)&&typeof v==='boolean')||!take(t))return false;city.setFlags({...city.state.on,...flags});revision++;return true;},
    cameraAt(t,x,y,z){if(!city||![x,y,z].every(Number.isFinite)||!take(t))return false;const c=new T.PerspectiveCamera();c.position.set(x,y,z);c.updateMatrixWorld(true);city.update(c,0);revision++;return true;},
    unload(t){if(!city||!take(t))return false;city.dispose();city=null;cat=null;revision++;return true;},
    revisit(t){if(city||!take(t))return false;load();return true;},
  });
}
