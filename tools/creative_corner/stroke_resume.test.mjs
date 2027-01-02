import test from 'node:test';
import assert from 'node:assert/strict';
import {BufferGeometry,Float32BufferAttribute,Uint16BufferAttribute} from 'three';
import {createStrokeChord,strokeChordStep,rebaseStrokeOffset,projectResumedStroke,geometryFingerprint,strokePlanKey,visibleStrokeReceipt,assertPresentedStroke} from './stroke_resume.mjs';
import {planGesture} from './gesture.mjs';
import {ManualPartTransactionPort} from '../../research/vw_636/manualPartTransaction.mjs';
const plan=()=>planGesture([[0,0],[1,0],[1,1]],{parts:[],role:'tile',construction:'runningBond',height:.8,depthM:.12,idPrefix:'corner/wall',mode:'commit'});
function geom(){const g=new BufferGeometry();g.setAttribute('position',new Float32BufferAttribute([0,0,0,1,0,0,0,1,0],3));g.setIndex(new Uint16BufferAttribute([0,1,2],1));return g;}
const initial=()=>createStrokeChord(1,{fps:true,pointerType:'mouse'});
function step(s,kind,fields={}){return strokeChordStep(s,{kind,trusted:true,pointerId:1,buttons:3,...fields});}
const paused=()=>step(initial(),'observe').state,resumed=()=>step(paused(),'resume',{buttons:1}).state,fallback=()=>step(resumed(),'lost',{buttons:1}).state;

test('P01 real endpoint rebases exactly; no camera jump',()=>{const last=[.368023,1.082572],raw=[.981633,.986269],off=rebaseStrokeOffset(last,raw);assert.deepEqual(projectResumedStroke(raw,off),last)});
test('P02 actual new cursor displacement extends from endpoint',()=>{const off=rebaseStrokeOffset([1,1],[3,2]);assert.deepEqual(projectResumedStroke([3.25,2.125],off),[1.25,1.125])});
test('P03 second observation rebases from latest endpoint, no accumulated jump',()=>{const a=rebaseStrokeOffset([1,1],[2,2]);const last=projectResumedStroke([2.5,2],a);const off=rebaseStrokeOffset(last,[-1,2]);assert.deepEqual(projectResumedStroke([-1,2],off),last)});
test('P04 zero offset retains actual ordinary world projection',()=>assert.deepEqual(projectResumedStroke([4.5,-2]),[4.5,-2]));
test('P05 retained original owner after chord and capture loss',()=>assert.equal(step(resumed(),'lost',{buttons:1}).action,'hold'));
test('P06 another trusted left move through same fallback permitted',()=>assert.equal(step(fallback(),'move',{buttons:1}).action,'move'));
test('P07 real final original left release is one commit action',()=>{const a=step(fallback(),'release',{button:0,buttons:0});assert.equal(a.action,'commit');assert.equal(step(a.state,'release',{button:0,buttons:0}).action,'ignore')});
test('P08 canonical real plan receipt verifies exact same specs, parts and ghost',()=>{let p=plan(),g=geom();let r=visibleStrokeReceipt(p,g);assert.ok(assertPresentedStroke(r,p,g,p.newParts));g.dispose()});
test('P09 independent equal actual buffer geometry fingerprints identical',()=>{const a=geom(),b=geom();assert.equal(geometryFingerprint(a),geometryFingerprint(b));a.dispose();b.dispose()});
test('P10 real transaction preview matches visible plan canonical new parts',()=>{const p=plan(),g=geom(),b=new ManualPartTransactionPort('corner');const d=b.previewCreateBatch(p.specs,{expectedRevision:b.revision,expectedHead:b.historyHead});assert.ok(assertPresentedStroke(visibleStrokeReceipt(p,g),p,g,d.parts));d.cancel();g.dispose()});
test('P11 real corner plan includes both segments and receipt budget',()=>{const p=plan(),g=geom(),r=visibleStrokeReceipt(p,g);assert.equal(r.segments,2);assert.equal(r.children,p.newChildren);assert.equal(r.totalChildren,p.totalChildren);g.dispose()});

