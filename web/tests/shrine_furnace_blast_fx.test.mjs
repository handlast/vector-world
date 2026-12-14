import assert from 'node:assert/strict';
import {test} from 'node:test';
import {registerHooks} from 'node:module';
registerHooks({resolve(n,c,next){if(n==='three')return {url:new URL('../vendor/three/build/three.module.min.js',import.meta.url).href,shortCircuit:true};return next(n,c);}});
const {Scene}=await import('three'),{ShrineFurnaceBlastFx}=await import('../shrine_furnace_blast_fx.js');
const d={id:'malevolent_shrine',owner:'s',center:[8,1.5,-2],radius:42,opened_at:1,age:2,clashing:false};
const status=(state,remaining=.45)=>[{id:'s',domain_status:{furnace:{state,duration:.9,remaining,fuel:state==='spent'?0:100}}}];
const event=(kind,seq)=>({owner:'s',kind,seq,at:3,point:d.center,...(kind==='furnace_release'?{radius:42,terrain_radius:18,terrain_speed:30}:{})});
const fixture=()=>{const fx=new ShrineFurnaceBlastFx(new Scene());fx.sync([],[],[]);return fx;};
test('only a live, paid, server-confirmed charge paints dust, not a full fuel meter or a flying arrow',()=>{
 const fx=fixture();fx.sync([d],[event('furnace_charge',10)],status('ready'));assert.equal(fx.views.size,0);
 fx.sync([d],[event('furnace_charge',10)],status('charging'));const v=fx.views.get('s');
 assert.equal(v.stage,'charge');assert.deepEqual(v.group.children.map(layer=>layer.name),
   ['ember-dust-and-leading-edge','ground-fire-front','vaporize-pillar','outer-shockwave-ring']);
 assert.equal(v.u.charge.value,.5);
 assert.deepEqual(v.group.position.toArray(),[8,0,-2]);assert.equal(v.u.released.value,0);
 fx.sync([{...d,clashing:true}],[event('furnace_cancel',11)],status('ready'));assert.equal(fx.views.size,0);
 fx.sync([d],[event('furnace_charge',10),event('furnace_cancel',11)],status('ready'));assert.equal(fx.views.size,0);
});
test('release uses event origin and two authentic radii; no replay, flash, or open-ended allocations',()=>{
 const fx=fixture(),e=event('furnace_release',12);fx.sync([d],[e],status('spent'));
 const v=fx.views.get('s');assert.equal(v.u.reach.value,42);assert.equal(v.u.terrainReach.value,18);assert.equal(v.stage,'release');
 fx.update(.2);assert.equal(v.u.front.value,3);fx.sync([{...d,age:2.2}],[e,e],status('spent'));assert.ok(Math.abs(v.age-.2)<1e-8);
 for(let i=0;i<3;i++)fx.update(.2);assert.equal(v.u.front.value,18);assert.equal(v.group.children.every(m=>!m.material.depthWrite&&m.material.depthTest),true);
 for(let i=0;i<8;i++)fx.update(.2);assert.equal(fx.views.size,0);assert.equal(fx.root.children.length,0);
 fx.sync([d],[{...e,seq:13,terrain_speed:undefined}],status('spent'));assert.equal(fx.views.size,0);
});
test('connect/reset prime past sequence, restore live charge not spent release; stale snapshot discarded',()=>{
 const fx=fixture(),e=event('furnace_release',22);fx.clear();fx.sync([d],[e],status('spent'));assert.equal(fx.views.size,0);
 fx.sync([{...d,age:30}],[{...e,seq:23}],status('spent'));assert.equal(fx.views.size,0);
 fx.clear();fx.sync([d],[event('furnace_charge',2)],status('charging'));assert.equal(fx.views.size,1);
 fx.sync([],[],[]);assert.equal(fx.views.size,0);
});
test('ground visuals can follow confirmed street height while backend damage centre stays airborne',()=>{
 const fx=fixture(),actors=status('charging');actors[0].domain_status.furnace.ground_y=-1.25;
 const high={...d,center:[3,15,4]};fx.sync([high],[event('furnace_charge',40)],actors);
 assert.equal(fx.views.get('s').group.position.y,-1.25);
 const e={...event('furnace_release',41),point:high.center,ground_y:-1.20};fx.sync([high],[e],status('spent'));
 assert.deepEqual(fx.views.get('s').group.position.toArray(),[3,-1.20,4]);assert.deepEqual(e.point,[3,15,4]);
});
test('only bound environment receives the field, and cancel, reset or replacement clears face heating',async()=>{
 const {furnaceSurfaceUniforms}=await import('../shrine_furnace_blast_fx.js'),fx=fixture();
 const old={uniforms:furnaceSurfaceUniforms()},env={uniforms:furnaceSurfaceUniforms()},actor={uniforms:furnaceSurfaceUniforms()};
 fx.sync([d],[],status('charging'));fx.bindSurface(old);assert.equal(old.uniforms.uFurnaceCount.value,1);
 fx.bindSurface(env);assert.equal(old.uniforms.uFurnaceCount.value,0);
 assert.deepEqual(env.uniforms.uFurnaceAreas.value[0].toArray(),[8,0,-2,42]);assert.equal(actor.uniforms.uFurnaceCount.value,0);
 fx.sync([{...d,clashing:true}],[event('furnace_cancel',4)],status('ready'));fx.bindSurface(env);assert.equal(env.uniforms.uFurnaceCount.value,0);
 fx.sync([d],[event('furnace_release',5)],status('spent'));fx.bindSurface(env);assert.equal(env.uniforms.uFurnaceCount.value,1);
 fx.clear();assert.equal(env.uniforms.uFurnaceCount.value,0);
});

