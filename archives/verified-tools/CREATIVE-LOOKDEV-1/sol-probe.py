from pathlib import Path
import os, json, hashlib, base64, io
from PIL import Image
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parent
source=Path(os.environ.get('LOOKDEV_EVIDENCE_ROOT', '.') ).resolve()
baseline=source/'baseline.html'
candidate=source/'out/Vector-World-Corner.html'
exe=Path(os.environ['CHROME'])
A='neutral_clear_day'
B='warm_oblique_dusk'
def open_page(b,html,mobile):
 p=b.new_page(viewport={'width':430 if mobile else 1120,'height':900 if mobile else 740},device_scale_factor=1,is_mobile=mobile,has_touch=mobile)
 p.set_default_timeout(90000)
 errs=[];net=[]
 p.on('pageerror',lambda e:errs.append(str(e)))
 p.on('request',lambda r:net.append(r.url) if not r.url.startswith(('file:', 'data:')) else None)
 p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:', 'data:')) else r.abort())
 p.goto(html.as_uri())
 p.wait_for_function("document.querySelector('#parts')?.length===7")
 p.evaluate("""async()=>{window.m=await import('corner/tools/creative_corner/app.mjs');window.T=await import('corner/web/vendor/three/build/three.module.min.js');window.scene=m.platform.parent;window.snap=async()=>{const g=m.baked.geometry,u=m.city.uniforms,s=scene.children.find(o=>o.isDirectionalLight);const sha=async a=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',a))).map(n=>n.toString(16).padStart(2,'0')).join('');return {revision:m.board.revision,board:m.board.list(),selected:m.selected,preset:m.city.state.preset,shadow:await sha(m.city.state.sun.tex.image.data),sun:u.uSunDir.value.toArray(),gl:m.renderer.getContext().getError(),dir:s.position.clone().normalize().toArray(),manual:await Promise.all([...['position','normal','aCol','aUv','aSem'].map(k=>sha(g.attributes[k].array)),sha(g.index.array)])}};window.frame=()=>{m.renderer.render(scene,m.camera);return m.renderer.domElement.toDataURL()};window.pt=(x,y,z)=>{let q=new T.Vector3(x,y,z).project(m.camera),c=m.renderer.domElement.getBoundingClientRect();return [c.x+(q.x+1)*c.width/2,c.y+(1-q.y)*c.height/2]};}""")
 return p, errs, net
def pic(p,tag):
 data=base64.b64decode(p.evaluate('frame()').split(',')[1])
 (root/(tag+'.png')).write_bytes(data)
 img=Image.open(io.BytesIO(data)).convert('RGBA')
 return hashlib.sha256(img.tobytes()).hexdigest()
def click(p,sel,mobile):
 (p.locator(sel).tap if mobile else p.locator(sel).click)()
def menu(p,x,mobile):
 if p.locator('#menu').evaluate('e=>e.open')!=x:click(p,'#menu summary',mobile)
def select(p,key,mobile):
 menu(p,True,mobile)
 p.locator('#lighting').select_option(key)
 assert p.locator('#lighting').input_value()==key
 menu(p,False,mobile)
def same_board(a,b):
 assert all(a[k]==b[k] for k in ['revision','board','selected','manual'])
def log(k,o):print(k,json.dumps(o,ensure_ascii=False),flush=True)
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=str(exe),headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 for mob in [True,False]:
  tag='mobile' if mob else 'desktop'
  old,err,net=open_page(b,baseline,mob)
  pix_old=pic(old,tag+'-old')
  old_s=old.evaluate('snap()')
  assert not err and not net
  old.close()
  p,err,net=open_page(b,candidate,mob)
  pix_new=pic(p,tag+'-default')
  orig=p.evaluate('snap()')
  same_board(orig,old_s)
  assert pix_new==pix_old,(pix_new,pix_old)
  menu(p,True,mob)
  layout=p.evaluate("""()=>Object.fromEntries(['#menu .surface','#lighting','#district button','#seed','#title'].map(id=>[id,document.querySelector(id).getBoundingClientRect().toJSON()]))""")
  r=layout['#menu .surface'];s=layout['#lighting']
  assert r['left']>=0 and r['right']<=p.viewport_size['width'] and s['left']>=0 and s['right']<=p.viewport_size['width'],layout
  select(p,B,mob);warm=pic(p,tag+'-warm');ws=p.evaluate('snap()')
  same_board(orig,ws)
  assert warm!=pix_new and ws['preset']==B and sum((x-y)**2 for x,y in zip(ws['sun'],ws['dir']))<1e-15
  select(p,'original',mob);opt=pic(p,tag+'-return');end=p.evaluate('snap()')
  same_board(orig,end);assert opt==pix_old
  select(p,B,mob)
  click(p,'#add',mob);click(p,'[data-role=wood]',mob)
  # Select a genuinely visible empty ground point (leave current real placement derivation unchanged).
  for xyz in [(3.3,.18,-1.4),(3.0,.18,2.2),(2.7,.18,1.9),(-3,.18,1.7),(0,.18,3)]:
   xy=p.evaluate('a=>pt(...a)',xyz)
   if not p.evaluate('xy=>document.elementFromPoint(...xy)===m.renderer.domElement',xy):continue
   if mob:p.touchscreen.tap(*xy)
   else:p.mouse.move(*xy)
   pv=p.evaluate('m.getPlacementPreview()')
   if pv and pv['valid'] and pv.get('childCount')>1:break
  assert pv and pv['valid'] and pv['part']['role']=='wood',pv
  if mob:click(p,'#confirm-placement',mob)
  else:p.mouse.click(*xy)
  click(p,'#select-mode',mob)
  after=p.evaluate('snap()')
  assert after['revision']==orig['revision']+1 and after['preset']==B and len(after['board'])==8
  select(p,A,mob)
  cold_edit=pic(p,tag+'-new-cold');cold=p.evaluate('snap()')
  same_board(after,cold)
  select(p,B,mob)
  warm_edit=pic(p,tag+'-new-warm');hot=p.evaluate('snap()')
  same_board(cold,hot)
  assert cold_edit!=warm_edit
  click(p,'#undo',mob);restored=p.evaluate('snap()')
  assert restored['preset']==B and len(restored['board'])==7 and restored['manual']==orig['manual']
  select(p,'original',mob)
  assert pic(p,tag+'-undo-return')==pix_old
  assert not err and not net and not restored['gl'],(err,net,restored['gl'])
  log(tag,{'original_exact':pix_old,'warm_diff':warm,'cold_after_edit':cold_edit,'warm_after_edit':warm_edit,'new_parent':after['board'][-1]['id'],'new_family_count':pv['childCount'],'menu_bounds':r,'selector_bounds':s,'zero_errors':True,'undo_original_exact':True})
  p.close()
 b.close()
