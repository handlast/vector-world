import * as T from 'three';
import {planGesture} from './gesture.mjs';
import {bakeCreativeParts} from './creative_material_consumer.mjs';
const opts={parts:[],role:'concrete',construction:'solid',height:2.4,depthM:.2,idPrefix:'corner/join-probe',baseY:0};
const p=planGesture([[0,0],[1,0],[1,1]],opts);const b=bakeCreativeParts(p.newParts,{owner:'join_probe'});const m=new T.Mesh(b.geometry,new T.MeshBasicMaterial({side:T.DoubleSide}));m.updateMatrixWorld(true);const ray=new T.Raycaster();const samples=[[.5,0],[1,.5],[.95,.05],[1.05,-.05],[1.025,-.025],[1.08,-.08],[1.2,-.2]];let results=samples.map(([x,z])=>{ray.set(new T.Vector3(x,3,z),new T.Vector3(0,-1,0));return {x,z,hits:ray.intersectObject(m,false).map(h=>h.point.y)}});console.log(JSON.stringify({specs:p.specs,children:b.totalChildren,triangles:b.geometry.index.count/3,results},null,2));b.geometry.dispose();
