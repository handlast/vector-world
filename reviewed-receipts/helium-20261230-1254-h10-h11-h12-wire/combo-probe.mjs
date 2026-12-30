import * as THREE from 'three';
import fs from 'node:fs';
import {ManualPartTransactionPort} from './wire-current/lane/research/vw_636/manualPartTransaction.mjs';
import {bakeCreativeParts} from './wire-current/lane/tools/creative_corner/creative_material_consumer.mjs';
import {detectPathWallOpenings,extractWallFrame} from './h10/lane/tools/creative_corner_h10/path_wall_intersection.mjs';
import {applyLocalOpeningsToScene} from './h10/lane/tools/creative_corner_h10/consumer_opening_adapter.mjs';
import {wallToFootprint} from './h11/lane/tools/creative_corner_h11/roof_junction_analyzer.mjs';
import {RoofTransactionPort} from './h11/lane/tools/creative_corner_h11/roof_transaction_port.mjs';
import {normalizePart,localToWorldXZ} from './h12/lane/tools/creative_h12_smart_combo/part_combo_schema.mjs';
const board=new ManualPartTransactionPort('probe');const wall=board.create({id:'probe/wood',role:'wood',construction:'slats',color:0xa09c90,origin:[0,0],widthM:4,height:2.4,depthM:.2,baseY:.18,yawRad:0,lod:'detail'});
const solid=board.create({id:'probe/solid',role:'concrete',construction:'solid',color:0x999999,origin:[0,2],widthM:4,height:2.4,depthM:.2,baseY:.18,yawRad:0,lod:'detail'});
const orig=bakeCreativeParts([wall.part]), other=bakeCreativeParts([solid.part]);
const path=x=>({points:[[x,-1],[x,1]],widthM:.6,baseY:.18});
const p3=detectPathWallOpenings(path(3),wall),pneg=detectPathWallOpenings(path(-1),wall);
function ray(g,x,y,z=1){const m=new THREE.Mesh(g,new THREE.MeshBasicMaterial({side:THREE.DoubleSide}));m.updateMatrixWorld(true);const rr=new THREE.Raycaster(new THREE.Vector3(x,y,z),new THREE.Vector3(0,0,-1)).intersectObject(m,false).length;m.material.dispose();return rr}
const cut=applyLocalOpeningsToScene([{record:wall,geometry:orig.geometry,groups:orig.geometry.groups},{record:solid,geometry:other.geometry,groups:other.geometry.groups}],{'probe/wood':[{id:'door',u0:-.5,u1:.5,v0:0,v1:2.05}]});
let oldEmpty=0,newFilled=0;for(let x=0.65;x<1.95;x+=.025){const a=ray(orig.geometry,x,1.33),b=ray(cut.geometry,x,1.33);if(!a){oldEmpty++;if(b)newFilled++}}
const H10={actualFrame:extractWallFrame(wall),actualPoly:wall.part.poly,insidePath3:p3.status,outsidePathMinus1:pneg.status,rawWallRayAt3:ray(orig.geometry,3,1.33),rawWallRayAtMinus1:ray(orig.geometry,-1,1.33),hostOriginalTri:orig.geometry.index.count/3,hostCutTri:cut.partRanges.get('probe/wood').triCount,withinAffectedHostOriginalGapSamples:oldEmpty,newFilled,farSiblingOriginalTriangles:other.geometry.index.count/3,farSiblingAfterTriangles:cut.partRanges.get('probe/solid').triCount};cut.dispose();orig.geometry.dispose();other.geometry.dispose();
let roofActual;try{roofActual=wallToFootprint(solid.part)}catch(e){roofActual=String(e)}
const roofPort=new RoofTransactionPort({initialWalls:[solid.part]});
let roofNormalized;try{roofNormalized=wallToFootprint(roofPort.listWalls()[0])}catch(e){roofNormalized=String(e)}
const fx=JSON.parse(fs.readFileSync('./wire-current/lane/tools/creative_corner/fixtures/actual-record-fixture.json','utf8'));
const H11={actualPart:roofActual,independentRoofPortWall:roofPort.listWalls()[0],independentRoofPortGeometry:roofNormalized};
const H12={canonicalRoles:fx.records.map(r=>{const v=normalizePart(r.part);return {role:r.part.role,recipe:r.part.meta.construction,ok:v.ok,category:v.part?.category,code:v.code,actualMetaRetained:!!v.part?.meta}}),localYawExample:{actualWorld:[Math.cos(.43),-Math.sin(.43)],candidateWorld:localToWorldXZ([0,0],.43,1,0)}};
console.log(JSON.stringify({H10,H11,H12},null,2));
