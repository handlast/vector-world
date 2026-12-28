"""Actual standalone HTML, nearest real horizontal top face and same board placement."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import os,json,shutil,math
exe=Path(os.environ.get('CHROME') or shutil.which('chromium') or '/usr/bin/chromium')
html=Path(os.environ['CORNER_HTML']).resolve()
out=Path(os.environ.get('EVIDENCE','/tmp/surface')).resolve();out.mkdir(parents=True,exist_ok=True)
results=[]
def check(name,ok,detail=None):
 print(name,bool(ok),detail,flush=True);results.append([name,bool(ok),detail]);assert ok,name
def near(a,b):return abs(a-b)<1e-6
def top(part):return max(x[1] for x in part['poly'])
def bottom(part):return min(x[1] for x in part['poly'])
def world(part,x,y,z):
 c=math.cos(part['yaw']);s=math.sin(part['yaw'])
 return [part['origin'][0]+c*x+s*z,y,part['origin'][1]-s*x+c*z]
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=str(exe),headless=True,env={**os.environ,'LD_LIBRARY_PATH':str(exe.parent)},args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 def init(touch=False):
  p=b.new_page(viewport={'width':430 if touch else 1280,'height':900 if touch else 800},device_scale_factor=1,has_touch=touch,is_mobile=touch)
  errors=[];net=[]
  p.on('pageerror',lambda e:errors.append(str(e)));p.on('request',lambda r:net.append(r.url[:90]) if not r.url.startswith(('file:','data:')) else None)
  p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:')) else r.abort())
  p.goto(html.as_uri());p.wait_for_function("document.querySelector('#parts').length===7")
  p.evaluate("""async()=>{window.m=await import('corner/tools/creative_corner/app.mjs');window.T=await import('corner/web/vendor/three/build/three.module.min.js');window.bake=await import('corner/web/tw-buildings/city/bake.mjs');
  window.digest=a=>{let h=2166136261;for(const x of new Uint8Array(a.buffer,a.byteOffset,a.byteLength))h=Math.imul(h^x,16777619);return(h>>>0).toString(16)};
  window.geo=g=>[...['position','normal','aCol','aUv','aSem'].map(k=>digest(g.attributes[k].array)),digest(g.index.array)];
  window.state=()=>{const q=m.getPlacementPreview(),g=m.placementGhost,e=g.parent.getObjectByName('placement_high_contrast_outline');return{rev:m.board.revision,count:m.board.list().length,q,visible:g.visible,bright:e.children[1].material.color.getHexString(),grid:g.parent.children.some(o=>o.type==='GridHelper'&&o.visible),hash:g.visible?geo(g.geometry):null,selected:m.board.get(m.selected).part,material:m.manual.material===m.city.blockBatches[0].mesh.material,audio:m.getAppearanceFeedback().audioPlays,confirm:!document.querySelector('#confirm-placement').disabled,anim:m.getAppearanceFeedback().active}};
  window.pt=(x,y,z)=>{let q=new T.Vector3(x,y,z).project(m.camera);return[(q.x+1)*innerWidth/2,(1-q.y)*innerHeight/2]};
  window.selectedHash=()=>{const r=bake.bakeSector([m.board.get(m.selected).part],{owner:'corner'});try{return geo(r.geometry)}finally{r.geometry.dispose();}};
  }""")
  return p, errors, net
 def stat(p):return p.evaluate('state()')
 def pt(p,xyz):return p.evaluate('p=>pt(...p)',xyz)
 def hover(p,xyz):p.mouse.move(*pt(p,xyz));return stat(p)
 def settle(p,rev):p.wait_for_function(f'!m.getAppearanceFeedback().active && m.board.revision==={rev}');return stat(p)
 p,errors,net=init(True);p.locator('#add-slab').tap()
 for xyz in [(3.3,.18,-1.4),(3,.18,1.1),(2.7,.18,1.9),(-3,.18,1.7),(0,.18,3.)]:
  xy=pt(p,xyz)
  if 0<xy[0]<430 and 150<xy[1]<650:
   p.touchscreen.tap(*xy);q=stat(p)
   if q['q'] and q['q']['valid']:break
 check('touch slab preview platform no premature edit',q['q']['valid'] and q['q']['support']['kind']=='platform' and q['rev']==7 and q['confirm'])
 p.locator('#confirm-placement').tap();a=settle(p,8);slab=a['selected'];check('touch slab commits once',a['count']==8 and slab==q['q']['part'])
 p.locator('#add-post').tap();loc=world(slab,0,top(slab),0);p.touchscreen.tap(*pt(p,loc));h=stat(p)
 check('touch on slab previews post without selecting or editing host',h['q']['valid'] and h['q']['support']['id']==slab['id'] and h['selected']==slab and h['rev']==8 and h['confirm'],h['q'])
 if os.environ.get('CAPTURE')=='1':p.screenshot(path=str(out/'touch-post-on-slab-preview.png'),timeout=60000)
 # Material/angle updates preserve elevated anchor; confirm only commits actual ghost.
 p.locator('[data-role=metal]').tap();p.locator('#rotate').tap();p.locator('#rotate-plus').tap();p.locator('#rotation-apply').tap();h=stat(p)
 check('touch material and angle preserve support elevation',h['q']['valid'] and h['q']['part']['role']=='metal' and h['q']['part']['meta']['baseY']==top(slab) and h['q']['support']['id']==slab['id'] and h['rev']==8 and near(h['q']['part']['yaw'],math.pi/12))
 before=h
 p.locator('#camera-tool').tap();check('elevated camera mode guards confirmation',not stat(p)['confirm'])
 cdp=p.context.new_cdp_session(p)
 cdp.send('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':[{'x':200,'y':350,'id':1}]})
 cdp.send('Input.dispatchTouchEvent',{'type':'touchMove','touchPoints':[{'x':225,'y':355,'id':1}]})
 cdp.send('Input.dispatchTouchEvent',{'type':'touchEnd','touchPoints':[]})
 p.locator('#camera-tool').tap();h=stat(p)
 check('return after orbit preserves exact elevated anchored support',h['q']['valid'] and h['q']['support']==before['q']['support'] and h['q']['part']==before['q']['part'] and h['rev']==before['rev'] and h['confirm'],h['q'])
 p.locator('#confirm-placement').tap();c=settle(p,9);check('touch explicit confirm exact contact no host overlap',c['count']==9 and c['selected']==h['q']['part'] and bottom(c['selected'])==top(slab) and p.evaluate('selectedHash()')==h['hash'] and c['material'])
 if os.environ.get('CAPTURE')=='1':p.screenshot(path=str(out/'touch-post-on-slab-built.png'),timeout=60000)
 p.locator('#undo').tap();u=stat(p);check('touch undo only child preserves host',u['count']==8 and u['selected']==slab)
 check('touch no page errors or external requests',not errors and not net,[errors,net]);p.close();b.close()
(out/'evidence.json').write_text(json.dumps(results,ensure_ascii=False,indent=2))
