from pathlib import Path
from playwright.sync_api import sync_playwright
import os,json,math
D=Path(__file__).parent; shell=str(D.parent/'ascii-desktop-threejs-evidence/shell')
R={}
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=shell+'/chromium',headless=True,env={**os.environ,'LD_LIBRARY_PATH':shell},args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 for name in ('A','B'):
  p=b.new_page(viewport={'width':1280,'height':800},device_scale_factor=.35)
  p.set_default_timeout(90000);errs=[];external=[]
  p.on('pageerror',lambda e:errs.append(str(e)));p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:','blob:')) else (external.append(r.request.url),r.abort()))
  p.goto((D/f'{name}.html').as_uri(),wait_until='commit');p.wait_for_function("document.querySelector('#parts')?.length===7")
  p.evaluate("""async()=>{window.m=await import('corner/tools/creative_corner/app.mjs');window.T=await import('corner/web/vendor/three/build/three.module.min.js');window.canvas=m.renderer.domElement;window.events=[];for(const type of ['pointerdown','pointermove','pointerup','click','pointercancel','lostpointercapture','contextmenu'])window.addEventListener(type,e=>events.push({type,target:e.target.tagName,id:e.target.id,button:e.button,buttons:e.buttons,x:e.clientX,y:e.clientY,rev:m.board.revision}),true);
 window.state=()=>({rev:m.board.revision,n:m.board.list().length,sel:m.selected,cam:m.camera.position.toArray(),target:m.getCameraTarget(),preview:m.getPlacementPreview(),note:document.querySelector('footer').textContent,rotation:m.getRotationPreview(),gl:m.renderer.getContext().getError()});
 window.findPoint=(kind)=>{for(let y=180;y<650;y+=10)for(let x=220;x<1060;x+=10){if(document.elementFromPoint(x,y)!==canvas)continue;let ray=new T.Raycaster();ray.setFromCamera({x:2*x/innerWidth-1,y:1-2*y/innerHeight},m.camera);let h=ray.intersectObjects([m.manual,m.platform,...m.city.blockBatches.map(q=>q.mesh)],false)[0];let id=h?.object===m.manual?m.baked.memberAt(h):null;if(kind==='select'&&id&&id!==m.selected)return [x,y,id];if(kind==='blank'&&document.elementFromPoint(x+80,y+20)===canvas&&h?.object!==m.manual)return [x,y];if(kind==='floor'&&h?.object===m.platform)return [x,y];}return null};}""")
  def settle():p.evaluate('()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r())))')
  def state():return p.evaluate('state()')
  def action(k,fn):
   before=state();p.evaluate('events.length=0');fn();settle();after=state()
   R[name][k]={'before':before,'after':after,'events':p.evaluate('events.slice(-25)'), 'camDelta':math.dist(before['cam'],after['cam'])}
   print(name,k,R[name][k]['camDelta'],before['sel'],after['sel'],before['rev'],after['rev'],after['note'],flush=True)
   (D/'probe.json').write_text(json.dumps(R,ensure_ascii=False,indent=2))
  R[name]={}
  try:
   p.click('#select-mode');settle()
   t=p.evaluate("findPoint('select')");R[name]['selectionPoint']=t
   if t:action('selectLeft',lambda:p.mouse.click(t[0],t[1],button='left'))
   for button in ['left','right']:
    p.locator('#menu summary').click();p.locator('#home').click();p.locator('#menu summary').click();settle()
    t=p.evaluate("findPoint('blank')");R[name]['orbitPoint'+button]=t
    def orbit():p.mouse.move(t[0],t[1]);p.mouse.down(button=button);p.mouse.move(t[0]+80,t[1]+20,steps=5);p.mouse.up(button=button)
    if t:action('camera'+button,orbit)
   p.locator('#menu summary').click();p.locator('#home').click();p.locator('#menu summary').click();settle()
   p.locator('#add-post').click();settle();t=p.evaluate("findPoint('floor')");R[name]['placePoint']=t
   if t:
    p.mouse.move(*t);settle();action('placeLeft',lambda:p.mouse.click(*t,button='left'))
   p.keyboard.press('Escape');settle()
   t=p.evaluate("findPoint('blank')")
   if t:action('cameraAfterEscape',lambda:(p.mouse.move(*t),p.mouse.down(),p.mouse.move(t[0]+80,t[1]+20,steps=5),p.mouse.up()))
  except Exception as e:R[name]['error']=str(e)
  finally:R[name]['pageErrors']=errs;R[name]['external']=external;(D/'probe.json').write_text(json.dumps(R,ensure_ascii=False,indent=2));p.close()
 b.close()
