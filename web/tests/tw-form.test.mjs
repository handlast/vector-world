import test from 'node:test';import assert from 'node:assert/strict';import {registerHooks} from 'node:module';import {readFileSync} from 'node:fs';
const dir=new URL('../tw-buildings/form/',import.meta.url);
registerHooks({resolve(s,c,next){return s==='three'?{url:new URL('../vendor/three/build/three.module.min.js',import.meta.url).href,shortCircuit:true}:next(s,c)}});
const T=await import('three'),{compose}=await import(new URL('layout.mjs',dir)),{bake,memberOnHit}=await import(new URL('mesh.mjs',dir));
for(const s of JSON.parse(readFileSync(new URL('sources.json',dir)))){
 test(s.id+' same source, separate roof/room/opening geometry',()=>{
 const a=compose(s,11),b=compose(s,11);assert.deepEqual(a,b);assert.equal(new Set(a.parts.map(p=>p.id)).size,a.parts.length);assert.notDeepEqual(compose(s,17).parts.filter(p=>p.id.includes('/roof/')).map(p=>p.poly),a.parts.filter(p=>p.id.includes('/roof/')).map(p=>p.poly));
 const m=bake(a.parts);
 const ray=(p,d,far)=>new T.Raycaster(new T.Vector3(...p),new T.Vector3(...d),0,far).intersectObject(m).map(h=>memberOnHit(m,h));
 assert.equal(a.collision,'unknown');assert.equal(a.openings.length+a.unbound.length,s.openings.length);
 for(const q of a.openings){const [x,y,z]=q.center,[nx,,nz]=q.out;
 const testAt=(u,dy)=>ray([x+nx*.55+nz*u,y+dy,z+nz*.55-nx*u],[-nx,0,-nz],1);
 // Panes are unfilled. A mullion may occupy dead centre; sample both clear leaves.
 for(const u of [-.22,.23])assert.deepEqual(testAt(u,0),[],q.id);
 const solid=testAt(q.width*.5+.2,0);assert.ok(solid.some(id=>id.includes('/panel/')),q.id+' jamb neighbor solid');
 }
 const top=s.layers.at(-1),[xl,xr,zf,zb]=top.bounds,z=(zf+zb)/2;
 for(const dz of [-.55,.65]){const hits=new T.Raycaster(new T.Vector3((xl+xr)/2,40,z+dz),new T.Vector3(0,-1,0)).intersectObject(m);assert.match(memberOnHit(m,hits[0]),/\/roof\//);assert.ok(Math.abs(hits[0].face.normal.z)>.15&&Math.abs(hits[0].face.normal.y)>.15);}
 assert.ok(a.parts.some(p=>p.role==='wood'&&p.id.includes('post')));
 m.geometry.dispose();m.material.dispose()
 })}

test('oracle rejects a filled entrance, missing roof, and cross-owner identity; novel seed/layout',()=>{
 const base=JSON.parse(readFileSync(new URL('sources.json',dir)))[0];
 const s={id:'novel-wing',source:'synthetic-regression',land:[],layers:[{lo:1,hi:5,bounds:[-5,4,-3,3],role:'wall_plaster'}],
 openings:[{kind:'door',opening_id:'east',min:[4,1,0],max:[4,2,0]}]}, a=compose(s,73),q=a.openings[0];
 assert.equal(q.face,'level/0/right');assert.deepEqual(q.out.map(v=>Math.round(v)),[1,0,0]);
 const rays=(m)=>new T.Raycaster(new T.Vector3(q.center[0]+.5,q.center[1],q.center[2]),new T.Vector3(-1,0,0),0,1).intersectObject(m);
 assert.equal(rays(bake(a.parts)).length,0);
 const fake={id:a.owner+'/bad-solid',role:'wall',color:0xffffff,origin:[q.center[0],q.center[2]],yaw:Math.PI/2,z:[-.2,0],poly:[[-1,.5],[1,.5],[1,3],[-1,3]]};
 assert.ok(rays(bake([...a.parts,fake])).length);
 const sky=(m)=>new T.Raycaster(new T.Vector3(0,30,.5),new T.Vector3(0,-1,0)).intersectObject(m).map(h=>memberOnHit(m,h));
 assert.match(sky(bake(a.parts))[0],/\/roof\//);
 assert.doesNotMatch(sky(bake(a.parts.filter(r=>!r.id.includes('/roof/'))))[0],/\/roof\//);
 assert.notEqual(a.owner,compose({...s,id:'different-wing'},73).owner);
 const roof=a.parts.find(r=>r.id.endsWith('/roof/front')),top=s.layers[0].hi+.5;
 const half=(s.layers[0].bounds[3]-s.layers[0].bounds[2]+.7)/2;
 const [p0,p1]=roof.poly;assert.ok(Math.abs((p0[1]+(p1[1]-p0[1])*half/p1[0])-top)<1e-8,'roof plane seats at wall top');
 assert.ok(a.inferred.length>0);assert.ok(!base.id.includes('novel'));
});
