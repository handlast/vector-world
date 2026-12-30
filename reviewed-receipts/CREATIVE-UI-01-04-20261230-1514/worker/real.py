from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image,ImageChops
import os,json,base64,hashlib,math
root=Path(__file__).parent
shell=str(Path(os.environ.get("VW_WORKSPACE",str(root.parent.parent)))/'ascii-desktop-threejs-evidence/shell')
out={}
def save(): (root/'browser.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=shell+'/chromium',headless=True,env={**os.environ,'LD_LIBRARY_PATH':shell},args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 def begin(file,width,height,touch):
  p=b.new_page(viewport={'width':width,'height':height},device_scale_factor=.45 if touch else .35,has_touch=touch,is_mobile=touch)
  p.set_default_timeout(180000)
  errs=[];ext=[]
  p.on('pageerror',lambda e:(errs.append(str(e)),print(str(e),flush=True)))
  p.on('console',lambda m:errs.append(m.text[:250]) if m.type=='error' and 'favicon' not in m.text else None)
  p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:','blob:')) else (ext.append(r.request.url),r.abort()))
  p.goto((root/file).as_uri(),wait_until='commit')
  print('loading',width,flush=True)
  p.wait_for_function("document.querySelector('#parts')?.length===7")
  p.evaluate("""async()=>{window.m=await import('corner/tools/creative_corner/app.mjs');window.T=await import('corner/web/vendor/three/build/three.module.min.js');
  window.S=()=>({rev:m.board.revision,n:m.board.list().length,history:m.board.historyDepth,selected:m.selected,part:m.board.get(m.selected)?.part,rotation:m.getRotationPreview()});
  window.rects=()=>{let list=[...document.querySelectorAll('#tools button,#menu summary,#advanced summary,#selected-rotation-tools button,.handle,#selection,#touch-actions button,#finish button')];return list.filter(e=>{let r=e.getBoundingClientRect();return r.width&&r.height&&getComputedStyle(e).visibility==='visible'&&!e.closest('[hidden]')}).map(e=>{let r=e.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2,h=document.elementFromPoint(x,y);return{id:e.id||e.textContent.trim().slice(0,24),tag:e.tagName,x:r.x,y:r.y,w:r.width,h:r.height,disabled:!!e.disabled,hit:h?.id||h?.textContent.trim().slice(0,24),hitSelf:e===h||e.contains(h),inBounds:r.x>=-0.01&&r.y>=-0.01&&r.right<=innerWidth+.01&&r.bottom<=innerHeight+.01}})};
  window.snap=()=>{let {renderer,camera,manual,city}=m;city.update(camera,0);camera.updateMatrixWorld();renderer.render(manual.parent,camera);let gl=renderer.getContext();return{data:renderer.domElement.toDataURL(),gl:gl.getError(),links:renderer.info.programs.map(x=>gl.getProgramParameter(x.program,gl.LINK_STATUS)),gpu:gl.getParameter(gl.getExtension('WEBGL_debug_renderer_info').UNMASKED_RENDERER_WEBGL),seed:document.querySelector('#seed').value,look:city.state.preset,cam:camera.position.toArray(),rev:m.board.revision}}; }""")
  return p,errs,ext
 def settle(p):p.evaluate('()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r())))')
 def drag(p,id,dx,dy,touch):
  r=p.locator(id).bounding_box(); x=r['x']+r['width']/2;y=r['y']+r['height']/2
  before=p.evaluate('S()')
  if touch:
   c=p.context.new_cdp_session(p)
   def ev(k,pts): c.send('Input.dispatchTouchEvent',{'type':k,'touchPoints':[{'x':a,'y':bb,'id':1} for a,bb in pts]})
   ev('touchStart',[(x,y)]);ev('touchMove',[(x+dx,y+dy)]);during=p.evaluate('S()');ev('touchEnd',[])
  else:
   p.mouse.move(x,y);p.mouse.down();p.mouse.move(x+dx,y+dy,steps=3);during=p.evaluate('S()');p.mouse.up()
  settle(p);after=p.evaluate('S()')
  return dict(before=before['rev'],during=during['rev'],after=after['rev'],n=after['n'],selected=after['selected'],duringOpen=during['rotation']['open'],afterOpen=after['rotation']['open'],beforeYaw=before['part']['yaw'],afterYaw=after['part']['yaw'])

 def layout(p):
  return p.evaluate("""()=>[...document.querySelectorAll('summary,button,input,select,footer,#tools,#selection,#selected-rotation-tools,#rotation-panel,#touch-actions,#ghost-tools')].filter(e=>e.checkVisibility({visibilityProperty:true})&&e.offsetHeight>0&&e.offsetWidth>0).map(e=>{let r=e.getBoundingClientRect(),h=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return [e.id||e.textContent.trim().slice(0,12),...[r.x,r.y,r.width,r.height].map(Math.round),e.contains(h)?'ok':h?.closest('button,details,div')?.id||h?.tagName||'outside']})""")
 def events(p):
  p.evaluate("""()=>{window.ev=[];for(const t of ['pointerdown','pointermove','pointerup','click','pointercancel','lostpointercapture'])document.addEventListener(t,e=>ev.push({type:t,x:e.clientX,y:e.clientY,id:e.pointerId,target:e.target.closest('button,summary,canvas')?.id||e.target.tagName,buttons:e.buttons,trusted:e.isTrusted,ptr:e.pointerType,open:m.getRotationPreview().open}),true)}""")

 import sys,itertools,traceback
 width=int(sys.argv[1]);height={360:740,430:900,1280:800}[width];touch=width!=1280
 p,e,ex=begin("Corner.html",width,height,touch)
 p.set_default_timeout(180000)
 c=p.context.new_cdp_session(p)
 R=dict(width=width,height=height,errors=e,external=ex,checks=[],states={},rects={},browser=b.version)
 def persist():
  (root/f'real-{width}.json').write_text(json.dumps(R,ensure_ascii=False,indent=1))
 def ok(label,test):
  R['checks'].append([label,bool(test)])
  print(label,bool(test),flush=True);persist()
  assert test,label
 def state(name):
  q=p.evaluate('measureState()');R['states'][name]=q;persist()
  print(name,q['rev'],q['h'],q['sel'],q['yaw'],q['tilt'],q['status'],flush=True)
  return q
 def at(s):
  r=p.locator(s).bounding_box();assert r,s
  return (r['x']+r['width']/2,r['y']+r['height']/2)
 def click(s):
  el=p.locator(s)
  if touch:el.tap()
  else:el.click()
 def rects(k):
  settle(p)
  rows=p.evaluate("""()=>Array.from(document.querySelectorAll('button,input,select,summary')).filter(e=>e.checkVisibility({visibilityProperty:true})&&e.offsetWidth&&e.offsetHeight).map(e=>{
    const r=e.getBoundingClientRect(),h=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);
    return {name:e.id||e.textContent.trim(),x:r.x,y:r.y,w:r.width,h:r.height,hit:e.contains(h),disabled:!!e.disabled}
  })""")
  faults=[r['name'] for r in rows if not r['hit'] or r['w']<44 or r['h']<44 or min(r['x'],r['y'])<0 or r['x']+r['w']>width+.01 or r['y']+r['h']>height+.01]
  for a,d in itertools.combinations(rows,2):
   if all(min(a[x]+a[w],d[x]+d[w])>max(a[x],d[x])+.01 for x,w in [('x','w'),('y','h')]):faults.append([a['name'],d['name']])
  R['rects'][k]=dict(rows=rows,faults=faults)
  print(k,len(rows),faults,flush=True);persist()
  return len(rows)>0 and not faults
 def t(kind,points=[]):
  c.send('Input.dispatchTouchEvent',dict(type='touch'+kind,touchPoints=[dict(x=x,y=y,id=i+1) for i,(x,y) in enumerate(points)]))
 def down(s='#selected-rotate'):
  global pos
  pos=at(s)
  if touch:t('Start',[pos])
  else:p.mouse.move(*pos);p.mouse.down()
 def move(x,y):
  xy=(pos[0]+x,pos[1]+y)
  if touch:t('Move',[xy])
  else:p.mouse.move(*xy)
 def up():
  if touch:t('End')
  else:p.mouse.up()
 def same(a,b):
  return all(a[k]==b[k] for k in ('rev','h','sel','rows','six'))
 def undo(a):
  click('#undo');q=state('undo'+str(len(R['states'])))
  return q['h']==a['h'] and q['six']==a['six'] and q['rows']==a['rows']
 def shot(name):
  p.screenshot(path=root/f'{width}-{name}.png',scale='css',timeout=120000)
 try:
  events(p)
  p.evaluate("""async()=>{
  window.mt=await import('corner/tools/creative_corner/manual_tilt.mjs');
  window.measureState=async()=>{
   const q=S(),g=m.baked.geometry,gl=m.renderer.getContext(),r=q.rotation,deg=r=>Math.round(r*1800/Math.PI)/10;
   const sha=async a=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',a)),x=>x.toString(16).padStart(2,'0')).join('');
   const six=await Promise.all(['position','normal','aUv','aCol','aSem','index'].map(a=>sha(a==='index'?g.index.array:g.attributes[a].array)));
   const part=q.part,f=mt.manualTiltFrame(part);
   return {rev:q.rev,h:q.history,n:q.n,sel:q.selected,rows:await sha(new TextEncoder().encode(JSON.stringify(m.board.list().map(v=>v.part)))),six,
   yaw:deg(part.yaw),tilt:deg(f.angleRad),low:f.lowestY,dims:f.dimensions,camera:m.camera.position.toArray(),
   direct:r.selectedDirect,open:r.open,draft:r.draft,part,look:m.city.state.preset,
   readouts:[...document.querySelectorAll('#selected-rotation-tools output')].map(e=>e.textContent),
   status:document.querySelector('footer').textContent,angle:document.querySelector('#angle-readout').textContent,
   gl:gl.getError(),links:m.renderer.info.programs.map(x=>gl.getProgramParameter(x.program,gl.LINK_STATUS))};
   };
  }""")
  R['device']=p.evaluate("""()=>{let g=m.renderer.getContext();return [g.getParameter(g.getExtension('WEBGL_debug_renderer_info').UNMASKED_RENDERER_WEBGL),innerWidth,innerHeight,devicePixelRatio]}""")
  if not touch:
   for l in ['dusk','night']:
    click('#menu summary');p.locator('#lighting').select_option(l);click('#menu summary');settle(p)
  ok('P01 controls >=44, bounds, center hits, pairwise disjoint',rects('selected'))
  a=state('start')
  down();move(25,0);d=state('yawDraft')
  ok('P02 trusted drag and live degrees',d['direct'] and d['readouts'][0]=='25°' and d['draft'] and '松手' in d['status'])
  ok('N01 preview cannot write',same(a,d))
  up();y=state('yaw')
  ok('P03 one release one yaw edit',y['rev']==a['rev']+1 and y['h']==a['h']+1 and y['yaw']==25 and not y['open'] and y['part']==d['draft'])
  ok('N02 no duplicate creation or selection leak',y['n']==a['n'] and y['sel']==a['sel'])
  ok('N03 camera untouched',a['camera']==y['camera'])
  ok('N04 no intrinsic size drift',a['dims']==y['dims'])
  if os.environ.get("SHOT"):
   try: shot("yaw")
   except Exception as exc:R["screenshotError"]=str(exc)
  if not touch:
   click('#menu summary');ok('JP01 save panel controls',rects('menu'))
   with p.expect_download() as dl:click('#save-work')
   dl.value.save_as(root/'rotation.json')
   z=json.loads((root/'rotation.json').read_text())
   ok('JP02 real saved angle at night',len(z['records'])==7 and z['district']['lighting']=='night' and next(r['part'] for r in z['records'] if r['id']==y['sel'])==y['part'])
   click('#menu summary');ok('JN01 save creates no history',same(y,state('saved')))
  ok('P04 undo yaw restores all six buffers',undo(a))
  a=state('beforeTilt');down('#selected-tilt');move(0,-20);d=state('tiltDraft')
  ok('P05 live tilt angle',d['direct'] and d['readouts'][1]=='20°')
  ok('N05 tilt preview cannot write',same(a,d))
  up();v=state('tilt')
  ok('P06 one tilt',v['rev']==a['rev']+1 and v['h']==a['h']+1 and v['tilt']==20 and v['part']==d['draft'])
  ok('N06 tilt lowest Y invariant',abs(a['low']-v['low'])<1e-7 and v['yaw']==a['yaw'])
  ok('P07 undo tilt',undo(a))
  a=state('baseTap');click('#selected-rotate');r=state('tap')
  ok('N07 tap opens fine edit with no write',r['open'] and not r['direct'] and same(a,r))
  ok('P08 fine control targets',rects('fine'))
  click('#rotate-plus');r=state('plus')
  ok('N08 fine adjustment waits for apply',r['angle']=='15°' and same(a,r))
  click('#rotation-cancel');r=state('cancel')
  ok('N09 fine cancel exact',not r['open'] and same(a,r))
  down();move(-28,0)
  if touch:t('Cancel')
  else:p.keyboard.press('Escape');up()
  r=state('aborted');ok('N10 pointercancel or Escape discards drag',same(a,r) and not r['open'])
  down();move(0,24);up();r=state('wrongAxis');ok('N11 perpendicular drag no edit',same(a,r) and not r['open'])
  down();move(-23,0);move(0,0);up();r=state('return');ok('N12 drag back to origin no history',same(a,r) and not r['open'])

  if not touch:
   x,y0=at('#selected-rotate');p.mouse.click(x,y0,button='right')
   r=state('right');ok('JN02 secondary button ignored',not r['open'] and same(a,r))
   down();move(11,0);p.keyboard.press('Delete')
   ok('JN03 Delete while captured does not remove',same(a,state('deleteHeld')))
   p.keyboard.down('w');settle(p);p.keyboard.up('w')
   r=state('wasdHeld')
   ok('JN04 captured handle owns gesture, no camera drift',r['direct'] and same(a,r) and r['camera']==a['camera'])
   c.send('Input.dispatchMouseEvent',dict(type='mouseReleased',x=pos[0]+34,y=pos[1],button='left',buttons=0,clickCount=1,pointerType='mouse'))
   r=state('fast')
   ok('JP03 release coordinate wins 34 not 11',r['yaw']==34 and r['rev']==a['rev']+1 and r['h']==a['h']+1)
   ok('JP04 fast undo',undo(a))
   a=state('beforeRemove')
   down('#selected-remove');move(0,-70);up()
   ok('JN05 release away from delete cannot remove',same(a,state('miss')))
   click('#selected-remove');r=state('removed')
   ok('JP05 delete once',r['n']==a['n']-1 and r['rev']==a['rev']+1)
   ok('JP06 undo delete',undo(a))
   a=state('beforeSize')
   click('#advanced summary');ok('JP07 advanced controls',rects('advanced'))
   p.locator('#widthM').fill('-1');click('#sizes form:first-child button')
   ok('JN06 invalid dimension no edit',same(a,state('invalid')))
   p.locator('#widthM').fill('2.07');click('#sizes form:first-child button');q=state('newSize')
   ok('JP08 size change',abs(q['dims']['widthM']-2.07)<.0001 and q['rev']==a['rev']+1)
   click('#advanced summary');ok('JP09 undo size',undo(a))
   a=state('beforeDraw');click('#draw-path');ok('JP10 path controls',rects('path'))
   ok('JN07 choose path alone cannot place',same(a,state('path')))
   click('#select-mode');click('#add-post');ok('JN08 choose blueprint alone cannot place',same(a,state('blueprint')))
   click('#select-mode')
  else:
   down();move(24,0);t('Start',[(pos[0]+24,pos[1]),(20,160)]);t('End')
   r=state('multi')
   ok('JN multi-contact abort',same(a,r) and not r['open'])
   click('#menu summary');ok('JP menu',rects('menu'));click('#menu summary')
   click('#advanced summary');ok('JP advanced',rects('advanced'));click('#advanced summary')
   click('#draw-path');ok('JP path',rects('path'));click('#select-mode')
   click('#add-post');ok('JP tools while placing',rects('blueprint'))
   for x,z in [(3,1.1),(3.3,-1.4),(2.7,1.9),(-2.5,2),(-3,-1)]:
    point=p.evaluate('''([x,z])=>{let v=new T.Vector3(x,.18,z).project(m.camera),q=[(1+v.x)*innerWidth/2,(1-v.y)*innerHeight/2];return document.elementFromPoint(...q)===m.renderer.domElement?q:null}''',[x,z])
    if not point:continue
    p.touchscreen.tap(*point)
    if p.evaluate('m.getPlacementPreview()?.valid'):break
   ok('JP actual touch ghost',p.evaluate('m.getPlacementPreview()?.valid') and rects('ghost'))
   ok('JN preview not committed',same(a,state('ghost')))
   ok('JP ghost size handle present',p.locator('#preview-size-x').is_visible())
   if p.locator('#preview-size-x').is_visible():
    click('#preview-size-x');ok('JP ghost sizes',p.evaluate('m.getPlacementSize().panelOpen') and p.locator('#preview-input-widthM').is_visible() and rects('sizePanel'));click('#preview-size-cancel')
   click('#cancel-placement')
   ok('JN cancel ghost no write',same(a,state('cancelGhost')))
  ok('JP real linked WebGL2',all(r['gl']==0 and r['links'] and all(r['links']) for r in R['states'].values()))
  ok('JN no page errors or external requests',not e and not ex)
  R['complete']=True
 except Exception:
  R['exception']=traceback.format_exc();print(R['exception'],flush=True);raise
 finally:
  R['events']=p.evaluate('ev');persist();p.close();b.close()