test('wider earned Furnace visual uses live radius on charge reconnect and actual release, not normal Shrine radius',()=>{
 const fx=fixture(),a=status('charging');a[0].domain_status.furnace.radius=72;fx.sync([d],[],a);
 assert.equal(fx.views.get('s').u.reach.value,72);assert.equal(d.radius,42);
 const e={...event('furnace_release',47),radius:72,terrain_radius:72};
 fx.sync([d],[e],status('spent'));const v=fx.views.get('s');assert.equal(v.u.terrainReach.value,72);assert.equal(v.u.reach.value,72);
});

test('the visible outer rim uses the same two-stage arrival times as damage',()=>{
 const fx=fixture(),e={...event('furnace_release',48),radius:200,terrain_radius:200,
   terrain_speed:55,shockwave_distance:100,shockwave_speed:80};
 const inner=200/55,at250=inner+50/80,at299=inner+99/80,end=inner+100/80;
 const sample=(age)=>{
   fx.sync([{...d,radius:200,opened_at:e.at,age}],[e],status('spent'));
   fx.update(0);
   return fx.views.get('s').u;
 };
 let u=sample(inner-.25);
 assert.ok(u.front.value<200);
 assert.equal(u.shockAlpha.value,0);
 assert.equal(u.shockFront.value,200);
 u=sample(at250-.02);assert.ok(u.shockFront.value<250);
 u=sample(at250);assert.ok(Math.abs(u.shockFront.value-250)<1e-8);
 u=sample(at299);assert.ok(Math.abs(u.shockFront.value-299)<1e-8);
 assert.ok(u.shockAlpha.value>=.48);
 u=sample(end+.2);assert.equal(u.shockFront.value,300);assert.ok(u.shockAlpha.value>0);
 u=sample(end+.5);assert.equal(u.shockAlpha.value,0);
});

test('damage edge holds the last authoritative sample through slow motion, dropouts and Shrine loss',()=>{
 const fx=fixture(),e={...event('furnace_release',49),radius:200,terrain_radius:200,
   terrain_speed:55,shockwave_distance:100,shockwave_speed:80};
 const inner=200/55,arrival=inner+50/80;
 fx.sync([d],[e],status('spent'),e.at+.5);
 const v=fx.views.get('s');
 assert.equal(v.u.front.value,27.5);
 for(let i=0;i<10;i++)fx.update(.1);
 assert.equal(v.u.front.value,27.5);
 fx.sync([],[],[],e.at+inner-.01);
 assert.ok(v.u.front.value<200);
 assert.equal(v.u.shockAlpha.value,0);
 fx.sync([],[e,e],[],e.at+arrival-.01);
 fx.update(.05);
 assert.ok(Math.abs(v.u.shockFront.value-249.2)<1e-8);
 assert.equal(v.u.front.value,200);
 fx.sync([],[],[],e.at+arrival);
 assert.ok(Math.abs(v.u.shockFront.value-250)<1e-8);
 assert.equal(fx.views.size,1);
 assert.equal(v.u.shockLive.value,1);
 fx.sync([],[],[],e.at+inner+1.25+.04);
 assert.equal(v.u.shockLive.value,0);
 assert.ok(v.u.shockAlpha.value>0);
 fx.sync([],[],[],e.at+inner+1.25+.5);
 assert.equal(v.u.shockAlpha.value,0);
 fx.sync([],[e],[],e.at+inner+1.25+1.1);
 assert.equal(fx.views.size,0);
 assert.equal(fx.root.children.length,0);
});
