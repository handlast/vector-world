import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {readFileSync} from 'node:fs';
const root=pathToFileURL(process.cwd()+'/');
const {ManualPartTransactionPort:Board}=await import(new URL('research/vw_636/manualPartTransaction.mjs',root));
const {planGesture}=await import(new URL('tools/creative_corner/gesture.mjs',root));
const board=new Board('corner');
const app=readFileSync(new URL('tools/creative_corner/app.mjs',root),'utf8');
assert.ok(app.includes("idPrefix:board.hostScope+'/连绘 '+(board.revision+1)"));
function prepare(){
 const g=planGesture([[0,0],[2,0],[2,2]],{parts:board.list().map(x=>x.part),role:'tile',construction:'runningBond',height:2.4,depthM:.12,idPrefix:board.hostScope+'/连绘 '+(board.revision+1)});
 return board.previewCreateBatch(g.specs,{expectedRevision:board.revision,expectedHead:board.historyHead});
}
const states=[];function record(step){states.push({step,revision:board.revision,depth:board.historyDepth,ids:board.list().map(r=>r.id)})}
const a=prepare().commit(),head=board.historyHead;assert.equal(board.historyDepth,1);record('L');
const other=board.create({id:'corner/extra',role:'wood',grainAxis:'y'});record('unrelated wood');
assert.throws(()=>board.undo({expectedHead:head,expectedRevision:board.revision}),/STALE_HISTORY_HEAD/);
assert.equal(board.get(other.id),other);assert.deepEqual(board.list(),[...a,other]);record('stale head rejected, wood untouched');
assert.equal(board.undo().instanceId,other.id);assert.equal(board.historyHead,head);assert.deepEqual(board.list(),a);record('ordinary undo wood');
assert.equal(board.undo().type,'addBatch');assert.equal(board.list().length,0);record('ordinary undo L');
const b=prepare().commit();assert.ok(b.every(x=>!a.some(y=>y.id===x.id)));record('fresh plan, same revision-based ID policy as app');
assert.equal(board.historyDepth,1);board.undo();assert.equal(board.list().length,0);record('ordinary undo next L');
console.log(JSON.stringify(states,null,2));
