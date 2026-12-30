from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image,ImageChops
import os,json,base64,hashlib,math
root=Path(__file__).parent
shell=str(root.parent/'ascii-desktop-threejs-evidence/shell')
out={}
def save(): (root/'browser.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=shell+'/chromium',headless=True,env={**os.environ,'LD_LIBRARY_PATH':shell},args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 def begin(file,width,height,touch):
  p=b.new_page(viewport={'width':width,'height':height},device_scale_factor=1 if touch else .5,has_touch=touch,is_mobile=touch)
  p.set_default_timeout(15000)
  errs=[];ext=[]
  p.on('pageerror',lambda e:errs.append(str(e)))
  p.on('console',lambda m:errs.append(m.text[:250]) if m.type=='error' and 'favicon' not in m.text else None)
  p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:','blob:')) else (ext.append(r.request.url),r.abort()))
  p.goto((root/file).as_uri(),wait_until='commit')
  p.wait_for_function("document.querySelector('#parts')?.length===7")
  p.evaluate("""async()=>{window.m=await import('corner/tools/creative_corner/app.mjs');window.T=await import('corner/web/vendor/three/build/three.module.min.js');
  window.S=()=>({rev:m.board.revision,n:m.board.list().length,history:m.board.historyDepth,selected:m.selected,part:m.board.get(m.selected).part,rotation:m.getRotationPreview()});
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

 for lab,file in [('B','B.html')]:
  for width,height in [(360,740)]:
   p,e,ex=begin(file,width,height,True);d={}
   try:
    d['layout']=p.evaluate('rects()')
    d['eventLogBefore']=p.evaluate("""()=>{window.ev=[];for(const t of ['pointerdown','pointermove','pointerup','pointercancel','lostpointercapture'])document.addEventListener(t,e=>ev.push({type:t,x:e.clientX,y:e.clientY,target:e.target?.id||e.target?.parentElement?.id,buttons:e.buttons,ptr:e.pointerType}),true);return m.getRotationPreview()}""")
    d['drag']=drag(p,'#selected-rotate',25,0,True)
    d['events']=p.evaluate('ev')
    d['errors']=e;d['external']=ex
   except Exception as err:d['exception']=str(err)
   finally:p.close();out[f'{lab}-{width}']=d;(root/'quick.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
 b.close()
