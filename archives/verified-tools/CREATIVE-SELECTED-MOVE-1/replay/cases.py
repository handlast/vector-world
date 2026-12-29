from pathlib import Path
from playwright.sync_api import sync_playwright
import json,hashlib,base64,io
from PIL import Image
import os,sys
exe=os.environ['CHROME']
html,stage=sys.argv[1:]
def log(k,v):print(k,json.dumps(v,ensure_ascii=False),flush=True)
def page(b,size):
 p=b.new_page(viewport={'width':size[0],'height':size[1]},has_touch=True,is_mobile=True,device_scale_factor=.5)
 p.set_default_timeout(90000);err=[];net=[]
 p.on('pageerror',lambda e:err.append(str(e)));p.on('request',lambda r:net.append(r.url) if not r.url.startswith(('file:','data:')) else None);p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:')) else r.abort())
 p.goto(Path(html).resolve().as_uri());p.wait_for_function("document.querySelector('#parts').length===7")
 p.evaluate("""async()=>{window.m=await import('corner/tools/creative_corner/app.mjs');window.T=await import('corner/web/vendor/three/build/three.module.min.js');
 window.trace=[];window.starts=[];window.frames=[];window.heads=new Map();
 for(const name of ['pointerdown','pointerup','pointercancel','gotpointercapture','lostpointercapture','click','keydown','keyup'])window.addEventListener(name,e=>trace.push({name,id:e.pointerId,kind:e.pointerType,trusted:e.isTrusted,button:e.button,key:e.key,repeat:e.repeat,detail:e.detail,x:e.clientX,y:e.clientY,target:e.target.closest?.('button')?.id||e.target.tagName,hit:document.elementFromPoint(e.clientX??-1,e.clientY??-1)?.closest?.('button')?.id||null}),true);
 const start=OscillatorNode.prototype.start;OscillatorNode.prototype.start=function(...a){let r=start.apply(this,a);starts.push({rev:m.board.revision,state:this.context.state,type:this.type});return r};
 const render=m.renderer.render;m.renderer.render=function(...a){const f=m.getAppearanceFeedback();if(f.active)frames.push([m.board.revision,f.id,f.progress]);return render.apply(this,a)};
 window.state=()=>{let f=m.getAppearanceFeedback(),v=m.getPlacementPreview(),h=m.board.historyHead,r=m.getRotationPreview();if(!heads.has(h))heads.set(h,heads.size);return {revision:m.board.revision,parts:m.board.list().length,depth:m.board.historyDepth,head:heads.get(h),plays:f.audioPlays,starts:starts.length,frames:frames.length,active:f.active,valid:v?.valid??null,ghost:m.placementGhost.visible,preview:v?.part??null,rotation:r,gl:m.renderer.getContext().getError(),audio:f.audioState}};
 window.hash=async a=>[...new Uint8Array(await crypto.subtle.digest('SHA-256',a))].map(v=>v.toString(16).padStart(2,'0')).join('');
 window.geo=async g=>Promise.all([...['position','normal','aCol','aUv','aSem'].map(k=>hash(g.attributes[k].array)),hash(g.index.array)]);
 window.snap=async()=>({board:m.board.list(),manual:await geo(m.baked.geometry),revision:m.board.revision,depth:m.board.historyDepth,selected:m.selected,cam:m.camera.matrixWorld.toArray(),city:await Promise.all(m.city.blockBatches.map(b=>geo(b.mesh.geometry)))});
 window.points=()=>{let a=[];for(let x of [3.2,-3.2,2.6,-2.6,0,1.8,-1.8])for(let z of [0,1.8,2.4,2.8,3.2,-2.2]){let v=new T.Vector3(x,.18,z).project(m.camera),xy=[(v.x+1)*innerWidth/2,(1-v.y)*innerHeight/2];if(document.elementFromPoint(...xy)?.tagName==='CANVAS')a.push(xy)}return a};}""")
 return p,err,net
def center(p,id):
 r=p.locator(id).bounding_box();return [r['x']+r['width']/2,r['y']+r['height']/2]
