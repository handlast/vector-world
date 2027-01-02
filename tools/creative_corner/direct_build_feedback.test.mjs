import test from 'node:test';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';
import {ManualPartTransactionPort} from '../../research/vw_636/manualPartTransaction.mjs';
import {bakeCreativeParts} from './creative_material_consumer.mjs';
import {planRoomBrush} from './room_brush.mjs';
import {buildRevealPlan,revealCount,makeRevealGeometry,disposeRevealGeometry,revealProgress} from './direct_build_feedback.mjs';
import {createPlacementMixer,createPlacementSound} from './placement_sound.mjs';
const P={idPrefix:'corner/room',role:'wood',color:0xa88654,construction:'logWall',height:2.35,depthM:.28,baseY:.18,boardChildren:0,support:()=>true};
const player={active:false,x:4.6,z:4.6};
const pos=(n,f)=>test('POS BF '+n,f),neg=(n,f)=>test('NEG BF '+n,f);
const hash=g=>Object.fromEntries([...Object.entries(g.attributes).map(([k,v])=>[k,createHash('sha256').update(Buffer.from(v.array.buffer,v.array.byteOffset,v.array.byteLength)).digest('hex')]),['index',createHash('sha256').update(Buffer.from(g.index.array.buffer)).digest('hex')]]);
function setup(fn,{old=false,glass=false,mode='room'}={}){
 const b=new ManualPartTransactionPort('corner');
 if(old||glass)b.create({id:'corner/old',role:glass?'glass':'wood',color:0xa87454,construction:'solid',widthM:1,depthM:.15,height:1,baseY:.18,origin:[-3.4,-3.4],yawRad:0});
 const prior=bakeCreativeParts(b.list().map(r=>r.part));const revisionBefore=b.revision;
 const specs=mode==='room'?planRoomBrush([[-1.5,-1.5],[1.5,1.5]],{...P,boardChildren:prior.totalChildren}).specs:[{id:'corner/new',role:'stone',color:0xa7a392,construction:'stoneWall',widthM:2,depthM:.25,height:2,baseY:.18,origin:[0,0],yawRad:.7}];
 const d=b.previewCreateBatch(specs,{expectedRevision:b.revision,expectedHead:b.historyHead}),records=d.commit(),baked=bakeCreativeParts(b.list().map(r=>r.part));
 const o={board:b,baked,prior,records,revisionBefore,start:[-1.5,-1.5],mode,player};
 try{return fn(o)}finally{prior.geometry.dispose();baked.geometry.dispose();}
}
const seq=(a,b)=>{assert.deepEqual([...a].sort((x,y)=>x-y),[...b].sort((x,y)=>x-y))};
pos('real 4-wall batch creates one history receipt; actual children all owned',()=>setup(o=>{const p=buildRevealPlan(o);assert.ok(p.ok);assert.equal(p.ids.length,4);assert.equal(o.board.revision,1);assert.equal(p.childIds.length,o.baked.children.length);assert.equal(p.totalTriangles,o.baked.geometry.index.count/3);assert.equal(p.oldIndexCount,0);}));
pos('all real index entries retained exactly once, no source buffer changes',()=>setup(o=>{const h=hash(o.baked.geometry),p=buildRevealPlan(o);seq(p.indices,o.baked.geometry.index.array);assert.deepEqual(hash(o.baked.geometry),h);}));
pos('old real source stays fully visible in every phase',()=>setup(o=>{const p=buildRevealPlan(o);assert.equal(p.oldChildren,1);assert.equal(p.oldIndexCount,36);const idx=o.baked.geometry.index.array;const old=[];for(let i=0;i<idx.length;i+=3)if(o.baked.memberAt({faceIndex:i/3})==='corner/old')old.push(...idx.slice(i,i+3));assert.deepEqual([...p.indices.slice(0,p.oldIndexCount)],old);for(const t of [0,.2,.5,.9,1])assert.ok(revealCount(p,t).indexCount>=36)}, {old:true}));
pos('child boundary never splits a triangle or actual child',()=>setup(o=>{const p=buildRevealPlan(o);for(let i=0;i<p.childIds.length;i++){const n=p.cuts[i+1]-p.cuts[i];let expected=0;for(let j=0;j<o.baked.geometry.index.count/3;j++)if(o.baked.childAt({faceIndex:j}).childId===p.childIds[i])expected+=3;assert.equal(n,expected);}}));
pos('actual source parent order traverses connected perimeter, not source list',()=>setup(o=>{const p=buildRevealPlan(o);const ids=p.parentOrder.map(x=>x.split('-').at(-1));assert.deepEqual(ids,['西墙','南墙','东墙','北墙']);}));
pos('different starting corner changes source child order',()=>setup(o=>{const a=buildRevealPlan(o),b=buildRevealPlan({...o,start:[1.5,1.5]});assert.notDeepEqual(a.parentOrder,b.parentOrder);seq(a.indices,b.indices);}));
pos('0/mid/final actual draw ranges increase without source mutation',()=>setup(o=>{const p=buildRevealPlan(o),g=makeRevealGeometry(o.baked.geometry,p),h=hash(o.baked.geometry);assert.equal(g.drawRange.count,0);const mid=revealCount(p,.5);g.setDrawRange(0,mid.indexCount);assert.ok(mid.shown>0&&mid.shown<p.childIds.length);assert.ok(mid.indexCount<g.index.count);const end=revealCount(p,1);assert.equal(end.indexCount,g.index.count);disposeRevealGeometry(g);assert.deepEqual(hash(o.baked.geometry),h);}));
pos('visual attributes shared read-only and detach before dispose',()=>setup(o=>{const p=buildRevealPlan(o),g=makeRevealGeometry(o.baked.geometry,p);for(const k of Object.keys(g.attributes))assert.equal(g.attributes[k],o.baked.geometry.attributes[k]);assert.notEqual(g.index,o.baked.geometry.index);disposeRevealGeometry(g);assert.equal(Object.keys(g.attributes).length,0);assert.ok(o.baked.geometry.attributes.position.count>0);}));
pos('actual stone wall reveal supports multiple true quarry block children',()=>setup(o=>{const p=buildRevealPlan(o);assert.ok(p.ok);assert.equal(p.ids.length,1);assert.ok(p.childIds.length>10);}, {mode:'wall'}));
pos('single batch undo exact source and one history step',()=>setup(o=>{const h=o.board.historyDepth;buildRevealPlan(o);assert.equal(o.board.historyDepth,h);o.board.undo();assert.equal(o.board.list().length,0);assert.equal(o.board.historyDepth,h-1);}));
pos('30/60/120Hz same real elapsed time',()=>{for(const hz of [30,60,120]){const frames=Math.ceil(.34*hz);assert.equal(revealProgress({start:0,now:frames*1000/hz,frames}),1)}});
pos('slow software one bounded middle frame then final',()=>{assert.equal(revealProgress({start:0,now:500,frames:0}),.5);assert.equal(revealProgress({start:0,now:1000,frames:1}),1);});
neg('stale revision',()=>setup(o=>assert.throws(()=>buildRevealPlan({...o,revisionBefore:-1}),/STALE/)));
neg('forged receipt',()=>setup(o=>assert.throws(()=>buildRevealPlan({...o,records:o.records.map(r=>({...r}))}),/STALE/)));
neg('duplicate receipt',()=>setup(o=>assert.throws(()=>buildRevealPlan({...o,records:[o.records[0],o.records[0]]}),/STALE/)));
neg('old receipt impersonation',()=>setup(o=>assert.throws(()=>buildRevealPlan({...o,records:[o.board.get('corner/old')]}),/STALE/),{old:true}));
neg('wrong room batch count',()=>setup(o=>assert.throws(()=>buildRevealPlan({...o,records:o.records.slice(0,3)}),/ROOM/)));
neg('empty receipt',()=>setup(o=>assert.throws(()=>buildRevealPlan({...o,records:[]}),/STALE/)));
neg('first person never hides geometry',()=>setup(o=>assert.deepEqual(buildRevealPlan({...o,player:{...player,active:true}}),{ok:false,reason:'FIRST_PERSON_EXACT'})));
neg('player near new wall never hides geometry',()=>setup(o=>assert.deepEqual(buildRevealPlan({...o,player:{active:false,x:1.5,z:0}}),{ok:false,reason:'PLAYER_NEAR_EXACT'})));
neg('unknown player exact display',()=>setup(o=>assert.deepEqual(buildRevealPlan({...o,player:null}),{ok:false,reason:'PLAYER_UNVERIFIED'})));
neg('glass board exact display',()=>setup(o=>assert.deepEqual(buildRevealPlan(o),{ok:false,reason:'GLASS_EXACT'}),{glass:true}));
neg('unimplemented roof path exact display',()=>setup(o=>assert.deepEqual(buildRevealPlan({...o,mode:'roof'}),{ok:false,reason:'UNSUPPORTED_MODE'})));
neg('missing actual child ownership',()=>setup(o=>assert.throws(()=>buildRevealPlan({...o,baked:{...o.baked,childAt:()=>null}}),/BAD_OWNER/)));
neg('forged parent ownership',()=>setup(o=>assert.throws(()=>buildRevealPlan({...o,baked:{...o.baked,memberAt:()=>null}}),/BAD_OWNER/)));
neg('truncated actual draw range',()=>setup(o=>{o.baked.geometry.setDrawRange(0,3);assert.throws(()=>buildRevealPlan(o),/BAD_GEOMETRY/)}));
neg('invalid progress values',()=>setup(o=>{const p=buildRevealPlan(o);for(const v of [-1,1.1,NaN,Infinity])assert.throws(()=>revealCount(p,v),/PROGRESS/)}));
neg('invalid clock',()=>{for(const q of [{start:1,now:0,frames:0},{start:0,now:NaN,frames:0},{start:0,now:1,frames:-1},{start:0,now:1,frames:0,duration:0}])assert.throws(()=>revealProgress(q),/CLOCK/)});
// Genuine WebAudio scheduling contract via deterministic observable test
// substitute. Separate browser proof uses native OfflineAudioContext.
class Param{constructor(){this.calls=[];}setValueAtTime(...x){this.calls.push(['set',...x]);}linearRampToValueAtTime(...x){this.calls.push(['lin',...x]);}exponentialRampToValueAtTime(...x){this.calls.push(['exp',...x]);}}
class Context{constructor(){this.currentTime=1;this.destination={};this.state='running';this.osc=[];this.gains=[];}createWaveShaper(){return{connect(){},disconnect(){}}}createOscillator(){const q={frequency:new Param(),connect(){},disconnect(){},start(t){this.startTime=t},stop(t){this.stopTime=t;this.stops=(this.stops??0)+1}};this.osc.push(q);return q;}createGain(){const q={gain:new Param(),connect(){},disconnect(){}};this.gains.push(q);return q;}close(){this.state='closed';return Promise.resolve();}resume(){return Promise.resolve();}}
pos('six distinct material strikes plus original generic, deterministic bounded envelopes',()=>{const c=new Context(),m=createPlacementMixer(c);for(const r of ['wood','tile','concrete','metal','glass','stone',null])m.strike(r,77);assert.equal(new Set(c.osc.map((o,i)=>JSON.stringify([o.type,o.frequency.calls,c.gains[i].gain.calls]))).size,7);assert.equal(c.osc[5].type,'triangle');assert.equal(c.osc[6].frequency.calls[0][1],140);for(const o of c.osc)assert.ok(o.stopTime-o.startTime<.16&&o.stopTime-o.startTime>0);m.dispose()});
pos('old five exact oscillator profiles and generic retained',()=>{const c=new Context(),m=createPlacementMixer(c);for(const r of ['wood','tile','concrete','metal','glass',null])m.strike(r,77);assert.deepEqual(c.osc.map(x=>x.type),['triangle','square','sine','sine','sine','triangle']);assert.deepEqual(c.gains.map(x=>x.gain.calls[1][1]),[.16,.11,.18,.1,.09,.13]);m.dispose();});
pos('stone deterministic seed and bounded distinct variations',()=>{const c=new Context(),m=createPlacementMixer(c);m.strike('stone',77);m.strike('stone',77);m.strike('stone',78);assert.deepEqual(c.osc[0].frequency.calls,c.osc[1].frequency.calls);assert.notDeepEqual(c.osc[0].frequency.calls,c.osc[2].frequency.calls);m.dispose();});
neg('voice cap 16 cuts oldest; quiet clears all active once',()=>{const c=new Context(),m=createPlacementMixer(c);for(let i=0;i<17;i++)m.strike('stone',i);assert.equal(c.osc[0].stops,2);assert.ok(c.osc.slice(1).every(o=>o.stops===1));m.silence();assert.ok(c.osc.every(o=>o.stops===2));m.dispose();});
function audioTest(fn){const old=globalThis.window;globalThis.window={AudioContext:Context};const b=new ManualPartTransactionPort('corner'),button={setAttribute(){}};const sound=createPlacementSound(b,button),spec={id:'corner/stone',role:'stone',color:0x999999,widthM:1,depthM:1,height:.2,origin:[0,0],yawRad:0};try{return fn({b,sound,spec})}finally{sound.close();globalThis.window=old;}}
pos('actual trusted receipt plays stone exactly once',()=>audioTest(({b,sound,spec})=>{sound.activate({isTrusted:true});const r=b.create(spec);sound.afterPlacement(r,true);sound.afterPlacement(r,true);assert.equal(sound.feedback().audioPlays,1);assert.equal(sound.feedback().audioRole,'stone');}));
neg('untrusted activation never plays',()=>audioTest(({b,sound,spec})=>{sound.activate({isTrusted:false});sound.afterPlacement(b.create(spec),true);assert.equal(sound.feedback().audioPlays,0);}));
neg('forged receipt no sound',()=>audioTest(({b,sound,spec})=>{sound.activate({isTrusted:true});sound.afterPlacement({...b.create(spec)},true);assert.equal(sound.feedback().audioPlays,0);}));
neg('stale receipt no late sound after newer actual transaction',()=>audioTest(({b,sound,spec})=>{sound.activate({isTrusted:true});const r=b.create(spec);b.create({...spec,id:'corner/new'});sound.afterPlacement(r,true);assert.equal(sound.feedback().audioPlays,0);}));
neg('mute blocks actual strike and never replays on reenable',()=>audioTest(({b,sound,spec})=>{sound.activate({isTrusted:true});sound.toggle({isTrusted:true});const r=b.create(spec);sound.afterPlacement(r,true);sound.toggle({isTrusted:true});sound.afterPlacement(r,true);assert.equal(sound.feedback().audioPlays,0);}));
neg('quiet after blur blocks until next trusted activation; no delayed sound',()=>audioTest(({b,sound,spec})=>{sound.activate({isTrusted:true});sound.quiet();const r=b.create(spec);sound.afterPlacement(r,true);sound.activate({isTrusted:true});sound.afterPlacement(r,true);assert.equal(sound.feedback().audioPlays,0);sound.afterPlacement(b.create({...spec,id:'corner/next'}),true);assert.equal(sound.feedback().audioPlays,1);}));
neg('after close no sound',()=>audioTest(({b,sound,spec})=>{sound.activate({isTrusted:true});sound.close();sound.afterPlacement(b.create(spec),true);assert.equal(sound.feedback().audioPlays,0);}));
