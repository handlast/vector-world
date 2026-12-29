"""Actual standalone selected thin roof UI: non-overlap, real drag rotation and touch input."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import os,json,shutil,math
exe=Path(os.environ.get('CHROME') or shutil.which('chromium') or '/usr/bin/chromium')
html=Path(os.environ['CORNER_HTML']).resolve();out=Path(os.environ.get('EVIDENCE','/tmp/selected-controls')).resolve();out.mkdir(parents=True,exist_ok=True)
results=[]
def check(name,ok,detail=None):
 print(name,bool(ok),detail,flush=True);results.append([name,bool(ok),detail]);assert ok,name
def near(a,b):return abs(a-b)<1e-6
def overlap(a,b,gap=0):return a['x']<b['x']+b['w']+gap and a['x']+a['w']>b['x']-gap and a['y']<b['y']+b['h']+gap and a['y']+a['h']>b['y']-gap
def dim(part,k):return part['meta'][k]
def intrinsic(p):return [p['id'],p['role'],p['color'],p['meta']['widthM'],p['meta']['height'],p['meta']['depthM']]
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=str(exe),headless=True,env={**os.environ,'LD_LIBRARY_PATH':str(exe.parent)},args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 def init(touch=False,width=430,height=900):
  p=b.new_page(viewport={'width':width if touch else 1280,'height':height if touch else 800},device_scale_factor=.5,has_touch=touch,is_mobile=touch)
  errors=[];net=[]
  p.on('pageerror',lambda e:errors.append(str(e)));p.on('request',lambda r:net.append(r.url[:90]) if not r.url.startswith(('file:','data:')) else None)
  p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:')) else r.abort())
  p.goto(html.as_uri());p.wait_for_function("document.querySelector('#parts').length===7")
  p.evaluate("""async()=>{window.m=await import('corner/tools/creative_corner/app.mjs');window.T=await import('corner/web/vendor/three/build/three.module.min.js');window.bake=await import('corner/tools/creative_corner/creative_material_consumer.mjs');window.mt=await import('corner/tools/creative_corner/manual_tilt.mjs');
  window.digest=a=>{let h=2166136261;for(const x of new Uint8Array(a.buffer,a.byteOffset,a.byteLength))h=Math.imul(h^x,16777619);return(h>>>0).toString(16)};
  window.geo=g=>[...['position','normal','aCol','aUv','aSem'].map(k=>digest(g.attributes[k].array)),digest(g.index.array)];
  window.hashPart=p=>{const r=bake.bakeCreativeParts([p],{owner:'corner'});try{return geo(r.geometry)}finally{r.geometry.dispose();}};
  window.state=()=>{const selected=m.board.get(m.selected).part,r=m.getRotationPreview(),k=m.placementGhost.parent.getObjectByName('resize_preview');return{rev:m.board.revision,count:m.board.list().length,selected,selectedFrame:mt.manualTiltFrame(selected),rotation:r,actualHash:hashPart(selected),draftHash:r.draft&&hashPart(r.draft),previewHash:k.visible?geo(k.geometry):null,audio:m.getAppearanceFeedback().audioPlays,camera:m.camera.position.toArray(),material:m.manual.material===m.city.blockBatches[0].mesh.material,anim:m.getAppearanceFeedback().active}};
  window.pt=(x,y,z)=>{let q=new T.Vector3(x,y,z).project(m.camera);return[(q.x+1)*innerWidth/2,(1-q.y)*innerHeight/2]};
  window.layout=()=>{let rect=e=>{let r=e.getBoundingClientRect();return{x:r.x,y:r.y,w:r.width,h:r.height,hidden:e.hidden,disabled:e.disabled}};return{handles:['handle-x','handle-y','handle-z'].map(id=>rect(document.getElementById(id))),rotation:rect(document.querySelector('#selected-rotation-tools')),fixed:['tools','menu','advanced','rotation-panel'].map(id=>rect(document.getElementById(id))).filter(r=>!r.hidden&&r.w&&r.h),leaders:[...document.querySelectorAll('#selected-leaders g')].map(g=>g.style.display!=='none'),width:innerWidth,height:innerHeight}};
  window.dir=axis=>{const f=mt.manualTiltFrame(m.board.get(m.selected).part),a=f.handles[axis],b=a.map((n,i)=>n+f.axis[axis][i]),x=pt(...a),y=pt(...b);const v=[y[0]-x[0],y[1]-x[1]],n=Math.hypot(...v);return n>2?v.map(x=>x/n):axis==='y'?[0,-1]:[1,0]};
  window.nearest=xy=>{const r=new T.Raycaster();r.setFromCamera({x:xy[0]*2/innerWidth-1,y:1-xy[1]*2/innerHeight},m.camera);const h=r.intersectObjects([m.manual,m.platform,...m.city.blockBatches.map(b=>b.mesh)],false)[0];return h?.object===m.manual?m.baked.memberAt(h):null};
  }""")
  return p,errors,net
 def st(p):return p.evaluate('state()')
 def pt(p,xyz):return p.evaluate('p=>pt(...p)',xyz)
 def center(p,sel):
  r=p.locator(sel).bounding_box();assert r,sel
  return [r['x']+r['width']/2,r['y']+r['height']/2]
 def hit_test(p,xyz,touch=False):
  xy=pt(p,xyz)
  if not p.evaluate("xy=>document.elementFromPoint(...xy)===document.querySelector('canvas')",xy):return False
  expected=p.evaluate('xy=>nearest(xy)',xy);before=st(p)['selected']['id']
  (p.touchscreen.tap if touch else p.mouse.click)(*xy)
  return st(p)['selected']['id']==(expected or before)
 def select_roof(p,touch=False):
  for xyz in [(0,2.79,-.1),(-1,2.79,-.3),(1,2.79,-.3),(0,2.79,.5)]:
   xy=pt(p,xyz)
   if p.evaluate("xy=>document.elementFromPoint(...xy)===document.querySelector('canvas')",xy):
    (p.touchscreen.tap if touch else p.mouse.click)(*xy)
    if st(p)['selected']['id']=='corner/顶棚':return
  raise AssertionError('real roof unselectable at visible points')
 def layout(p,name):
  q=p.evaluate('layout()');r=q['handles']+[q['rotation']]
  good=all(not a['hidden'] and a['w']>=42 and a['h']>=42 and 0<=a['x'] and a['x']+a['w']<=q['width'] and 0<=a['y'] and a['y']+a['h']<=q['height'] for a in r) and all(not overlap(a,b,2) for i,a in enumerate(r) for b in r[i+1:]) and all(not overlap(a,b,1) for a in r for b in q['fixed'])
  check(name,good,q);return q
 def gesture(p,sel,dx,dy,touch=False,cancel=False):
  x,y=center(p,sel)
  if touch:
   cdp=p.context.new_cdp_session(p)
   def ev(k,xy=None):cdp.send('Input.dispatchTouchEvent',{'type':k,'touchPoints':[] if xy is None else [{'x':xy[0],'y':xy[1],'id':1}]})
   ev('touchStart',(x,y));ev('touchMove',(x+dx,y+dy));d=st(p);ev('touchCancel' if cancel else 'touchEnd')
  else:
   p.mouse.move(x,y);p.mouse.down();p.mouse.move(x+dx,y+dy,steps=4);d=st(p)
   if cancel:p.keyboard.press('Escape')
   p.mouse.up()
  return d,st(p)
 # Phone: actual nearest-ray thin initial roof selection and real layout.
 p,errors,net=init(True);select_roof(p,True);initial=st(p);check('actual touch selected starter thin roof',initial['selected']['id']=='corner/顶棚' and near(dim(initial['selected'],'height'),.16))
 q=layout(p,'430x900 roof three handles+rotation cluster nonoverlap');check('offset true leader visible for coincident projections',sum(q['leaders'][:3])>=1)
 if os.environ.get('CAPTURE')=='1':p.screenshot(path=str(out/'touch-roof-handles.png'),timeout=90000)
 # Rotate actual roof directly, explicit confirm (no placement sound).
 d,r=gesture(p,'#selected-rotate',27,0,touch=True)
 check('touch actual roof yaw pending single real draft',d['rotation']['selectedDirect'] and d['rev']==initial['rev'] and d['selected']==initial['selected'] and near(d['rotation']['draft']['yaw'],math.radians(27)) and d['draftHash']==d['previewHash'] and d['audio']==initial['audio'] and d['camera']==initial['camera'])
 check('touch release waits explicit angle apply',not r['rotation']['selectedDirect'] and r['rotation']['open'] and r['rev']==initial['rev'] and r['rotation']['draft']==d['rotation']['draft'])
 p.locator('#rotation-apply').tap();c=st(p);check('touch actual roof horizontal rotation commits one identical real geometry',c['rev']==initial['rev']+1 and c['selected']==r['rotation']['draft'] and c['actualHash']==r['draftHash'] and c['audio']==initial['audio'] and intrinsic(c['selected'])==intrinsic(initial['selected']) and c['material'])
 p.locator('#undo').tap();u=st(p);check('touch roof rotation undo exact six buffers',u['selected']==initial['selected'] and u['actualHash']==initial['actualHash'])
 d,r=gesture(p,'#selected-tilt',0,-24,touch=True)
 check('touch roof actual tilt pending source draft',d['rotation']['selectedDirect'] and d['rotation']['kind']=='tilt' and d['rev']==u['rev'] and d['audio']==u['audio'] and d['draftHash']==d['previewHash'] and d['draftHash']!=u['actualHash'])
 p.locator('#rotation-cancel').tap();c=st(p);check('touch tilt cancel leaves exact original roof',c['selected']==u['selected'] and c['actualHash']==u['actualHash'] and c['rev']==u['rev'] and c['audio']==u['audio'])
 d,r=gesture(p,'#selected-tilt',0,20,touch=True);p.locator('#rotation-apply').tap();c=st(p);check('touch actual selected roof tilt commits once',c['rev']==u['rev']+1 and near(c['selectedFrame']['angleRad'],math.radians(-20)) and near(c['selectedFrame']['lowestY'],u['selectedFrame']['lowestY']) and c['actualHash']==r['draftHash'] and c['selected']['id']==u['selected']['id'] and c['audio']==u['audio'])
 p.locator('#undo').tap();u=st(p);layout(p,'roof layout still nonoverlap after tilt undo')
 # Each actual offset local-axis control on roof independently edits width/height/depth.
 for axis,key in [('x','widthM'),('y','height'),('z','depthM')]:
  q=st(p);vx,vy=p.evaluate('axis=>dir(axis)',axis);d,r=gesture(p,'#handle-'+axis,vx*15,vy*15,touch=True)
  check('touch roof '+axis+' direct resize one local dimension',d['rev']==q['rev'] and r['rev']==q['rev']+1 and r['selected']['id']==q['selected']['id'] and dim(r['selected'],key)>dim(q['selected'],key) and all(near(dim(r['selected'],k),dim(q['selected'],k)) for k in ['widthM','height','depthM'] if k!=key) and r['audio']==q['audio'])
  p.locator('#undo').tap();check('roof '+axis+' undo exact',st(p)['actualHash']==q['actualHash'])
 # Actual two-finger zoom while selected, then narrower view.
 before=st(p)['camera'];cdp=p.context.new_cdp_session(p)
 def multi(kind,points):cdp.send('Input.dispatchTouchEvent',{'type':kind,'touchPoints':[{'x':x,'y':y,'id':i+1} for i,(x,y) in enumerate(points)]})
 multi('touchStart',[(112,210),(310,210)]);multi('touchMove',[(94,210),(328,210)]);multi('touchEnd',[])
 check('touch real pinch changed camera with selection unchanged',st(p)['camera']!=before and st(p)['selected']['id']=='corner/顶棚')
 layout(p,'zoomed 430px roof control disjoint')
 for width,height in [(360,800),(320,640)]:
  p.set_viewport_size({'width':width,'height':height});p.wait_for_function('m.getSelectedControlsLayout()?.width===innerWidth && m.getSelectedControlsLayout()?.height===innerHeight');layout(p,f'{width}x{height} roof control disjoint')
 # Actual touch newly placed column, then selected rotation (not placement mode).
 p.set_viewport_size({'width':430,'height':900});p.wait_for_timeout(100);p.locator('#home').count()
 p.locator('#menu summary').tap();p.locator('#home').tap();p.locator('#menu summary').tap()
 p.locator('#add-post').tap()
 for xyz in [(3,.18,1.1),(3.3,.18,-1.4),(2.7,.18,1.9)]:
  xy=pt(p,xyz)
  if 0<xy[0]<430 and 140<xy[1]<650:
   p.touchscreen.tap(*xy);q=p.evaluate('m.getPlacementPreview()')
   if q and q['valid']:break
 before=st(p);p.locator('#confirm-placement').tap();p.wait_for_function(f'm.board.revision==={before["rev"]+1} && !m.getAppearanceFeedback().active')
 p.locator('#cancel-placement').tap();post=st(p);check('touch actual newly placed column selected',post['selected']['id'].startswith('corner/立柱'))
 layout(p,'new column touch selected controls disjoint')
 d,r=gesture(p,'#selected-rotate',31,0,touch=True);p.locator('#rotation-apply').tap();c=st(p);check('touch newly placed column actual yaw commit once',c['rev']==post['rev']+1 and c['selected']==r['rotation']['draft'] and c['actualHash']==r['draftHash'] and c['audio']==post['audio'])
 # Nearest ray/occlusion selection is not a fake selected projection.
 check('touch selection uses nearest actual visible member',hit_test(p,[0,1.6,-.95],True))
 check('touch no errors/network',not errors and not net,[errors,net]);p.close()
 # Desktop actual newly placed wall and direct drag/cancel; selected roof layout too.
 p,errors,net=init();select_roof(p);layout(p,'desktop roof local axes disjoint')
 p.locator('#add').click();xyz=[3.3,.18,-1.4];p.mouse.move(*pt(p,xyz));p.mouse.click(*pt(p,xyz));p.wait_for_function('m.board.revision===8 && !m.getAppearanceFeedback().active');p.keyboard.press('Escape');wall=st(p)
 check('new actual wall selected desktop',wall['selected']['id'].startswith('corner/墙板'))
 layout(p,'desktop new wall controls disjoint')
 d,r=gesture(p,'#selected-rotate',29,0);p.locator('#rotation-apply').click();c=st(p);check('desktop wall honest one yaw commit exact draft',c['rev']==wall['rev']+1 and c['selected']==r['rotation']['draft'] and c['actualHash']==r['draftHash'] and c['audio']==wall['audio'])
 d,r=gesture(p,'#selected-tilt',0,-30,cancel=True);check('desktop Escape cancels captured direct tilt exact geometry',r['rev']==c['rev'] and r['selected']==c['selected'] and r['actualHash']==c['actualHash'] and not r['rotation']['open'])
 check('desktop no errors/network',not errors and not net,[errors,net]);p.close();b.close()
(out/'evidence.json').write_text(json.dumps(results,ensure_ascii=False,indent=2))
