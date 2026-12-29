import {ManualPartTransactionPort as Board} from './lane/research/vw_636/manualPartTransaction.mjs';
import {createDragPreviewController as ctrl} from './lane/tools/creative_corner/drag_preview_controller.mjs';
import {bakeCreativeParts} from './lane/tools/creative_corner/creative_material_consumer.mjs';
import {simplifyStrokeDP} from './lane/tools/creative_corner/creative_budget_preflight.mjs';
import {runRealConsumerAblation} from './lane/tools/creative_corner/cel_gesture_ablation.mjs';
const attempt=f=>{try{return {ok:true,value:f()}}catch(e){return {ok:false,error:e.message}}};
const stroke=(b,pts,opts={})=>{let c=ctrl({board:b,...opts});c.pointerDown(pts[0]);for(let p of pts.slice(1))c.pointerMove(p);return {c,r:attempt(()=>c.pointerUp())}};
const state=b=>({rev:b.revision, ids:b.list().map(x=>x.part.id)});
let out={samples:[]};
for (let n of [2,9,81,161]){let b=new Board('creative_corner');let {r}=stroke(b,Array.from({length:n},(_,i)=>[8*i/(n-1),0]));let g=bakeCreativeParts(b.list().map(x=>x.part));const a=g.geometry.attributes.position.array;let x=[];for(let i=0;i<a.length;i+=3)x.push(a[i]);out.samples.push({n,r,data:state(b),children:g.totalChildren,min:Math.min(...x),max:Math.max(...x)});g.geometry.dispose()}
{let b=new Board('creative_corner');const {c,r}=stroke(b,[[0,0],[2,0],[2,2]],{role:'concrete',construction:'solid'});out.L={r,after:state(b),rawUndo:attempt(()=>b.undo()),afterRawUndo:state(b)}}
{let b=new Board('creative_corner');const {c,r}=stroke(b,[[0,0],[2,0],[2,2]],{role:'concrete',construction:'solid'});out.intervening={r,after:state(b)};b.create({id:'creative_corner/unrelated',role:'wood',widthM:1,height:1,depthM:.1,construction:'solid'});out.intervening.beforeUndo=state(b);out.intervening.undo=attempt(()=>c.undoLastStroke());out.intervening.afterUndo=state(b)}
{let b=new Board('creative_corner');const first=stroke(b,[[0,0],[2,0]]);const second=stroke(b,[[2,0],[4,0]]);out.reopen={first:first.r,second:second.r,after:state(b)}}
{let b=new Board('creative_corner');for(let i=0;i<4;i++)b.create({id:'creative_corner/e'+i,role:'tile',widthM:8,height:3.2,depthM:.12,construction:'runningBond'});out.budget={before:state(b),stroke:stroke(b,[[0,0],[8,0]],{role:'tile',height:3.2}).r,after:state(b)}}
out.backtracking=simplifyStrokeDP([[0,0],[8,0],[1,0]]);
out.abl=runRealConsumerAblation();
console.log(JSON.stringify(out,null,2));
