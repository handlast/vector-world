import {pathToFileURL} from 'node:url';
import {resolve} from 'node:path';
import * as T from 'three';
const mod=p=>import(pathToFileURL(resolve(p)));
const {planGesture}=await mod('tools/creative_corner/gesture.mjs');
const {bakeCreativeParts}=await mod('tools/creative_corner/creative_material_consumer.mjs');
const {ManualPartTransactionPort}=await mod('research/vw_636/manualPartTransaction.mjs');
const board=new ManualPartTransactionPort('creative_corner');
const opts={parts:[],idPrefix:'creative_corner/diagnostic',height:1.2,depthM:.2,role:'concrete',construction:'solid',baseY:.18};
const mat=new T.MeshBasicMaterial({side:T.DoubleSide});
function fixture(slope){const g=new T.BufferGeometry();const y=x=>.18+slope*(x+2);g.setAttribute('position',new T.Float32BufferAttribute([-2,y(-2),-1,2,y(2),-1,2,y(2),1,-2,y(-2),1],3));g.setIndex([0,2,1,0,3,2]);g.computeVertexNormals();return new T.Mesh(g,mat);}
const plan=planGesture([[-2,0],[-1,0],[0,0],[1,0],[2,0]],opts);
const baked=bakeCreativeParts(plan.newParts);const mesh=new T.Mesh(baked.geometry,mat);
const results=[];for(const slope of [0,.1,-.1]){const ground=fixture(slope);const samples=[];for(const x of [-1.99,-1,0,1,1.99]){const a=new T.Raycaster(new T.Vector3(x,5,0),new T.Vector3(0,-1,0)).intersectObject(ground)[0];const b=new T.Raycaster(new T.Vector3(x,-5,0),new T.Vector3(0,1,0)).intersectObject(mesh)[0];samples.push({x,groundY:a?.point.y??null,wallBottomY:b?.point.y??null,gap:b&&a?+(b.point.y-a.point.y).toFixed(6):null,normalY:a?.face.normal.y??null});}results.push({slope,samples});ground.geometry.dispose();}
let xyzRejection;try{planGesture([[-2,.18,0],[2,.58,0]],opts);}catch(e){xyzRejection=e.message;}
const summary={fixture:'Synthetic 4m-wide real indexed triangle mesh at 0%/+10%/-10% slopes; no production terrain or browser mutation; current plane drawing is intentional',specs:plan.specs,children:baked.totalChildren,triangles:baked.geometry.index.count/3,results,xyzRejection,boardRevision:board.revision,boardCount:board.list().length};
console.log(JSON.stringify(summary,null,2));baked.geometry.dispose();mat.dispose();
