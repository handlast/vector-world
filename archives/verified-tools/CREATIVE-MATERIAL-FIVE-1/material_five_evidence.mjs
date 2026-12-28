import * as T from 'three';
import {ManualPartTransactionPort} from '../../research/vw_636/manualPartTransaction.mjs';
import {bakeSector} from '../../web/tw-buildings/city/bake.mjs';
import {bakeMaterialConstruction,MATERIAL_CONSTRUCTION_PRESETS as P} from './framed_panel_family.mjs';
const W=1500,H=1490,canvas=document.querySelector('canvas'),renderer=new T.WebGLRenderer({canvas,antialias:true});renderer.setSize(W,H,false);renderer.setPixelRatio(1);
const scene=new T.Scene();scene.background=new T.Color(0xf1ebe1);const camera=new T.OrthographicCamera(-6,6,6*H/W,-6*H/W,.1,100);
camera.position.set(1.9,7.2,17);camera.lookAt(0,5.5,0);camera.updateMatrixWorld();
scene.add(new T.HemisphereLight(0xfaf2e4,0xc6c9c4,1.7));const light=new T.DirectionalLight(0xfff4d5,2.4);light.position.set(-4,11,6);scene.add(light);
const board=new ManualPartTransactionPort('evidence'),rows=[
 {id:'wood',role:'wood',color:0xc28a4d,y:9.28,config:P.slats,name:'WOOD · OPEN SLATS'},
 {id:'brick',role:'tile',color:0xb77258,y:7.35,config:P.runningBond,name:'BRICK · RUNNING BOND'},
 {id:'concrete',role:'concrete',color:0xc5c6bb,y:5.42,config:P.precast,name:'CONCRETE · PRECAST PANELS'},
 {id:'metal',role:'metal',color:0x65818c,y:3.49,config:{kind:'frame',recipe:{...P.openFrame.recipe,frame:{depthM:.08}}},name:'METAL · OPEN FRAME'},
 {id:'glass',role:'glass',color:0x90bfd2,y:1.56,config:{kind:'frame',recipe:{...P.glazedFrame.recipe,frame:{...P.glazedFrame.recipe.frame,depthM:.13}}},name:'GLASS · PANES + METAL FRAME'},
];
const labels=[],counts=[],alphaMaterials=[],glassBounds=[];
function text(position,text,cls=''){
 const a=position.clone().project(camera),l=document.createElement('p');l.textContent=text;l.className=cls;l.style.left=(a.x+1)*W/2+'px';l.style.top=(1-a.y)*H/2+'px';document.body.append(l);return [(a.x+1)*W/2,(1-a.y)*H/2];
}
function backing(x,y) {
 const c=document.createElement('canvas');c.width=512;c.height=160;const ctx=c.getContext('2d');
 for(let j=0;j<2;j++)for(let i=0;i<8;i++){ctx.fillStyle=(i+j)%3===0?'#d08554':(i+j)%3===1?'#5e9375':'#d8c66e';ctx.fillRect(i*64,j*80,64,80);}
 ctx.font='bold 34px sans-serif';ctx.textAlign='center';ctx.fillStyle='#243b39';ctx.fillText('VISIBLE BEHIND GLASS',256,93);
 const tex=new T.CanvasTexture(c);tex.colorSpace=T.SRGBColorSpace;
 const mesh=new T.Mesh(new T.PlaneGeometry(4.3,1.43),new T.MeshBasicMaterial({map:tex}));mesh.position.set(x,y+.715,-.28);scene.add(mesh);
}
for(const row of rows){
 text(new T.Vector3(0,row.y+1.43/2,.22),row.name,'row');
 for(const derived of [false,true]){
  const x=derived?3.12:-3.68,p=board.create({id:'evidence/'+row.id+(derived?'2':'1'),origin:[x,0],widthM:4.3,height:1.43,depthM:.20,baseY:row.y,yawRad:0,role:row.role,color:row.color}).part;
  if(row.id==='glass')backing(x,row.y);
  const b=derived?bakeMaterialConstruction(p,row.config):bakeSector([p]),g=b.geometry;g.setAttribute('color',g.attributes.aCol);
  const opaque=new T.MeshStandardMaterial({vertexColors:true,roughness:row.id==='metal'?.34:.82,metalness:row.id==='metal'?.38:0});
  let material=opaque;
  if(row.id==='glass'&&derived){
    const alpha=new T.MeshStandardMaterial({vertexColors:true,roughness:.21,metalness:0,transparent:true,opacity:.28,depthWrite:false});
    alphaMaterials.push(alpha);material=[opaque,alpha];g.clearGroups();
    let start=0,last=-1;
    for(let t=0;t<g.index.count/3;t++){
      const idx=b.memberAt({faceIndex:t})?.fragment==='infill'?1:0;
      if(last!==idx){if(last!==-1)g.addGroup(start,t*3-start,last);last=idx;start=t*3;}
    }
    g.addGroup(start,g.index.count-start,last);
  }
  scene.add(new T.Mesh(g,material));
  const n=derived?b.family.budget.childCount:1,tris=derived?b.family.budget.triangleCount:12;counts.push({row:row.id,derived,n,tris});
  text(new T.Vector3(x,row.y-.18,.2),derived?(n+' real components / '+tris+' triangles'):'1 solid prism / 12 triangles','label');
 }
}
function draw(){renderer.render(scene,camera);}
draw();
window.previewGlass=opacity=>{for(const m of alphaMaterials){m.opacity=opacity;m.needsUpdate=true;}draw();};
window.result={gl:renderer.getContext().getError(),counts,parts:board.list().length};document.body.dataset.ready='yes';
