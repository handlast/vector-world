"""Real offline UI, source-geometry vertical tilt and lowest-edge anchoring."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import os,json,shutil,math
exe=Path(os.environ.get('CHROME') or shutil.which('chromium') or '/usr/bin/chromium')
html=Path(os.environ['CORNER_HTML']).resolve();out=Path(os.environ.get('EVIDENCE','/tmp/preview-tilt')).resolve();out.mkdir(parents=True,exist_ok=True)
results=[]
def check(name,ok,detail=None):
 print(name,bool(ok),detail,flush=True);results.append([name,bool(ok),detail]);assert ok,name
def near(a,b):return abs(a-b)<1e-6
def vecnear(a,b):return len(a)==len(b) and all(near(x,y) for x,y in zip(a,b))
def contact(q,frame):return vecnear(q['anchor'],frame['lowestCenter']) and near(frame['lowestY'],q['support']['topY'])
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=str(exe),headless=True,env={**os.environ,'LD_LIBRARY_PATH':str(exe.parent)},args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 def init(touch=False):
  p=b.new_page(viewport={'width':430 if touch else 1280,'height':900 if touch else 800},device_scale_factor=.5,has_touch=touch,is_mobile=touch)
  errors=[];net=[]
  p.on('pageerror',lambda e:errors.append(str(e)));p.on('request',lambda r:net.append(r.url[:90]) if not r.url.startswith(('file:','data:')) else None)
  p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:')) else r.abort())
  p.set_default_timeout(120000);p.goto(html.as_uri());p.wait_for_function("document.querySelector('#parts').length===7")
  p.evaluate("""async()=>{window.m=await import('corner/tools/creative_corner/app.mjs');window.T=await import('corner/web/vendor/three/build/three.module.min.js');window.bake=await import('corner/tools/creative_corner/creative_material_consumer.mjs');window.mt=await import('corner/tools/creative_corner/manual_tilt.mjs');
  window.digest=a=>{let h=2166136261;for(const x of new Uint8Array(a.buffer,a.byteOffset,a.byteLength))h=Math.imul(h^x,16777619);return(h>>>0).toString(16)};
  window.geo=g=>[...['position','normal','aCol','aUv','aSem'].map(k=>digest(g.attributes[k].array)),digest(g.index.array)];
  window.state=()=>{const q=m.getPlacementPreview(),g=m.placementGhost;return{rev:m.board.revision,count:m.board.list().length,q,frame:q?mt.manualTiltFrame(q.part):null,size:m.getPlacementSize(),rotation:m.getRotationPreview(),suggestion:m.getPlacementSuggestion(),visible:g.visible,hash:g.visible?geo(g.geometry):null,selected:m.board.get(m.selected).part,selectedFrame:mt.manualTiltFrame(m.board.get(m.selected).part),material:m.manual.material===m.city.blockBatches[0].mesh.material,audio:m.getAppearanceFeedback().audioPlays,confirm:!document.querySelector('#confirm-placement').disabled,anim:m.getAppearanceFeedback().active,camera:m.camera.position.toArray(),handle:!document.querySelector('#ghost-tools').hidden}};
  window.pt=(x,y,z)=>{let q=new T.Vector3(x,y,z).project(m.camera);return[(q.x+1)*innerWidth/2,(1-q.y)*innerHeight/2]};
  window.selectedHash=()=>{const r=bake.bakeCreativeParts([m.board.get(m.selected).part],{owner:'corner'});try{return geo(r.geometry)}finally{r.geometry.dispose();}};
  }""")
  return p,errors,net
 def st(p):return p.evaluate('state()')
 def pt(p,xyz):return p.evaluate('p=>pt(...p)',xyz)
 def settle(p,rev):p.wait_for_function(f'!m.getAppearanceFeedback().active && m.board.revision==={rev}');return st(p)
 def center(p,sel):
  r=p.locator(sel).bounding_box();assert r,sel
  return [r['x']+r['width']/2,r['y']+r['height']/2]
 def gesture(p,sel,dx,dy,touch=False):
  x,y=center(p,sel)
  if touch:
   cdp=p.context.new_cdp_session(p)
   def ev(k,xy=None):cdp.send('Input.dispatchTouchEvent',{'type':k,'touchPoints':[] if xy is None else [{'x':xy[0],'y':xy[1],'id':1}]})
   ev('touchStart',(x,y));ev('touchMove',(x+dx,y+dy));d=st(p);ev('touchEnd')
  else:p.mouse.move(x,y);p.mouse.down();p.mouse.move(x+dx,y+dy,steps=4);d=st(p);p.mouse.up()
  return d,st(p)
 p,errors,net=init();p.locator('#add-slab').click();xyz=[3.3,.18,-1.4];p.mouse.move(*pt(p,xyz));q=st(p);p.mouse.click(*pt(p,xyz));base=settle(p,8);slab=base['selected'];xyz=[*slab['origin'][:1],base['selectedFrame']['topY'],slab['origin'][1]]
 p.locator('#add-beam').click();p.mouse.move(*pt(p,xyz));raw=st(p);check('desktop beam on true elevated host with tilt handle',raw['q']['valid'] and raw['q']['support']['id']==slab['id'] and raw['handle'] and near(raw['frame']['angleRad'],0))
 d,r=gesture(p,'#preview-tilt',0,30)
 check('actual negative tilt preview source differs, anchor/host fixed and no write',d['rotation']['direct'] and near(d['frame']['angleRad'],-math.pi/6) and contact(d['q'],d['frame']) and d['q']['anchor']==raw['q']['anchor'] and d['q']['support']==raw['q']['support'] and d['q']['spec']['origin']!=raw['q']['spec']['origin'] and d['hash'][0]!=raw['hash'][0] and d['hash'][1]!=raw['hash'][1] and d['rev']==8 and d['audio']==base['audio'],d['frame'])
 check('tilt release no commit, suggestion paused',r['rev']==8 and r['q']['part']==d['q']['part'] and not r['rotation']['direct'] and r['suggestion']['suggestion'] is None)
 d,s=gesture(p,'#preview-rotate',25,0);check('true yaw combines with real inclination, same lowest contact',near(s['q']['part']['yaw'],math.radians(25)) and near(s['frame']['angleRad'],-math.pi/6) and s['q']['anchor']==r['q']['anchor'] and contact(s['q'],s['frame']))
 d,z=gesture(p,'#preview-size-x',25,0);check('true tilted local width resized in virtual stage without losing support',z['size']['dimensions']['widthM']>s['size']['dimensions']['widthM'] and z['q']['anchor']==s['q']['anchor'] and contact(z['q'],z['frame']) and near(z['frame']['angleRad'],-math.pi/6) and z['rev']==8)
 if os.environ.get('CAPTURE')=='1':p.screenshot(path=str(out/'desktop-tilted-resized-beam.png'),timeout=90000)
 p.mouse.move(*pt(p,xyz));z=st(p);p.mouse.click(*pt(p,xyz));c=settle(p,9);check('actual tilted resized beam exact source spec and six buffers one commit',c['selected']==z['q']['part'] and p.evaluate('selectedHash()')==z['hash'] and contact(z['q'],c['selectedFrame']) and c['audio']==base['audio']+1 and c['material'])
 p.keyboard.press('Escape');p.locator('#tilt').click();p.locator('#rotate-plus').click();draft=st(p);check('selected tilt preview no commit',draft['rotation']['draft'] is not None and draft['rev']==9)
 p.locator('#rotation-apply').click();changed=st(p);check('selected tilt one transaction and lowest contact retained',changed['rev']==10 and near(changed['selectedFrame']['angleRad'],-math.pi/12) and near(changed['selectedFrame']['lowestY'],c['selectedFrame']['lowestY']) and changed['selected']['id']==c['selected']['id'])
 p.locator('#undo').click();u=st(p);check('selected tilt undo exact source geometry',u['selected']==c['selected'] and p.evaluate('selectedHash()')==z['hash'])
 check('desktop no page errors/network',not errors and not net,[errors,net]);p.close()
 p,errors,net=init(True);p.locator('#add-slab').tap()
 for pos in [(3,.18,1.1),(3.3,.18,-1.4),(2.7,.18,1.9)]:
  xy=pt(p,pos)
  if 0<xy[0]<430 and 150<xy[1]<650:
   p.touchscreen.tap(*xy);q=st(p)
   if q['q'] and q['q']['valid']:break
 p.locator('#confirm-placement').tap();base=settle(p,8);slab=base['selected'];xyz=[slab['origin'][0],base['selectedFrame']['topY'],slab['origin'][1]]
 p.locator('#add-beam').tap();p.touchscreen.tap(*pt(p,xyz));raw=st(p);check('touch true elevated beam tilt handle visible',raw['q']['valid'] and raw['q']['support']['id']==slab['id'] and raw['handle'])
 d,r=gesture(p,'#preview-tilt',0,-32,touch=True);check('touch upward drag actual nonhorizontal tilt only ghost',d['rev']==8 and near(d['frame']['angleRad'],math.radians(32)) and contact(d['q'],d['frame']) and d['q']['anchor']==raw['q']['anchor'] and d['camera']==raw['camera'] and r['q']['part']==d['q']['part'])
 d,z=gesture(p,'#preview-size-x',17,0,touch=True);check('touch local size on actual tilted source same lowest anchor',z['size']['dimensions']['widthM']>r['size']['dimensions']['widthM'] and contact(z['q'],z['frame']) and z['q']['anchor']==r['q']['anchor'] and near(z['frame']['angleRad'],r['frame']['angleRad']) and z['rev']==8)
 if os.environ.get('CAPTURE')=='1':p.screenshot(path=str(out/'touch-tilted-resized-beam.png'),timeout=90000)
 p.locator('#confirm-placement').tap();c=settle(p,9);check('touch explicit tilted resized commit exact six buffers',c['selected']==z['q']['part'] and contact(z['q'],c['selectedFrame']) and p.evaluate('selectedHash()')==z['hash'] and c['audio']==base['audio']+1)
 check('touch no page errors/network',not errors and not net,[errors,net]);p.close();b.close()
(out/'evidence.json').write_text(json.dumps(results,ensure_ascii=False,indent=2))
