# Independent evidence reproduction: set VW_CANDIDATE_CHECKOUT, VW_THREE_HOOK,
# VW_CHROME, VW_CANDIDATE_HTML as applicable. Environment paths normalized.
python3 - <<'PY'
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=__import__('os').environ['VW_CHROME'],headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking','--no-sandbox'])
  p=b.new_page(viewport={'width':1280,'height':800})
  error=[]
  p.on('pageerror',lambda e:error.append(str(e)))
  p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:','blob:')) else r.abort())
  p.goto(Path(__import__('os').environ['VW_CANDIDATE_HTML']).as_uri());p.wait_for_function("document.querySelector('#parts').length===7")
  data=p.evaluate("""async()=>{
    const m=await import('corner/tools/creative_corner/app.mjs'),T=await import('corner/web/vendor/three/build/three.module.min.js');
    const {ManualPartTransactionPort:P}=await import('corner/research/vw_636/manualPartTransaction.mjs');
    const {bakeCreativeParts:bake}=await import('corner/tools/creative_corner/creative_material_consumer.mjs');
    const {syncGlassPaneGroup}=await import('corner/tools/creative_corner/glass_sort.mjs');
    const r=m.renderer,g=r.getContext(),u=m.creativeGlass.uniforms;let choose=(x,z)=>new T.Vector3(x,1,z);
    const scene=new T.Scene();scene.background=new T.Color(0x808080);
    const group=new T.Group();scene.add(group);
    const cam=new T.OrthographicCamera(-2.3,2.3,1.7,-1.7,.05,30);
    const w=320,h=240,rt=new T.WebGLRenderTarget(w,h),oldRT=r.getRenderTarget();
    function mk(defs){const q=new P('sol');for(let [id,x,z,yaw,color,finish] of defs)q.create({id:'sol/'+id,role:'glass',color,widthM:4,height:2,depthM:.125,origin:[x,z],yawRad:yaw,construction:'solid',surfaceFinish:finish});return bake(q.list().map(x=>x.part));}
    function view(x,z){cam.position.copy(choose(x,z));cam.lookAt(0,1,0);cam.updateMatrixWorld();u.uCam.value.copy(cam.position);}
    function pass(defs, forced=false){const q=mk(defs);const e=syncGlassPaneGroup(group,q,m.creativeGlass);let centers=group.children.map(i=>({id:i.userData.childId,p:i.position.toArray(),viewZ:i.position.clone().project(cam).z}));let order=[];for(let x of group.children){x.onBeforeRender=()=>order.push(x.userData.childId);if(forced)x.renderOrder=x.userData.childId==='sol/cold'?1:0;}r.setRenderTarget(rt);r.render(scene,cam);const pix=new Uint8Array(w*h*4);r.readRenderTargetPixels(rt,0,0,w,h,pix);q.geometry.dispose();return {pix,e,centers,order};}
    const hot=0xff1b05,cold=0x0557ec;
    const pair=[['hot',-.5,.5,Math.PI/2,hot,'tinted_solar'],['cold',.5,-.5,Math.PI/2,cold,'clear_arch']];
    const control=[['hot',0,-.7,0,hot,'tinted_solar'],['cold',0,.7,0,cold,'clear_arch']];
    function diff(a,b){let changed=0,max=0,mean=0;for(let i=0;i<a.pix.length;i+=4){let v=Math.max(...[0,1,2].map(k=>Math.abs(a.pix[i+k]-b.pix[i+k])));if(v)changed++;max=Math.max(max,v);mean+=v;}return{changed,max,mean:mean/(w*h)}}
    view(5,5);const A=pass(pair),B=pass(pair.slice().reverse()),A2=pass(pair),ref=pass(pair,true);
    view(0,6);const C=pass(control),D=pass(control.slice().reverse());
    const out={renderer:g.getParameter(g.getExtension('WEBGL_debug_renderer_info').UNMASKED_RENDERER_WEBGL),pair:{A:A.centers,B:B.centers,stats:A.e,pixelOrderEffect:diff(A,B),rebuildABA:diff(A,A2),againstPerRayCorrect:A.order[0]==='sol/hot'?diff(B,ref):diff(A,ref),AOrder:A.order,BOrder:B.order,referenceOrder:ref.order},straightControl:{stats:C.e,effect:diff(C,D),orders:[C.order,D.order]},gl:g.getError()};
    r.setRenderTarget(oldRT);syncGlassPaneGroup(group,null,m.creativeGlass);rt.dispose();u.uCam.value.copy(m.camera.position);
    return out;
  }""")
  data['pageErrors']=error
  print(json.dumps(data,indent=2))
  b.close()
PY
