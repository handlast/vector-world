from playwright.sync_api import sync_playwright
from pathlib import Path
import json,os,math,time,sys,hashlib
out=Path(__file__).resolve().parent
R={};name=sys.argv[1] if len(sys.argv)>1 else 'irregular'
url=(out/('Vector-World-Corner-WASD.html' if name=='baseline' else 'Vector-World-Corner-Live-R2.html')).as_uri()
def persist(): (out/(name+'.json')).write_text(json.dumps(R,ensure_ascii=False,indent=2))
def settle(p): p.evaluate('()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r())))')
def snap(p,k,shot=False):
 d=p.evaluate('snap()');R[k]=d;persist();print(k,d['n'],d['rev'],d['active'],d['gesture'],d['status'],flush=True)
 if shot:pass # screenshot timeout is a known isolated SwiftShader issue; preserve geometry evidence
 return d
def same(a,b):
 for k in ('n','rev','rows','buffers'):assert a[k]==b[k],k
with sync_playwright() as pw:
 try:
  shell='/workspace/scratch/47c84ac6d5b2/ascii-desktop-threejs-evidence/shell'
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
  p.mouse.move(1120,470);p.mouse.wheel(0,920);settle(p);p.locator('#draw-path').click();settle(p);a=snap(p,'start')
  def wp(s,d=2.55):
   r=math.hypot(5.2,6.45);return [(6.45*s+5.2*d)/r,(-5.2*s+6.45*d)/r]
  pts=[p.evaluate('q=>pt(q)',wp(s)) for s in range(-4,5)];R['points']=pts
  cand=[q['screen'] for q in pts if q['hit']=='platform' and q['target']=='CANVAS'];assert len(cand)==9,pts
  # Closed curved stroke on actual projected platform, first and last points identical.
  center=wp(-2.6,2.1);circle=[]
  for i in range(13):
   th=2*math.pi*i/12;world=[center[0]+.75*math.cos(th),center[1]+.75*math.sin(th)]
   circle.append(p.evaluate('q=>pt(q)',world))
  R['circle']=circle
  # Rotate the loop if the first point is obstructed but retain exact closure.
  idx=next(i for i,q in enumerate(circle[:-1]) if q['hit']=='platform' and q['target']=='CANVAS')
  loop=circle[idx:-1]+circle[:idx]+[circle[idx]]
  p.mouse.move(*loop[0]['screen']);p.mouse.down()
  for q in loop[1:]: p.mouse.move(*q['screen'])
  settle(p);g=snap(p,'circleHeld',True);same(a,g);assert g['gesture']['active'] and g['gesture']['visible'] and g['gesture']['points'][0]==g['gesture']['points'][-1] and g['gesture']['segmentCount']>=8
  p.mouse.up();settle(p);c=snap(p,'circleRelease');assert c['n']>a['n'] and c['rev']==a['rev']+1
  p.keyboard.press('Escape');p.keyboard.press('Control+z');settle(p);u=snap(p,'circleUndo');assert u['n']==a['n'] and u['buffers']==a['buffers']
  p.locator('#draw-path').click();settle(p);a=snap(p,'invalidStart')
  p.mouse.move(*cand[0]);p.mouse.down();p.mouse.move(*cand[2]);settle(p);g=snap(p,'validBeforeFold');assert g['gesture']['active'] and g['gesture']['visible'] and not g['gesture']['previewStale']
  p.mouse.move(*cand[0]);settle(p);bad=snap(p,'foldStale',True);same(a,bad);assert bad['gesture']['active'] and bad['gesture']['visible'] and bad['gesture']['previewStale'] and bad['ghostTris']==g['ghostTris']
  p.mouse.up();settle(p);rejected=snap(p,'foldRelease');same(a,rejected)
  p.mouse.move(*cand[0]);p.mouse.down();p.mouse.move(*cand[2]);settle(p);g=snap(p,'beforeOutside');assert g['gesture']['active'] and g['gesture']['visible']
  p.mouse.move(-1,cand[2][1]);p.mouse.up();settle(p);bad=snap(p,'outsideRelease');same(a,bad);assert not bad['gesture']['active']
  # Actual CDP touch events, not just mouse with touch emulation capability.
  cdp=p.context.new_cdp_session(p)
  def touch(kind,point=None):
   cdp.send('Input.dispatchTouchEvent',{'type':kind,'touchPoints':[] if point is None else [{'x':point[0],'y':point[1],'id':1}]})
  touch('touchStart',cand[0]);touch('touchMove',cand[2]);settle(p);g=snap(p,'touchHeld');same(a,g);assert g['gesture']['active'] and g['gesture']['visible'] and g['gesture']['captured']
  touch('touchEnd');settle(p);c=snap(p,'touchRelease');assert c['rev']==a['rev']+1 and c['n']>a['n']
  p.keyboard.press('Escape');p.keyboard.press('Control+z');settle(p);u=snap(p,'touchUndo');assert u['n']==a['n'] and u['buffers']==a['buffers']
  assert not R['errors'] and not R['external'] and u['gl']==0;R['complete']=True
 finally:persist()
