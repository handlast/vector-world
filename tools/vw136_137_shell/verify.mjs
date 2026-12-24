// Node >=24, repository-local dependencies. This harness never calls a playtest endpoint.
import assert from 'node:assert/strict';
import {registerHooks} from 'node:module';
import {planDistrict} from '../../web/tw-buildings/city/district.mjs';
import {buildStreetscape} from '../../web/tw-buildings/city/streetscape.mjs';
import {make,renderParts,bounds,worldPoint} from './model.mjs';
import {R,H,E,volume,verifyLeg,route} from './oracle.mjs';
registerHooks({resolve(s,c,next){return s==='three'?{url:new URL('../../web/vendor/three/build/three.module.min.js',import.meta.url).href,shortCircuit:true}:next(s,c)}});
const {bakeSector}=await import('../../web/tw-buildings/city/bake.mjs');
const sum=a=>a.reduce((u,v)=>u+v,0);
const close=(a,b,tol=1e-7)=>assert(Math.abs(a-b)<=tol,`${a} != ${b}`);
const overlap=(a,b)=>[0,1,2].reduce((v,i)=>v*Math.max(0,Math.min(a[i+3],b[i+3])-Math.max(a[i],b[i])),1);
// Corners are disjoint in each orthant. Independently partition by coordinates
// of both solids and prove the multiplicity for every open cell, not their AABB.
function checkCorners(m){
 for(let X of [-1,1])for(let Z of [-1,1]){
  const group=A=>A.map(q=>q.b).filter(b=>Math.sign(b[0]+b[3])===X&&Math.sign(b[2]+b[5])===Z), a=group(m.oldCorner),b=group(m.corner), both=[...a,...b];
  const grid=[0,1,2].map(k=>[...new Set(both.flatMap(o=>[o[k],o[k+3]]))].sort((a,b)=>a-b));
  for(let i=1;i<grid[0].length;i++)for(let j=1;j<grid[1].length;j++)for(let k=1;k<grid[2].length;k++){
   const p=[i,j,k].map((v,d)=>(grid[d][v]+grid[d][v-1])/2);
   const n=A=>A.filter(o=>p.every((v,t)=>v>o[t]&&v<o[t+3])).length;
   assert.equal(n(b),Number(n(a)>0),'corner occupancy/multiplicity')
  }
 }
}
function floorCheck(m){
 const ids=new Set(m.parts.map(q=>q.id));assert.equal(ids.size,m.parts.length);
 assert(m.parts.every(q=>q.b.every(Number.isFinite)&&volume(q.b)>0&&!q.id.includes('/core/')));
 const terrace=m.parts.find(p=>p.id.endsWith('/terrace/deck')), o=m.source.spec,by=m.lot.baseY;
 for(let f=1;f<o.floors;f++){
  const y=by+o.groundH+(f-1)*o.floorH, t=m.tiers.find(b=>b[1]<=y+E&&b[4]>y+E),a=m.floors[f];
  if(a[0]===terrace){assert.equal(a.length,1);close(terrace.b[4],y+.04);continue}
  for(const q of a){assert(q.b[0]>=t[0]-E&&q.b[3]<=t[3]+E&&q.b[2]>=t[2]-E&&q.b[5]<=t[5]+E);close(q.b[4],y);for(const r of a)if(q!==r)close(overlap(q.b,r.b),0);if(terrace)close(overlap(q.b,terrace.b),0)}
  const plane=[t[0],y-.18,t[2],t[3],y,t[5]], hole=m.flights[f-1]?.hole;
  close(sum(a.map(q=>volume(q.b))),volume(plane)-(hole?overlap(plane,hole):0));
  if(hole)for(const q of a)close(overlap(q.b,hole),0);
 }
 for(const f of m.flights){
  let prev=f.low;const k=f.axis==='x'?0:2,v=2-k,inner=m.tiers[0];
  close(f.steps[0].b[1],f.low);
  for(const q of f.steps){
   assert(q.b[4]>prev&&q.b[4]-prev<=.2+E);assert(q.b[k+3]-q.b[k]>=.24-E);close(q.b[v+3]-q.b[v],1.56);
   assert(q.b[0]>=inner[0]-E&&q.b[3]<=inner[3]+E&&q.b[2]>=inner[2]-E&&q.b[5]<=inner[5]+E);
   prev=q.b[4];
  }
  close(prev,f.hi);
 }
}
function doorTest(m,c,d){
 const A=d.u===0?[d.mid,d.plane+d.sgn*.9]:[d.plane+d.sgn*.9,d.mid];
 const B=d.u===0?[d.mid,d.plane-d.sgn*.9]:[d.plane-d.sgn*.9,d.mid];
 const leg={from:A,to:B,sup:m.ground.map(q=>q.id)};
 const original=m.source.parts.find(p=>p.id===d.pane);const orig=bounds(original);close(sum(m.parts.filter(q=>q.src===d.pane).map(q=>volume(q.b))),volume(orig));
 for(const src of [d.stile,d.pane]){
  const a=m.parts.filter(q=>q.src===src),b=c.parts.filter(q=>q.src===src);assert.deepEqual(a.map(x=>x.id),b.map(x=>x.id));a.forEach((p,i)=>close(volume(p.b),volume(b[i].b)))
 }
 const open=verifyLeg(m,leg),closed=verifyLeg(c,leg);assert(!closed.ok,'closed door passed');
 return {open:!!open.ok,closedBlocked:closed.fail==='capsule penetration'&&(closed.q.startsWith(d.pane)||closed.q.startsWith(d.stile)),reason:open.ok?undefined:open}
}
function baked(m){
 const r=bakeSector(renderParts(m));const arr=r.geometry.getAttribute('position').array;let e=0;
 const rec=new Map(m.parts.map(q=>[q.id,q.b]));for(const range of r.ranges){
   const b=rec.get(range.id), verts=[],idx=r.lists[range.tier];assert.equal(range.end-range.start,36);
   for(let j=range.start;j<range.end;j++){const i=idx[j]*3;verts.push([arr[i],arr[i+1],arr[i+2]])}
   const world=[];for(const x of [b[0],b[3]])for(const y of [b[1],b[4]])for(const z of [b[2],b[5]])world.push(worldPoint(m,x,y,z));
   for(const v of world)e=Math.max(e,Math.min(...verts.map(w=>Math.hypot(...w.map((d,k)=>d-v[k])))));
 }assert(e<.00002);r.geometry.dispose();return e
}
const results={node:process.version,run:'standalone CPU',seeds:[11,23,37],buildings:0,doors:0,openThresholds:0,closedBlocked:0,doorsNotVerified:[],clearRoutes:0,failures:[],representativeRoutes:[],maxBakeErrorMetres:0,negativeControls:[],transverseRoutes:[],transverseNegativeControls:[]};
const gen=[],sweep=[];
for(const seed of results.seeds){const district=planDistrict(seed,30), street=buildStreetscape(district,seed);
 for(const lot of district.lots){
  let before=performance.now();const m=make(lot,seed,street),c=make(lot,seed,street,{open:false});gen.push((performance.now()-before)/2);
  results.buildings++;checkCorners(m);floorCheck(m);
  for(const d of m.doors){results.doors++;const r=doorTest(m,c,d);results.openThresholds+=+r.open;results.closedBlocked+=+r.closedBlocked;if(!r.open||!r.closedBlocked)results.doorsNotVerified.push({seed,lot:lot.id,d:d.face,...r})}
  before=performance.now();const f=route(m),back=route(m,true);sweep.push(performance.now()-before);
  if(f.ok&&back.ok){results.clearRoutes++;close(f.endY,lot.baseY+m.source.spec.groundH+m.source.spec.floorH);if(m.stairLayout==='longitudinal')close(back.endY,m.ground[0].b[4]);else assert(back.endY<.20)}else results.failures.push({seed,lot:lot.id,archetype:lot.archetype,...(!f.ok?f:back)});
  if(m.stairLayout==='transverse'){
   assert(f.ok&&back.ok);assert.equal(m.flights.length,2);assert(m.flights.every(q=>q.axis==='x'));
   results.maxBakeErrorMetres=Math.max(results.maxBakeErrorMetres,baked(m));
   results.transverseRoutes.push({seed,id:lot.id,archetype:lot.archetype,start:m.legs[0].from,streetY:back.endY,groundY:m.ground[0].b[4],f1:m.flights[0].hi,f2:f.endY,intervals:[f.intervals,back.intervals],flightRun:m.flights.map(fl=>Math.abs(fl.end-fl.start)),treadDepth:m.flights.map(fl=>Math.abs(fl.end-fl.start)/fl.n),sidewalkEdge:m.ground[0].b[5]});
   if(!results.transverseNegativeControls.length){
    const probe=(name,b)=>{m.parts.unshift({id:'control/'+name,b,role:'fixture'});const fr=route(m),br=route(m,true);m.parts.shift();assert(!fr.ok&&!br.ok);results.transverseNegativeControls.push({name,forward:fr.fail,reverse:br.fail})};
    const fl=m.flights[0],x=fl.end,z=fl.x,l=fl.hi;
    probe('landing-lip-transverse',[x-.68,l+H-.045,z-.7,x-.50,l+H+.1,z+.7]);
    probe('restore-solid-floor-transverse',fl.hole);
    probe('fill-room-door-transverse',m.rooms.find(r=>r.f===2).cut);
    const closedForward=route(c),closedReturn=route(c,true);assert(!closedForward.ok&&!closedReturn.ok);
    results.transverseNegativeControls.push({name:'close-door-transverse',forward:closedForward.fail,reverse:closedReturn.fail});
    const old=m.streetNear;m.streetNear=old.filter(q=>q.role!=='asphalt');
    // Oracle must reject missing source road before it tries to resolve support IDs.
    assert(!route(m).ok&&!route(m,true).ok);m.streetNear=old;
    results.transverseNegativeControls.push({name:'remove-source-asphalt',forward:'rejected',reverse:'rejected'});
   }
  }
  if(['office','shopfront','mansion'].includes(lot.archetype)&&district.lots.find(l=>l.archetype===lot.archetype)===lot){
   assert(f.ok&&back.ok,`representative house failed: ${seed}/${lot.id}`);results.maxBakeErrorMetres=Math.max(results.maxBakeErrorMetres,baked(m));
   results.representativeRoutes.push({seed,id:lot.id,archetype:lot.archetype,groundY:back.endY,f1:m.flights[0].hi,f2:f.endY,intervals:[f.intervals,back.intervals]});
   if(!results.negativeControls.length){
    const insert=(name,b)=>{m.parts.unshift({id:'control/'+name,b,role:'fixture'});const fr=route(m),br=route(m,true);m.parts.shift();assert(!fr.ok&&!br.ok);results.negativeControls.push({name,forward:fr.fail,reverse:br.fail})};
    const fl=m.flights[0],x=fl.x,z=fl.end, l=fl.hi;
    insert('landing-lip',[x-.7,l+H-.045,z-.68,x+.7,l+H+.1,z-.50]);
    insert('close-original-pane',bounds(m.source.parts.find(p=>p.id===m.doors[0].pane)));
    const r=m.rooms.find(o=>o.f===2);insert('fill-partition-gap',r.cut);
    insert('restore-solid-floor-across-stairwell',m.flights[0].hole);
    const side=m.ground[0],saved=side.b;side.b=[saved[3]+10,...saved.slice(1,3),saved[3]+12,...saved.slice(4)];
    assert(!route(m).ok&&!route(m,true).ok);side.b=saved;
    results.negativeControls.push({name:'move-real-street-support-away',forward:'rejected',reverse:'rejected'});
   }
  }
 }
}
assert.equal(results.representativeRoutes.length,9);
assert.equal(results.closedBlocked,results.doors);
assert.equal(results.openThresholds,results.doors);
assert.equal(results.clearRoutes,90);
assert.equal(results.transverseRoutes.length,6);
assert.equal(results.failures.length,0);
const ps=a=>{const s=[...a].sort((a,b)=>a-b);return {n:s.length,p50:s[Math.ceil(s.length*.5)-1],p95:s[Math.ceil(s.length*.95)-1]}};
results.cpuMs={shellPerState:ps(gen),twoWayCheckPerBuilding:ps(sweep)};
console.log(JSON.stringify(results,null,2));
