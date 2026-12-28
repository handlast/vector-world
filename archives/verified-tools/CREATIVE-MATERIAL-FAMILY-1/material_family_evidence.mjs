import * as T from 'three';
import {ManualPartTransactionPort} from '../../research/vw_636/manualPartTransaction.mjs';
import {bakeSector} from '../../web/tw-buildings/city/bake.mjs';
import {bakePanelFamily} from './material_panel_family.mjs';
const canvas=document.querySelector('canvas'),renderer=new T.WebGLRenderer({canvas,antialias:true});renderer.setSize(1400,850,false);renderer.setPixelRatio(1);
const scene=new T.Scene();scene.background=new T.Color(0xf1ebe1);const camera=new T.OrthographicCamera(-6,6,3.643,-3.643,.1,50);camera.position.set(2.0,4.4,13);camera.lookAt(0,2.65,0);camera.updateMatrixWorld();
scene.add(new T.HemisphereLight(0xfaf2e4,0xc6c9c4,1.8));const light=new T.DirectionalLight(0xfff4d5,2.3);light.position.set(-4,7,6);scene.add(light);
const board=new ManualPartTransactionPort('evidence');
const rows=[
 {id:'wood',role:'wood',color:0xc28a4d,y:3.08,recipe:{unitWidthM:.14,unitHeightM:'span',gapXM:.16,gapYM:0,staggerFraction:0}},
 {id:'brick',role:'tile',color:0xb77258,y:.47,recipe:{unitWidthM:.45,unitHeightM:.22,gapXM:.025,gapYM:.02,staggerFraction:.5}},
];
const labels=[];
for(const row of rows)for(const derived of [false,true]){
 const x=derived?3.1:-3.7,p=board.create({id:'evidence/'+row.id+(derived?'2':'1'),origin:[x,0],widthM:4.3,height:1.85,depthM:row.id==='wood'?.17:.32,baseY:row.y,yawRad:.05,role:row.role,color:row.color}).part;
 const b=derived?bakePanelFamily(p,row.recipe):bakeSector([p]);const g=b.geometry;g.setAttribute('color',g.attributes.aCol);
 scene.add(new T.Mesh(g,new T.MeshStandardMaterial({vertexColors:true,roughness:.85})));
 const label=new T.Vector3(x,row.y-.25,.2).project(camera);
 labels.push({left:(label.x+1)*700,top:(1-label.y)*425,text:row.id+' '+(derived?'actual components · '+b.family.budget.childCount+' children / '+b.family.budget.triangleCount+' triangles':'same-size solid · 1 prism / 12 triangles')});
}
camera.updateMatrixWorld();renderer.render(scene,camera);
for(const l of labels){const el=document.createElement('p');el.textContent=l.text;el.style.left=l.left+'px';el.style.top=l.top+'px';document.body.append(el);}
document.querySelector('header').textContent='SOURCE → VISIBLE COMPONENTS | REAL VECTOR PRISM BAKE';
window.result={gl:renderer.getContext().getError(),parts:board.list().length,meshes:scene.children.filter(x=>x.isMesh).length};document.body.dataset.ready='yes';
