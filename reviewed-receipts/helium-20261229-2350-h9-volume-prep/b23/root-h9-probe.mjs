import * as THREE from 'three';
import {planGesture} from './gesture.mjs';
import {bakeCreativeParts} from './creative_material_consumer.mjs';
import {buildWallCornerJoins,buildCornerJoinGeometry} from './wall_corner_join.mjs';
import {computeWallJoinMaterialSpans,describeWallJoinInterface} from './wall_join_material_span.mjs';
const path=[[0,0],[1,0],[1,1]],o={parts:[],role:'tile',construction:'runningBond',height:2.4,depthM:.2,baseY:0,idPrefix:'corner/probe',mode:'commit',simplifyTolM:0};
const p=planGesture(path,o);
const specs=p.newParts.map(x=>({id:x.id,role:x.role,color:x.color,...x.meta}));
const span=computeWallJoinMaterialSpans(specs),join=buildWallCornerJoins(p.points,{depthM:.2,height:2.4}),geo=buildCornerJoinGeometry(join.joins);
const baked=bakeCreativeParts(p.newParts);
const move=buildWallCornerJoins(path.map(([x,z])=>[x+4,z+8]),{depthM:.2,height:2.4});
const diffColor=describeWallJoinInterface(specs[0],{...specs[1],color:0x00cc22});
const mat=new THREE.MeshBasicMaterial({side:THREE.DoubleSide}),a=new THREE.Mesh(baked.geometry,mat),b=new THREE.Mesh(geo,mat);a.updateMatrixWorld();b.updateMatrixWorld();
const shots=[[1.05,-.05],[1.025,-.025],[1.08,-.08],[1.2,-.2]].map(([x,z])=>{const cast=ms=>new THREE.Raycaster(new THREE.Vector3(x,5,z),new THREE.Vector3(0,-1,0)).intersectObjects(ms).length;return [x,z,cast([a]),cast([a,b])]});
console.log(JSON.stringify({actualRoles:specs.map(o=>o.role),actualCode:{specs:specs.map(o=>({id:o.id,role:o.role,widthM:o.widthM,construction:o.construction})),span},differentColorInterface:diffColor,oldJoinKey:join.joins[0].key,translatedJoinKey:move.joins[0].key,baseAttributes:Object.keys(baked.geometry.attributes),joinAttributes:Object.keys(geo.attributes),bakedChildren:baked.totalChildren,joinTriangles:geo.index.count/3,shots},null,2))
