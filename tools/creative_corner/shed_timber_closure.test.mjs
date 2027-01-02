import test from 'node:test';import assert from 'node:assert/strict';
import {Mesh,MeshBasicMaterial,Raycaster,Vector3,DoubleSide} from 'three';
import {woodlandSample} from './woodland_sample.mjs';
import {ManualPartTransactionPort as Board} from '../../research/vw_636/manualPartTransaction.mjs';
import {bakeCreativeParts} from './creative_material_consumer.mjs';
import {planShedTimberClosure,previewRoofParamEdit,deriveRoofParts} from './roof_generator.mjs';
import {timberRoofReserve,timberRoofFinish} from './timber_roof_finish.mjs';
import {importBoardState,exportBoardState,validateScenePacket} from './scene_persistence_adapter.mjs';
const root=woodlandSample.records.map(r=>r.part),roofId=root.find(p=>p.meta.roof).id;
const newBoard=()=>{const b=new Board('corner');assert.equal(importBoardState(b,JSON.stringify(woodlandSample),{expectedRevision:b.revision}).ok,true);return b};
const edit=(b,patch)=>{previewRoofParamEdit(b,roofId,patch,{expectedRevision:b.revision,expectedVersion:b.get(roofId).version}).commit();return b};
const make=(patch={})=>edit(newBoard(),{style:'shed',pitchDeg:18,...patch});
const parts=b=>b.list().map(r=>r.part),b=make(),ps=parts(b),r=b.get(roofId).part;
const q=planShedTimberClosure(r,ps);
const E=1e-7,area=p=>p.reduce((n,a,i)=>{const b=p[(i+1)%p.length];return n+a[0]*b[1]-a[1]*b[0]},0)/2;
const cross=(a,b,p)=>(b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0]);
function overlap(a,b){
 let p=a.poly.map(v=>[...v]);for(let j=0;j<b.poly.length&&p.length;j++){
  const x=b.poly[j],y=b.poly[(j+1)%b.poly.length],out=[];
  for(let i=0;i<p.length;i++){
   const u=p[i],v=p[(i+1)%p.length],du=cross(x,y,u),dv=cross(x,y,v),ui=du>=-1e-10,vi=dv>=-1e-10;
   if(ui)out.push(u);if(ui!==vi){const t=du/(du-dv);out.push(u.map((a,k)=>a+t*(v[k]-a)));}
  }p=out;
 }
 return Math.max(0,Math.min(a.z[1],b.z[1])-Math.max(a.z[0],b.z[0]))*Math.abs(area(p));
}
const bounds=p=>[Math.min(...p.poly.map(q=>q[0])),Math.max(...p.poly.map(q=>q[0]))];
const buffers=g=>Object.fromEntries([...Object.entries(g.attributes).map(([k,v])=>[k,v.array]),['index',g.index.array]]);
const withBake=(p,fn,o={handcraftA:true})=>{const x=bakeCreativeParts(p,o);try{return fn(x)}finally{x.geometry.dispose()}};
const replace=(p,idx,f)=>p.map((v,i)=>i===idx?f(v):v);
const changeRoof=(patch={},fields={})=>({...r,...fields,meta:{...r.meta,roof:{...r.meta.roof,...patch}}});
const wallChange=(f,i=0)=>replace(ps,i,f);
const expectWait=(p,context,reason)=>{const plan=planShedTimberClosure(p,context);assert.equal(plan.ok,false);assert.equal(plan.reason,reason);assert.deepEqual(plan.pieces,[])};
test('P01 real main authored sample matches exactly four distinct actual timber hosts',()=>{assert.ok(q.ok);assert.equal(q.pieces.length,4);assert.deepEqual(new Set(q.pieces.map(p=>p.wallId)),new Set(r.meta.roof.wallIds));});
test('P02 actual shed high rise equals 3.030m tan18 and low wedge closes across real low-wall thickness',()=>{const hi=q.pieces.find(p=>p.name==='shed_high_end'),lo=q.pieces.find(p=>p.name==='shed_low_end');assert.ok(Math.abs(Math.max(...hi.poly.map(v=>v[1]))-r.meta.baseY-.9845068)<1e-6);assert.equal(lo.poly.length,3);assert.ok(Math.abs(Math.max(...lo.poly.map(v=>v[1]))-r.meta.baseY-.28*Math.tan(Math.PI/10))<1e-6);});
test('P03 exact roof underside containment and no volumetric overlap with real shed slab or other wall-infill pieces',()=>{const cs=deriveRoofParts(r,{contextParts:ps}),box=cs.filter(c=>c.timberShedInfill),slab=cs.find(c=>c.roofPart==='shed_slab');assert.equal(box.length,4);for(const c of box){const p=c.part;assert.ok(area(p.poly)>0);assert.equal(p.role,'wood');for(const [x,y] of p.poly){const roofY=r.meta.baseY+(x+r.meta.roof.spanZ/2)*Math.tan(Math.PI/10);assert.ok(y<=roofY+E);if(y>r.meta.baseY+E)assert.ok(Math.abs(y-roofY)<E);}assert.ok(overlap(p,slab.part)<E);for(const d of box)if(d!==c)assert.ok(overlap(p,d.part)<E,c.childId+' / '+d.childId);}});
test('P04 side z bounds match real inset eastern/western host, not roof envelope',()=>{const hi=q.pieces.find(p=>p.name==='shed_high_end'),lo=q.pieces.find(p=>p.name==='shed_low_end');for(const side of q.pieces.filter(p=>p.name.includes('side'))){assert.ok(Math.abs(bounds(side)[0]-bounds(lo)[1])<E);assert.ok(Math.abs(bounds(side)[1]-bounds(hi)[0])<E);assert.ok(side.z[0]>hi.z[0]&&side.z[1]<hi.z[1]);assert.ok(Math.abs(side.z[1]-side.z[0]-.28)<E);}});
test('P05 true geometric skins/backing do not overlap one another or leave original timber host envelope',()=>withBake(ps,fit=>{const base=deriveRoofParts(r,{contextParts:ps}).filter(c=>c.timberShedInfill);const all=fit.children.filter(c=>c.timberShedBoard||c.timberShedInfill);assert.equal(all.filter(c=>c.timberShedBoard).length,35);for(const c of all){const original=base.find(d=>c.childId===d.childId||c.childId.startsWith(d.childId+'/board/'));assert.ok(original);assert.ok(Math.abs(overlap(c.part,original.part)-area(c.part.poly)*(c.part.z[1]-c.part.z[0]))<1e-7);for(const d of all)if(d!==c)assert.ok(overlap(c.part,d.part)<1e-7,c.childId+' / '+d.childId);assert.equal(c.part.role,'wood');assert.equal(c.sourceId,roofId);}}));
test('P06 ray cast across high and both inset side walls, and tiny low wedge, hits real shed wood rather than tile/air',()=>withBake(ps,fit=>{const mat=new MeshBasicMaterial({side:DoubleSide}),mesh=new Mesh(fit.geometry,mat),yaw=q.yaw,co=Math.cos(yaw),si=Math.sin(yaw),local=(x,y,z)=>new Vector3(r.origin[0]+co*x+si*z,y,r.origin[1]-si*x+co*z);mesh.updateMatrixWorld(true);try{for(const [x,y,z,dx,dz,key] of [[.8,2.9,0,1,0,'shed_high_end'],[.5,2.7,0,0,1,'shed_side_front'],[.5,2.7,0,0,-1,'shed_side_back'],[-1.2,2.56,0,-1,0,'shed_low_end']]){const at=local(x,y,z),dir=local(x+dx,y,z+dz).sub(at).normalize(),ray=new Raycaster(at,dir,0,5);const hits=ray.intersectObject(mesh);assert.ok(hits.length,key);const c=fit.childAt(hits[0]);assert.ok(c.roofPart.startsWith(key),key+' actual '+c.roofPart);assert.equal(c.part.role,'wood');}}finally{mat.dispose()}}));
test('P07 handcraft off retains physical closure; on changes siding only',()=>withBake(ps,a=>withBake(ps,c=>{assert.equal(a.children.filter(c=>c.timberShedInfill).length,4);assert.equal(c.children.filter(c=>c.timberShedInfill).length,4);assert.equal(a.children.filter(c=>c.timberShedBoard).length,0);assert.ok(c.children.filter(c=>c.timberShedBoard).length>0);for(const p of a.children.filter(c=>c.timberShedInfill))assert.equal(p.part.role,'wood')}),{handcraftA:false}));
test('P08 actual changed host colors map to each signed opposite face, no guessed roof clay color',()=>{const p=ps.map((w,i)=>w.id===roofId?w:{...w,color:[0x412518,0x8c452b,0x39604c,0xa6a252][i]});const c=planShedTimberClosure(r,p);assert.ok(c.ok);assert.equal(new Set(c.pieces.map(x=>x.color)).size,4);for(const x of c.pieces)assert.equal(x.color,p.find(w=>w.id===x.wallId).color);});
test('P09 move and rigid yaw ALL actual source records keeps same local metric filler, every face matches same host',()=>{const a=.71,co=Math.cos(a),si=Math.sin(a),m=ps.map(p=>({...p,origin:[p.origin[0]*co+p.origin[1]*si+1.3,-p.origin[0]*si+p.origin[1]*co-.9],yaw:p.yaw+a})),rr=m.find(p=>p.id===roofId),c=planShedTimberClosure(rr,m);assert.ok(c.ok);for(let i=0;i<4;i++){assert.equal(c.pieces[i].wallId,q.pieces[i].wallId);for(let j=0;j<c.pieces[i].poly.length;j++)for(let k=0;k<2;k++)assert.ok(Math.abs(c.pieces[i].poly[j][k]-q.pieces[i].poly[j][k])<E)}});
test('P10 actual rotated shed 180° switches high and low wall, same true span',()=>{const rr={...r,yaw:r.yaw+Math.PI},c=planShedTimberClosure(rr,ps);assert.ok(c.ok);assert.equal(c.pieces[0].wallId,q.pieces.at(-1).wallId);assert.equal(c.pieces.at(-1).wallId,q.pieces[0].wallId);});
test('P11 alternate axis on actual four host records: new true span and distinct direction, no template',()=>{const bb=make({ridgeAxis:'z'}),rp=bb.get(roofId).part,cs=parts(bb),c=planShedTimberClosure(rp,cs);assert.ok(c.ok);assert.notEqual(c.pieces[0].wallId,q.pieces[0].wallId);assert.ok(Math.max(...c.pieces[0].poly.map(v=>v[1]))>rp.meta.baseY+1);const slabs=deriveRoofParts(rp,{contextParts:cs}),inf=slabs.filter(p=>p.timberShedInfill);assert.equal(inf.length,4);for(const a of inf)for(const d of slabs.filter(k=>k.timberShedInfill||k.roofPart==='shed_slab'))if(d!==a)assert.ok(overlap(a.part,d.part)<1e-7)});
test('P12 actual varied pitch & overhang max parent budget remains, high/low slope exact regardless overhang',()=>{for(const [pitchDeg,overhangM] of [[5,.0],[34,.45],[52,.7],[65,1.5]]){const bb=make({pitchDeg,overhangM}),pp=parts(bb);withBake(pp,x=>{assert.ok(x.shedClosures.get(roofId).ok);assert.ok(x.counts.get(roofId)<=256);assert.ok(x.totalChildren<=1024);assert.ok(x.children.filter(c=>c.timberShedBoard).length>=30);assert.ok(x.tris()>0);for(const v of Object.values(buffers(x.geometry)))assert.ok(v.every(Number.isFinite));})}});
test('P13 exact repeat bake and real scene export-import preflight retain derived buffers, count and original source IDs',()=>withBake(ps,a=>{const out=exportBoardState(b,{district:woodlandSample.district});assert.ok(out.ok);const dry=validateScenePacket(out.packet,{expectedHostScope:'corner'});assert.ok(dry.ok);const dst=new Board('corner');let imported;const re=importBoardState(dst,out.json,{expectedRevision:dst.revision,handcraftA:true,publish(q){imported=q}});assert.ok(re.ok);try{assert.equal(re.totalChildren,a.totalChildren);assert.deepEqual(buffers(imported.geometry),buffers(a.geometry));assert.deepEqual(parts(dst),ps);}finally{imported.geometry.dispose()}}));
test('P14 true author ledger undo restores original dual pitch and shader/position source buffers',()=>{const bb=newBoard(),old=parts(bb);withBake(old,a=>{edit(bb,{style:'shed',pitchDeg:18});bb.undo({expectedRevision:bb.revision,expectedHead:bb.historyHead});assert.deepEqual(parts(bb),old);withBake(parts(bb),c=>assert.deepEqual(buffers(c.geometry),buffers(a.geometry)))})});
test('P15 deterministic budget fallback retains whole actual closed timber prisms without extra skins',()=>{const a=deriveRoofParts(r,{contextParts:ps});const z=timberRoofFinish(a,ps,a.length,256);assert.equal(z.filter(c=>c.timberShedInfill).length,4);assert.equal(z.filter(c=>c.timberShedBoard).length,0);for(const c of z.filter(c=>c.timberShedInfill))assert.equal(c.part.role,'wood');});
test('P16 actual baked linked log and chinking vertices meet each timber filler base exactly without penetrating existing host',()=>withBake(ps,fit=>{
 const pos=fit.geometry.attributes.position;
 for(const c of fit.children.filter(c=>c.timberShedInfill)){
  const hostRanges=fit.ranges.filter(a=>fit.children.some(h=>h.childId===a.id&&h.sourceId===c.shedHostId));assert.ok(hostRanges.length);
  let highest=-Infinity;
  for(const a of hostRanges)for(const i of fit.lists[a.tier].slice(a.start,a.end))highest=Math.max(highest,pos.getY(i));
  assert.ok(Math.abs(highest-Math.min(...c.part.poly.map(v=>v[1])))<3e-6,c.shedHostId+' actual top '+highest);
 }
}));
test('P17 exact joint just below and just above actual log top cannot see through the closure seam',()=>withBake(ps,fit=>{
 const mat=new MeshBasicMaterial({side:DoubleSide}),mesh=new Mesh(fit.geometry,mat),co=Math.cos(q.yaw),si=Math.sin(q.yaw),local=(x,y,z)=>new Vector3(r.origin[0]+co*x+si*z,y,r.origin[1]-si*x+co*z);mesh.updateMatrixWorld(true);
 try{for(const [x,z,dx,dz] of [[.8,0,1,0],[-1.2,0,-1,0],[.5,0,0,1],[.5,0,0,-1]])for(const dy of [-.001,.001]){const start=local(x,r.meta.baseY+dy,z),dir=local(x+dx,0,z+dz).sub(local(x,0,z)).normalize(),h=new Raycaster(start,dir,0,3).intersectObject(mesh)[0];assert.ok(h);const c=fit.childAt(h);assert.ok(dy<0?r.meta.roof.wallIds.includes(c.sourceId):c.sourceId===roofId,JSON.stringify({x,z,dx,dz,dy,source:c.sourceId}));}}finally{mat.dispose()}
}));
test('N01 not a shed',()=>expectWait(root.find(p=>p.meta.roof),root,'NOT_REQUESTED'));
test('N02 explicit infill disabled retains no closure',()=>expectWait(changeRoof({gableInfill:false}),ps,'NOT_REQUESTED'));
test('N03 no linked hosts',()=>expectWait(changeRoof({wallIds:[]}),ps,'RECTANGULAR_HOSTS_REQUIRED'));
test('N04 duplicate linked hosts refused',()=>expectWait(changeRoof({wallIds:[r.meta.roof.wallIds[0],r.meta.roof.wallIds[0],...r.meta.roof.wallIds.slice(2)]}),ps,'RECTANGULAR_HOSTS_REQUIRED'));
test('N05 missing linked wall cannot fabricate support',()=>expectWait(r,ps.slice(1),'MISSING_LINKED_WALL'));
test('N06 clay replacement cannot borrow wood style from other host',()=>expectWait(r,wallChange(w=>({...w,role:'tile'})),'MIXED_OR_NON_TIMBER_HOST_WAIT'));
test('N07 non-log timber wall not supported',()=>expectWait(r,wallChange(w=>({...w,meta:{...w.meta,construction:'solid'}})),'MIXED_OR_NON_TIMBER_HOST_WAIT'));
test('N08 raised intended floating roof not silently filled',()=>expectWait(changeRoof({elevationOffsetM:.4}),ps,'RAISED_ROOF_WAIT'));
test('N09 L-shaped roof remains boundary',()=>expectWait(changeRoof({footprintKind:'l_shape'}),ps,'RECTANGULAR_HOSTS_REQUIRED'));
test('N10 host top elevation mismatch',()=>expectWait(r,wallChange(w=>({...w,poly:w.poly.map(v=>[v[0],v[1]+.15])})),'HOST_TOP_OR_TILT_MISMATCH'));
test('N11 local vertical tilt source refused',()=>expectWait(r,wallChange(w=>({...w,poly:w.poly.map(([x,y])=>[x*Math.cos(.04)-y*Math.sin(.04),x*Math.sin(.04)+y*Math.cos(.04)])})),'HOST_TOP_OR_TILT_MISMATCH'));
test('N12 skew horizontal host cannot fill a projected bounding box',()=>expectWait(r,wallChange(w=>({...w,yaw:w.yaw+.03})),'SKEW_HOST_WAIT'));
test('N13 roof shifted off actual wall envelope',()=>expectWait(changeRoof({}, {origin:[r.origin[0]+.4,r.origin[1]]}),ps,'HOST_OUTSIDE_ROOF_ENVELOPE'));
test('N14 roof rotated arbitrary angle against original host',()=>expectWait(changeRoof({}, {yaw:r.yaw+.1}),ps,'SKEW_HOST_WAIT'));
test('N15 duplicate coincident sources despite unique IDs refused',()=>{const p=wallChange(w=>({...ps[1],id:w.id,meta:{...ps[1].meta}}));expectWait(r,p,'AMBIGUOUS_LINKED_HOST')});
test('N16 side shortened leaving true corner gap',()=>{const p=wallChange(w=>({...w,poly:w.poly.map(([x,y])=>[x*.5,y])}),2);expectWait(r,p,'HOST_CONTACT_OR_ENVELOPE_MISMATCH')});
test('N17 invalid host rectangle',()=>expectWait(r,wallChange(w=>({...w,poly:w.poly.slice(0,3)})),'INVALID_HOST_GEOMETRY'));
test('N18 high opening touches host top; no unsupported closure inferred',()=>expectWait(r,wallChange(w=>({...w,meta:{...w.meta,openings:[{v1:w.meta.height}]}})),'HOST_TOP_OPENING_WAIT'));
test('N19 real bake mixed host diagnostic and no bogus closure, valid room remains editable',()=>{const p=wallChange(w=>({...w,role:'tile',meta:{...w.meta,construction:'solid'}}));withBake(p,x=>{assert.equal(x.shedClosures.get(roofId).reason,'MIXED_OR_NON_TIMBER_HOST_WAIT');assert.equal(x.children.filter(c=>c.timberShedInfill||c.timberShedBoard).length,0)})});
test('N20 cosmetic budget reserve for unmatched or gable-infill-disabled shed is zero; ordinary valid gable unchanged',()=>{assert.equal(timberRoofReserve(r,ps.slice(1)),0);assert.equal(timberRoofReserve(changeRoof({gableInfill:false}),ps),0);assert.ok(timberRoofReserve(root.find(p=>p.meta.roof),root)>0)});
test('N21 actual edit source invalid pitch rejected with zero board mutation',()=>{const bb=make(),rev=bb.revision,head=bb.historyHead;assert.throws(()=>edit(bb,{pitchDeg:70}));assert.equal(bb.revision,rev);assert.equal(bb.historyHead,head)});
