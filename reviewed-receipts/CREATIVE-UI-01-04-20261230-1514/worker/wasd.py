from playwright.sync_api import sync_playwright
from pathlib import Path
import json,os,math,time,sys,hashlib
out=Path(__file__).resolve().parent
R={};name=sys.argv[1] if len(sys.argv)>1 else 'ui'
url=(out/('Vector-World-Corner-WASD.html' if name=='baseline' else 'Corner.html')).as_uri()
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
  shell='/workspace/scratch/47c84ac6d5b2/ascii-desktop-threejs-evidence/shell'
  b=pw.chromium.launch(executable_path=shell+'/chromium',env={**os.environ,'LD_LIBRARY_PATH':shell},headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
  p=b.new_page(viewport={'width':1280,'height':800},device_scale_factor=.4,has_touch=True)
  p.set_default_timeout(90000);R.update(errors=[],external=[],browser=b.version,url=url)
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
  p.locator('#advanced summary').click()
  sel=p.locator('#surface-finish-select')
  R['catalog']=sel.evaluate('e=>Array.from(e.options,q=>[q.value,q.textContent])')
  R['finish']=[]
  for k in ['natural_grain','planed_varnish','planed','natural_grain']:
   sel.select_option(k)
   v=p.evaluate("""()=>{let g=m.baked.geometry,faces=[];
    for(let f=0;f<g.index.count/3;f+=2)if(m.baked.memberAt({faceIndex:f})===m.selected)faces.push(g.attributes.aSem.getW(g.index.getX(f*3)));
    return {faces,rev:m.board.revision,part:m.selected,gl:m.renderer.getContext().getError(),meta:m.board.get(m.selected).part.meta,hash:snap().buffers}}""")
   R['finish'].append(v);persist();print(k,v['faces'],v['rev'],flush=True)
  assert R['finish'][0]['hash']==R['finish'][-1]['hash']
  for state,idx in zip(R['finish'],[0,1,2,0]):
   assert len(state['faces'])==6 and all((x>>1)&15==idx for x in state['faces']) and sum(bool(x&64) for x in state['faces'])==2
  p.locator('#advanced summary').click()
  p.locator('#move-selected').click()
  a=snap(p,'startMove')
  start=p.evaluate("""()=>{
   for(let y=330;y<=660;y+=6)for(let x=490;x<=850;x+=10){
    if(document.elementFromPoint(x,y)!==canvas)continue;
    const ray=new T.Raycaster();ray.setFromCamera({x:2*x/innerWidth-1,y:1-2*y/innerHeight},m.camera);
    const h=ray.intersectObjects([m.manual,m.platform,...m.city.blockBatches.map(b=>b.mesh)],false)[0];
    if(h?.object!==m.manual||m.baked.memberAt(h)!==m.selected||document.elementFromPoint(x+65,y+12)!==canvas)continue;
    const end=[x+65,y+12],plane=new T.Plane(new T.Vector3(0,1,0),-h.point.y);
    ray.setFromCamera({x:2*end[0]/innerWidth-1,y:1-2*end[1]/innerHeight},m.camera);
    let q=ray.ray.intersectPlane(plane,new T.Vector3()).sub(h.point),initial=m.board.get(m.selected).part.origin;
    return {x,y,end,initial,expected:[initial[0]+q.x,initial[1]+q.z]}
   }}""")
  R['moveRay']=start;persist();assert start
  x,y=start['x'],start['y']
  p.mouse.move(x,y);p.mouse.down();p.mouse.move(x+21,y+4)
  cdp=p.context.new_cdp_session(p)
  cdp.send('Input.dispatchMouseEvent',{'type':'mouseReleased','x':start['end'][0],'y':start['end'][1],'button':'left','buttons':0,'clickCount':1,'pointerType':'mouse'})
  settle(p);z=snap(p,'release')
  R['actual']=p.evaluate('m.board.get(m.selected).part.origin');R['finalErrorM']=math.dist(R['actual'],start['expected']);persist()
  assert z['rev']==a['rev']+1 and R['finalErrorM']<1e-5,R['finalErrorM']
  p.keyboard.press('Control+z');settle(p);u=snap(p,'undo');assert u['buffers']==a['buffers']
  p.mouse.move(1120,470);p.mouse.wheel(0,920);settle(p);p.locator('#draw-path').click();settle(p)
  r=math.hypot(5.2,6.45)
  pts=[p.evaluate('q=>pt(q)',[(6.45*s+5.2*2.55)/r,(-5.2*s+6.45*2.55)/r]) for s in range(-4,5)]
  cand=[q['screen'] for q in pts if q['hit']=='platform' and q['target']=='CANVAS'];assert len(cand)>=3
  p.mouse.move(*cand[0]);p.mouse.down();p.mouse.move(*cand[2]);settle(p);u=snap(p,'panStart')
  p.keyboard.down('w');settle(p);p.keyboard.up('w');settle(p);v=snap(p,'panEnd')
  assert math.dist(u['camera'],v['camera'])>.01 and v['gesture']['active'] and v['gesture']['visible'];same(u,v)
  p.mouse.up();settle(p);last=snap(p,'panRelease')
  assert last['rev']==v['rev']+1 and last['n']>v['n']
  p.keyboard.press('Escape');p.keyboard.press('Control+z');settle(p);rest=snap(p,'panUndo');assert rest['buffers']==v['buffers']
  assert not R['errors'] and not R['external'] and rest['gl']==0;R['complete']=True
 finally:persist()