def touch(d,k,pts=[]):
 d.send('Input.dispatchTouchEvent',dict(type='touch'+k,touchPoints=[dict(x=x,y=y,radiusX=2,radiusY=2,id=i+1) for i,(x,y) in enumerate(pts)]))
def aim(p):
 if p.locator('#add').get_attribute('aria-pressed')!='true':p.tap('#add')
 for xy in p.evaluate('points()'):
  p.touchscreen.tap(*xy)
  if p.evaluate('m.getPlacementPreview()?.valid && !document.getElementById("confirm-placement").disabled'):return xy
 raise AssertionError(p.evaluate('state()'))
def run(b,size):
 p,err,net=page(b,size)
 js=p.evaluate
 d=p.context.new_cdp_session(p)
 js("""()=>{window.ctrl=document.querySelector('#cancel-placement');window.blurs=0;
 window.addEventListener('blur',e=>{if(e.isTrusted)blurs++});
 window.addEventListener('keydown',e=>trace.push({name:'default',trusted:e.isTrusted,key:e.key,repeat:e.repeat,prevented:e.defaultPrevented}));
 window.mark=()=>({ ...state(),mode:document.querySelector('#add').getAttribute('aria-pressed'),shown:!!ctrl.getClientRects().length,blurs,footer:document.querySelector('footer').textContent})}""")
 def begin():
  a=js('trace=[];mark()')
  assert a['valid'] and a['ghost'] and a['mode']=='true' and a['shown'],a
  return a
 def done(tag,a,result='keep',expected=None):
  p.wait_for_timeout(100)
  x,events=js('[mark(),trace]')
  log(tag,{'size':size,'expected':result,'post':x,'events':events})
  assert not err and not net and events and all(e['trusted'] for e in events),(tag,err,net)
  for t in ('revision','parts','depth','head','plays','starts','frames','active','gl'):
   assert a[t]==x[t],(tag,t)
  assert x['revision']==x['depth']==x['parts']==7 and x['starts']==x['frames']==x['plays']==x['gl']==0
  if result in ('keep','camera','switch'):
   assert x['ghost'] and x['valid'] and x['shown'] and x['mode']=='true',tag
   assert x['preview']==(expected or a['preview']),tag
   if result!='camera':assert a['rotation']==x['rotation'],tag
  else:
   assert not x['ghost'] and not x['valid'] and not x['shown'] and x['mode']=='false',tag
   if result=='blur':assert x['blurs']==a['blurs']+1 and x['footer']!='已取消'
   else:assert x['footer']=='已取消',x['footer']
  return events
 def start(*points):touch(d,'Start',points)
 def move(point):touch(d,'Move',[point])
 def end():touch(d,'End')
 def mode():return js('m.getRotationPreview().cameraMode')
 def clicks(t):return [e for e in t if e['name']=='click']
 def edges():
  r=p.locator('#cancel-placement').bounding_box();x,y=center(p,'#cancel-placement')
  return [([x+i*(r['width']/2-2),y+j*(r['height']/2-2)],[x+i*(r['width']/2+2),y+j*(r['height']/2+2)]) for i,j in ((0,-1),(-1,0),(1,0),(0,1))]
 def edge(i):
  inside,outside=edges()[i]
  a=begin();start(inside);move(outside);end()
  tr=done('slip'+str(i),a,'keep' if stage=='B' else 'cancel')
  assert any(e['name']=='pointerdown' and e['target']==e['hit']=='cancel-placement' for e in tr)
  assert any(e['name']=='pointerup' and e['target']=='cancel-placement' and e['hit']!='cancel-placement' for e in tr)
  assert any(e['target']=='cancel-placement' and e['kind']=='touch' for e in clicks(tr))
 aim(p);edge(0)
 if stage!='B':aim(p)
 cam=p.locator('#camera-tool');cam.focus();a=begin()
 sequence=[mode()]
 for _ in range(3):p.keyboard.down('Enter');sequence.append(mode())
 p.keyboard.up('Enter')
 t=done('held-enter',a,'camera');log('states',sequence)
 assert sequence==([False,True,True,True] if stage=='B' else [False,True,False,True])
 assert [e['repeat'] for e in t if e['name']=='keydown']==[False,True,True]
 assert [e['prevented'] for e in t if e['name']=='default']==([False,True,True] if stage=='B' else [False]*3)
 assert len(clicks(t))==(1 if stage=='B' else 3) and all(e['detail']==0 for e in clicks(t))
 if stage!='B':p.close();return
 for key,flag in [('Enter',False),('Space',True),('Space',False),('Enter',True),('Enter',False)]:
  a=begin();p.keyboard.press(key);t=done('independent-'+key,a,'camera')
  assert mode()==flag and len(clicks(t))==1 and not clicks(t)[0]['kind']
 a=begin();p.keyboard.down('Space');p.keyboard.down('Space');assert not mode()
 p.keyboard.up('Space');t=done('held-space',a,'camera');assert mode() and len(clicks(t))==1
 a=begin();cam.tap();assert not mode();cam.click();assert mode();cam.tap();assert not mode()
 done('touch-mouse-touch',a,'camera')
 for i in [1,2,3]:edge(i)
 c=center(p,'#cancel-placement');inside,outside=edges()[0]
 for label in ['pointer-cancel','lost','second','mixed','right','mouse-slip','mouse-in','touch-in','cross','material','material-back','blur']:
  if label=='blur':
   js("window.fr=document.createElement('iframe');fr.style='position:fixed;left:0;top:0;width:1px;height:1px';document.body.append(fr)")
   p.wait_for_timeout(150);aim(p)
  a=begin();expected=None
  if label=='right':p.mouse.click(*c,button='right')
  elif label in ('mouse-slip','mouse-in'):
   u,v=(inside,outside) if label=='mouse-slip' else (outside,inside)
   p.mouse.move(*u);p.mouse.down();p.mouse.move(*v);p.mouse.up()
  elif label=='touch-in':start(outside);move(inside);end()
  elif label=='pointer-cancel':start(c);touch(d,'Cancel')
  else:
   start(c)
   if label=='lost':
    move([c[0]+2,c[1]])
    js("let id=trace.find(e=>e.name==='pointerdown').id;if(!ctrl.hasPointerCapture(id))throw Error('capture');ctrl.releasePointerCapture(id)")
   if label=='second':start(c,[c[0]+9,c[1]])
   if label=='mixed':p.mouse.click(*c)
   if label=='cross':move(center(p,'#confirm-placement'))
   if label.startswith('material'):
    p.locator('[data-role=metal]').press('Enter');assert js("mark().preview.role==='metal'")
    if label=='material-back':p.locator('[data-role=tile]').press('Enter')
    expected=js('mark().preview')
   if label=='blur':
    js('fr.contentWindow.focus()');assert js('blurs')>a['blurs']
   end()
   if label=='blur':js('fr.remove();window.focus()')
  t=done(label,a,'blur' if label=='blur' else 'switch' if expected else 'keep',expected)
  if label=='lost':assert [e['name'] for e in t].index('lostpointercapture')<[e['name'] for e in t].index('pointerup')
  if label=='second':assert len({e['id'] for e in t if e['name']=='pointerdown'})==2
  if label=='material':p.locator('[data-role=tile]').press('Enter')
 for activation in ['near','mouse','Enter','Space','reenter','retry']:
  aim(p);c=center(p,'#cancel-placement');inside,outside=edges()[0]
  if activation=='retry':
   a=begin();start(c);touch(d,'Cancel');done('cancel-before-retry',a)
  a=begin()
  if activation=='near':start(inside);end()
  if activation=='mouse':p.mouse.click(*c)
  if activation in ('Enter','Space'):p.locator('#cancel-placement').press(activation)
  if activation=='reenter':start(inside);move(outside);move(inside);end()
  if activation=='retry':start(c);end()
  t=done('valid-'+activation,a,'cancel')
  if activation in ('Enter','Space'):assert len(clicks(t))==1 and clicks(t)[0]['detail']==0
 log('PASS',{'size':size,'errors':err,'external':net})
 p.close()
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=str(exe),headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 log('chromium',b.version)
 for size in ([(414,896),(360,740)] if stage=='B' else [(414,896)]):run(b,size)
 b.close()
