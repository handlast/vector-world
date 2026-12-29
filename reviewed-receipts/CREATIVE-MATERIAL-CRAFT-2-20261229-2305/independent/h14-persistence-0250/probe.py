from playwright.sync_api import sync_playwright
from pathlib import Path
import json,os,math,time,sys,hashlib
out=Path(__file__).resolve().parent
R={};name=sys.argv[1] if len(sys.argv)>1 else 'irregular'
url=(out.parent/'vw-craft-root-2305/browser/Corner.html').as_uri()
def persist(): (out/(name+'.json')).write_text(json.dumps(R,ensure_ascii=False,indent=2))
def settle(p): p.evaluate('()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r())))')
def snap(p,k,shot=False):
 d=p.evaluate('snap()');R[k]=d;persist();print(k,d['n'],d['rev'],d['active'],d['gesture'],d['status'],flush=True)
 if shot:p.screenshot(path=str(out/(name+'-'+k+'.png')),timeout=60000)
 return d
def same(a,b):
 for k in ('n','rev','rows','buffers'):assert a[k]==b[k],k
with sync_playwright() as pw:
 try:
  shell=os.environ['CHROMIUM_SHELL']
  b=pw.chromium.launch(executable_path=shell+'/chromium',env={**os.environ,'LD_LIBRARY_PATH':shell},headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
  p=b.new_page(viewport={'width':1280,'height':800},device_scale_factor=.4,has_touch=True)
  p.set_default_timeout(30000);R.update(errors=[],external=[],browser=b.version,url=url)
  p.on('pageerror',lambda e:R['errors'].append(str(e)));p.on('console',lambda m:R['errors'].append(m.text) if m.type=='error' and 'favicon' not in m.text else None)
  p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:','blob:')) else (R['external'].append(r.request.url),r.abort()))
  p.goto(url,wait_until='commit',timeout=180000);p.wait_for_function("document.querySelector('#parts')?.length===7",timeout=180000)
  p.evaluate("""async()=>{window.m=await import('corner/tools/creative_corner/app.mjs');window.T=await import('corner/web/vendor/three/build/three.module.min.js');window.canvas=m.renderer.domElement;
  window.pt=([x,z,y=.18])=>{let q=new T.Vector3(x,y,z).project(m.camera),px=(q.x+1)*innerWidth/2,py=(1-q.y)*innerHeight/2,el=document.elementFromPoint(px,py);let ray=new T.Raycaster();ray.setFromCamera({x:q.x,y:q.y},m.camera);let h=ray.intersectObjects([m.manual,m.platform,...m.city.blockBatches.map(b=>b.mesh)],false)[0];return {screen:[px,py],hit:h?.object===m.platform?'platform':h?.object===m.manual?'manual':'other',target:el?.tagName};};
  const hash=a=>{let h=2166136261;for(const x of new Uint8Array(a.buffer,a.byteOffset,a.byteLength))h=Math.imul(h^x,16777619);return(h>>>0).toString(16)};
  const geo=g=>g?.index?[...['position','normal','aCol','aUv','aSem'].map(k=>g.attributes[k]?hash(g.attributes[k].array):null),hash(g.index.array)]:null;
  window.renderFrames=[];window.inputs=[];const original=m.renderer.render.bind(m.renderer);
  for(const type of ['pointerdown','pointermove','pointerup','keydown','keyup'])window.addEventListener(type,e=>{inputs.push({type,t:performance.now(),buttons:e.buttons,x:e.clientX,y:e.clientY,key:e.code,rev:m.board.revision});},true);
  m.renderer.render=(...args)=>{const s=performance.now();original(...args);const g=m.getGesturePreview();if(g.active)renderFrames.push({t:performance.now(),cpuMs:performance.now()-s,n:g.newChildren,visible:m.placementGhost.visible,triangles:m.placementGhost.geometry.index?.count/3,rev:m.board.revision});};
  window.snap=()=>{let g=m.placementGhost,gl=m.renderer.getContext(),dbg=gl.getExtension('WEBGL_debug_renderer_info');return {n:m.board.list().length,rev:m.board.revision,rows:m.board.list().map(r=>[r.id,r.version,r.part.meta]),buffers:geo(m.baked.geometry),gesture:m.getGesturePreview(),active:document.querySelector('#draw-path').getAttribute('aria-pressed'),status:document.querySelector('footer').textContent,camera:m.camera.position.toArray(),target:m.getCameraTarget(),ghostTris:g.visible?g.geometry.index?.count/3:null,gl:gl.getError(),gpu:dbg?gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL):null,renderFrames:renderFrames.slice(-60),inputs:inputs.slice(-100)}};
  }""")
  # Read actual controls and storage, do not touch storage or invoke internal mutations.
  def extra():
   return p.evaluate("""()=>({seed:document.querySelector('#seed').value,storage:Object.keys(localStorage),buttons:[...document.querySelectorAll('button')].map(b=>[b.id,b.textContent.trim(),b.title]).filter(b=>/保存|载入|恢复|导出|save|restore|load/i.test(b.join(' ')))})""")
  R['initialExtra']=extra(); init=snap(p,'initial')
  p.mouse.move(1120,470);p.mouse.wheel(0,920);settle(p);p.locator('#draw-path').click();settle(p)
  def wp(s,d=2.55):
   r=math.hypot(5.2,6.45);return [(6.45*s+5.2*d)/r,(-5.2*s+6.45*d)/r]
  pts=[p.evaluate('q=>pt(q)',wp(s)) for s in range(-3,0)];R['points']=pts
  cand=[q['screen'] for q in pts if q['hit']=='platform' and q['target']=='CANVAS'];assert len(cand)==3,pts
  p.mouse.move(*cand[0]);p.mouse.down();p.mouse.move(*cand[2],steps=7);settle(p);held=snap(p,'held');assert held['gesture']['active'] and held['gesture']['visible']
  p.mouse.up();settle(p);edited=snap(p,'edited');assert edited['n']>init['n'] and edited['rev']==init['rev']+1
  p.keyboard.press('Escape');p.locator('#menu summary').click();p.locator('#seed').fill('17');p.locator('#district button').click();settle(p)
  before=snap(p,'beforeReload');R['beforeExtra']=extra();assert before['buffers']==edited['buffers'] and R['beforeExtra']['seed']=='17'
  p.reload(wait_until='commit',timeout=180000);p.wait_for_function("document.querySelector('#parts')?.length===7",timeout=180000)
  p.evaluate("""async()=>{window.m=await import('corner/tools/creative_corner/app.mjs');window.snap=()=>{const g=m.baked.geometry;const hash=a=>{let h=2166136261;for(const x of new Uint8Array(a.buffer,a.byteOffset,a.byteLength))h=Math.imul(h^x,16777619);return(h>>>0).toString(16)};return {n:m.board.list().length,rev:m.board.revision,rows:m.board.list().map(r=>[r.id,r.version,r.part.meta]),buffers:[...['position','normal','aCol','aUv','aSem'].map(k=>hash(g.attributes[k].array)),hash(g.index.array)],active:document.querySelector('#draw-path').getAttribute('aria-pressed'),gesture:m.getGesturePreview(),status:document.querySelector('footer').textContent,gl:m.renderer.getContext().getError()}}}""")
  after=snap(p,'afterReload');R['afterExtra']=extra();R['restoresInitial']=all(after[k]==init[k] for k in ('rows','buffers','n','rev'));R['preservesEdited']=all(after[k]==before[k] for k in ('rows','buffers','n','rev'))
  assert R['restoresInitial'] and not R['preservesEdited'] and R['afterExtra']['seed']=='11';assert not R['errors'] and not R['external'] and after['gl']==0;R['complete']=True
 finally:persist()
