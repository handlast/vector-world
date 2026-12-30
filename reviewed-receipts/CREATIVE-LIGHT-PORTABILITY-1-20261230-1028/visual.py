from playwright.sync_api import sync_playwright
from pathlib import Path
import json,os,sys,hashlib,base64
import numpy as np
from PIL import Image
out=Path(__file__).resolve().parent
name=sys.argv[1]
dst=out/name
dst.mkdir(exist_ok=True)
url=(out/sys.argv[2]).resolve().as_uri()
R={'htmlSHA256':hashlib.sha256((out/sys.argv[2]).read_bytes()).hexdigest(),'url':url,'errors':[],'external':[],'shots':{},'glass':{}}
def persist(): (dst/'result.json').write_text(json.dumps(R,ensure_ascii=False,indent=2))
def light(k):
 p.locator('#lighting').select_option(k,timeout=90000)
 assert p.evaluate("m.city.state.preset")==k
def shot(key,view='row',glass=True,mode='cel_crisp',proc=True,spec=True):
 r=p.evaluate("""({view,glass,mode,proc,spec})=>{
  const {city,camera,renderer,manual,glassGroup,board,creativeGlass}=m;
  const scene=manual.parent;
  for(const o of scene.children) if(o.type==='Box3Helper'||o.isBox3Helper)o.visible=false;
  const [pos,look,fov]=views[view];camera.position.set(...pos);camera.lookAt(...look);camera.fov=fov;camera.updateProjectionMatrix();camera.updateMatrixWorld();
  city.setCelMode(mode);city.setCelAblation({procTex:proc,macroBands:spec});city.update(camera,0);
  window.order=[];
  for(const o of glassGroup.children) o.onBeforeRender=()=>order.push([o.name,o.position.clone().applyMatrix4(camera.matrixWorldInverse).z]);
  glassGroup.visible=glass;renderer.render(scene,camera);
  const data=renderer.domElement.toDataURL('image/png');glassGroup.visible=true;
  const gl=renderer.getContext(),dbg=gl.getExtension('WEBGL_debug_renderer_info');
  const compiled=renderer.info.programs.map(({program})=>gl.getAttachedShaders(program).map(shader=>{
   const src=gl.getShaderSource(shader);
   const lines=src.split(String.fromCharCode(10)).filter(line=>['float ground=uSharedSky','float baseGrime=','float gr=','float stud=','float star=step(.995'].some(key=>line.includes(key)));
   return {stage:gl.getShaderParameter(shader,gl.SHADER_TYPE),ok:gl.getShaderParameter(shader,gl.COMPILE_STATUS),lines}
  }));
  return {data,compiled,sharedSky:city.uniforms.uSharedSky.value,order,view,pos,look,fov,mode,proc,spec,preset:city.state.preset,night:city.uniforms.uNight.value,fc:city.uniforms.uFc.value.w,abl:city.uniforms.uAblate.value.toArray(),tex:city.uniforms.uProcTex.value,rev:board.revision,n:board.list().length,gl:gl.getError(),gpu:dbg?gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL):null,links:renderer.info.programs.map(q=>gl.getProgramParameter(q.program,gl.LINK_STATUS)),shared:glassGroup.children.every(o=>o.material===creativeGlass),transparent:creativeGlass.transparent,depthWrite:creativeGlass.depthWrite}
 }""",dict(view=view,glass=glass,mode=mode,proc=proc,spec=spec))
 data=base64.b64decode(r.pop('data').split(',')[1]);f=dst/(key+'.png');f.write_bytes(data)
 r['sha256']=hashlib.sha256(data).hexdigest()
 R['shots'][key]=r;persist();print(key,r['gl'],r['order'],r['sha256'][:8],flush=True)
 assert all(len(pair)==2 and all(q['ok'] for q in pair) for pair in r['compiled'])
 assert r['gl']==0 and r['links'] and all(r['links']) and r['shared'] and r['transparent'] and not r['depthWrite']
 return np.asarray(Image.open(f).convert('RGB'),dtype=np.int16)
def diff(a,b):return np.abs(a-b).max(axis=2)
with sync_playwright() as pw:
 try:
  shell='/workspace/scratch/47c84ac6d5b2/ascii-desktop-threejs-evidence/shell'
  b=pw.chromium.launch(executable_path=shell+'/chromium',env={**os.environ,'LD_LIBRARY_PATH':shell},headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
  p=b.new_page(viewport={'width':1280,'height':800},device_scale_factor=.425)
  p.set_default_timeout(120000);R.update(browser=b.version)
  p.on('pageerror',lambda e:R['errors'].append(str(e)[:1200]));p.on('console',lambda m:R['errors'].append(m.text[:1800]) if m.type=='error' and 'favicon' not in m.text else None)
  p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:','blob:')) else (R['external'].append(r.request.url),r.abort()))
  p.goto(url,wait_until='commit',timeout=180000);p.wait_for_function("document.querySelector('#parts')?.length===7",timeout=180000)
  R['initial']=p.evaluate("""async()=>{window.m=await import('corner/tools/creative_corner/app.mjs');
   window.views={street:[[5.2,4.15,6.45],[0,1.25,0],52],row:[[1.34,2.55,9.65],[0,1.03,3.38],42],detail:[[-.38,2.02,5.95],[-2.05,1.03,3.38],47]};
   return [m.city.state.celMode,m.board.revision,m.board.list().length,m.renderer.getContext() instanceof WebGL2RenderingContext]}""")
  print('loaded',R['initial'],flush=True);persist()
  assert R['initial']==['cel_crisp',7,7,True]
  p.locator('#menu summary').click()
  for n,k in [('day','day'),('dusk','dusk'),('night','night'),('clear','neutral_clear_day'),('warm','warm_oblique_dusk')]:
   light(k);shot('street-'+n,'street')
  R['fixture']=p.evaluate("""()=>{
   const {board}=m;
   const specs=['wood','tile','concrete','metal','glass','glass'].map((role,i)=>({
    id:'corner/sample'+i,origin:[(Math.min(i,4)-2)*1.40,i===5?2.96:3.4],widthM:1.30,height:1.75,depthM:i>=4?.045:.24,baseY:.18,role,color:0xb08b68,yawRad:-.16,
    construction:['slats','runningBond','precast','solid','solid','solid'][i]}));
   board.previewCreateBatch(specs,{expectedRevision:board.revision,expectedHead:board.historyHead}).commit();
   m.setMaterialRealismLegacy(true);m.setMaterialRealismLegacy(false);
   return {specs,diag:m.getMaterialRealismDiagnostics(),children:m.baked.children.length,rev:board.revision}
  }""")
  print('fixture',R['fixture']['children']);persist()
  for n,k in [('day','day'),('dusk','dusk'),('night','night')]:
   light(k);shot('row-'+n)
  lines=sorted(set(line for r in R['shots'].values() for pair in r['compiled'] for q in pair for line in q['lines']))
  R['compiledLines']=lines
  assert len(lines)>=5,lines
  assert all(d['fc']==2 and d['rev']==(7 if d['view']=='street' else 8) for d in R['shots'].values())
  assert not R['errors'] and not R['external']
  R['complete']=True
 finally:persist()