test('N01 raw off-platform observation cannot rebase',()=>assert.throws(()=>rebaseStrokeOffset([0,0],[5.1,0]),/OUTSIDE/));
test('N02 forged out-of-platform old endpoint rejected',()=>assert.throws(()=>rebaseStrokeOffset([5.1,0],[0,0]),/OUTSIDE/));
test('N03 raw point beyond platform cannot be disguised by offset',()=>assert.throws(()=>projectResumedStroke([6,0],[-3,0]),/OUTSIDE/));
test('N04 rebased point beyond platform cannot form an invisible wall',()=>assert.throws(()=>projectResumedStroke([4,0],[2,0]),/OUTSIDE/));
test('N05 nonfinite raw point rejected',()=>assert.throws(()=>projectResumedStroke([NaN,0]),/OUTSIDE/));
test('N06 nonfinite offset rejected',()=>assert.throws(()=>projectResumedStroke([0,0],[Infinity,0]),/INVALID/));
test('N07 wrong pointer observation cannot claim stroke',()=>assert.equal(step(initial(),'observe',{pointerId:2}).action,'ignore'));
test('N08 untrusted capture loss cannot recover owner',()=>assert.equal(step(resumed(),'lost',{buttons:1,trusted:false}).action,'ignore'));
test('N09 nonchord capture loss fail closed',()=>assert.equal(step(initial(),'lost',{buttons:1}).action,'cancel'));
test('N10 right-only observation cannot begin original left fallback',()=>assert.equal(step(initial(),'observe',{buttons:2}).action,'cancel'));
test('N11 releasing left while observing cannot resume',()=>assert.equal(step(paused(),'resume',{buttons:2}).action,'cancel'));
test('N12 fallback motion no longer physically holding left cancels',()=>assert.equal(step(fallback(),'move',{buttons:0}).action,'cancel'));
test('N13 wrong release order cannot commit',()=>assert.equal(step(fallback(),'release',{buttons:2,button:0}).action,'cancel'));
test('N14 a different canonical path cannot consume last presented receipt',()=>{const p=plan(),g=geom(),r=visibleStrokeReceipt(p,g),q={...p,points:[[0,0],[2,1],[1,1]]};assert.throws(()=>assertPresentedStroke(r,q,g,p.newParts),/STALE/);g.dispose()});
test('N15 changed final specs cannot consume old receipt',()=>{const p=plan(),g=geom(),r=visibleStrokeReceipt(p,g),q={...p,specs:p.specs.map((v,i)=>i? v:{...v,height:2})};assert.throws(()=>assertPresentedStroke(r,q,g,p.newParts),/STALE/);g.dispose()});
test('N16 mismatched transaction parts rejected despite identical plan',()=>{const p=plan(),g=geom(),r=visibleStrokeReceipt(p,g),parts=p.newParts.map((v,i)=>i?v:{...v,color:0});assert.throws(()=>assertPresentedStroke(r,p,g,parts),/STALE/);g.dispose()});
test('N17 altered displayed ghost bytes reject receipt',()=>{const p=plan(),g=geom(),r=visibleStrokeReceipt(p,g);g.attributes.position.setX(0,.2);assert.throws(()=>assertPresentedStroke(r,p,g,p.newParts),/STALE/);g.dispose()});
test('N18 coarse preview or board budget error cannot be treated as authoritative',()=>assert.throws(()=>strokePlanKey({...plan(),code:'PREVIEW_BUDGET_EXCEEDED'}),/AUTHORITATIVE/));
test('N19 absent actual marker geometry cannot produce a receipt',()=>assert.throws(()=>visibleStrokeReceipt(plan(),new BufferGeometry()),/ACTUAL_GHOST/));
test('N20 incomplete derived parts reject forged plan',()=>assert.throws(()=>strokePlanKey({...plan(),newParts:[]}),/AUTHORITATIVE/));
