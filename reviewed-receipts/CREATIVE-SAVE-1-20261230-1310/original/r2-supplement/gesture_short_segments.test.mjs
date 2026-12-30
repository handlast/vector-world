import {test} from 'node:test';
import assert from 'node:assert/strict';
import {planGesture} from './gesture.mjs';
const opts={parts:[],role:'tile',construction:'runningBond',height:2.4,depthM:.12,idPrefix:'corner/test'};
const plan=points=>planGesture(points,opts);
const short=[ [0,0], [.10,0], [.11,.035], [.2,.08], [.5,.08] ];
test('irregular tiny turn keeps start/release and real minimum segment',()=>{
 const x=plan(short);assert.deepEqual(x.points[0],[0,0]);assert.deepEqual(x.points.at(-1),[.5,.08]);assert.ok(x.specs.every(s=>s.widthM>=.05-1e-9));
});
test('short leading jitter keeps actual starting point',()=>{const x=plan([[0,0],[.02,.02],[.2,0],[.7,0]]);assert.deepEqual(x.points[0],[0,0]);assert.deepEqual(x.points.at(-1),[.7,0]);});
test('short final jitter retains actual final point',()=>{const x=plan([[0,0],[.3,0],[.5,0],[.51,.03]]);assert.deepEqual(x.points.at(-1),[.51,.03]);assert.ok(x.specs.every(s=>s.widthM>=.05-1e-9));});
test('closed rectangle with tiny corner sample remains closed',()=>{const x=plan([[0,0],[1,0],[1.02,.03],[1,1],[0,1],[0,0]]);assert.deepEqual(x.points[0],x.points.at(-1));assert.ok(x.specs.length>=3);});
test('whole stroke shorter than 5cm still invalid',()=>assert.throws(()=>plan([[0,0],[.02,.01],[.03,0]]),/SEGMENT_TOO_SHORT/));
test('self intersection not erased by simplification',()=>assert.throws(()=>plan([[0,0],[1,1],[0,1],[.02,.98],[1,0]]),/SELF_INTERSECTION/));
test('direct reversal remains invalid',()=>assert.throws(()=>plan([[0,0],[1,0],[.98,0],[1,0]]),/BACKTRACK|SELF_INTERSECTION/));
test('tiny fully closed loop remains invalid',()=>assert.throws(()=>plan([[0,0],[.02,0],[.02,.02],[0,.02],[0,0]]),/DEGENERATE_LOOP|SEGMENT_TOO_SHORT|SELF_INTERSECTION|COLLAPSED_BACKTRACK/));
