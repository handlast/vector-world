import * as T from 'three';
import { OrbitControls } from '../../web/vendor/three/examples/jsm/controls/OrbitControls.js';
import { ManualPartTransactionPort } from '../../research/vw_636/manualPartTransaction.mjs';
import { createPartWithOptionalDefaults } from '../../research/vw_659/manualMaterialThicknessConsumer.mjs';
import { attachEditorGesture } from './index.mjs';

export const board = new ManualPartTransactionPort('studio');
createPartWithOptionalDefaults(board,{id:'studio/A',origin:[-1.7,0],widthM:2.3,height:2.6,
  depthM:0.55,yawRad:0.18,role:'wood',color:0xce8650});
createPartWithOptionalDefaults(board,{id:'studio/B',origin:[1.65,0],widthM:1.8,height:1.7,
  depthM:1,yawRad:-0.4,role:'metal',color:0x338696,lod:'macro'});
const canvas=document.querySelector('canvas'), undo=document.querySelector('#undo');
export const renderer=new T.WebGLRenderer({canvas,antialias:true});
const scene=new T.Scene();
scene.background=new T.Color(0xe4ecf0);
export const camera=new T.PerspectiveCamera(38,1,0.1,100);
camera.position.set(4,4.7,9);
// Deliberately install vendor listeners first.
export const controls=new OrbitControls(camera,canvas);
controls.target.set(0,1.15,0);
controls.update();
const material=new T.ShaderMaterial({
  vertexShader:`
    attribute vec3 aCol;
    varying vec3 shade;
    void main(){
      shade = aCol * (0.48 + 0.68 * max(dot(normal,normalize(vec3(-0.45,1.,0.72))),0.));
      gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
    }`,
  fragmentShader:`
    varying vec3 shade;
    void main(){
      gl_FragColor=vec4(shade,1.);
      #include <colorspace_fragment>
    }`
});
let mode='width', epoch=0;
export const editor=attachEditorGesture({board,camera,canvas,orbitControls:controls,material,
  getMode:()=>mode,viewRevision:()=>epoch});
scene.add(editor.mesh,new T.GridHelper(20,40,0x94aebc,0xc7d6dd));
function size() {
  const {width,height}=canvas.getBoundingClientRect();
  renderer.setPixelRatio(devicePixelRatio);
  renderer.setSize(width,height,false);
  camera.aspect=width/height;
  camera.updateProjectionMatrix();
  epoch++;
}
size();
new ResizeObserver(size).observe(canvas);
const modes=document.querySelectorAll('[data-mode]');
for (const button of modes) button.onclick=()=>{
  editor.cancel();
  mode=button.dataset.mode;
  for (const b of modes) b.setAttribute('aria-pressed',String(b===button));
};
undo.onclick=()=>{ if (editor.canUndo) editor.undo(); };
const label={ready:'就绪',selected:'已选取',preview:'预览中',committed:'已提交',undone:'已撤销',
  unchanged:'无变化',escape:'已取消',blur:'已取消',pointercancel:'已取消',lostpointercapture:'已取消'};
const output=document.querySelector('output'), status=document.querySelector('#state');
function dimensions(p) {
  return p.id.split('/').at(-1)+'  '+[p.meta.widthM,p.meta.height,p.meta.depthM].map(x=>x.toFixed(2)).join(' × ')+' m';
}
let previous='';
function draw() {
  const key=[editor.mesh.geometry.uuid,editor.status,epoch,...camera.position,...camera.quaternion].join('/');
  if (previous===key) return;
  previous=key;
  const info=board.list().map(({part})=>dimensions(editor.preview?.id===part.id?editor.preview:part)).join('　 /　 ');
  const text=(label[editor.status] ?? '已取消')+' · r'+board.revision;
  if (status.textContent!==text) status.textContent=text;
  if (output.textContent!==info) output.textContent=info;
  undo.disabled=!editor.canUndo;
  renderer.render(scene,camera);
}
renderer.setAnimationLoop(draw);
