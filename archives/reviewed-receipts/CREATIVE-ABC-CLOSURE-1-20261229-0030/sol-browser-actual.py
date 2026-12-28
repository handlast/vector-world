from pathlib import Path
from playwright.sync_api import sync_playwright
import json, os
root=Path(__file__).parent.resolve()
html=root/'receipts/review/creative-abc-closure-1/Vector-World-Creative-ABC-Preview.html'
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=os.environ['CHROME'],headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 p=b.new_page(viewport={'width':1280,'height':800})
 errs=[]; net=[]
 p.on('pageerror',lambda e:errs.append(str(e)))
 p.on('request',lambda r:net.append(r.url) if not r.url.startswith(('file:', 'data:')) else None)
 p.route('**/*', lambda r:r.continue_() if r.request.url.startswith(('file:', 'data:')) else r.abort())
 p.goto(html.as_uri())
 p.wait_for_function("document.querySelector('#parts')?.length===7")
 p.evaluate("""async()=>{
 window.m=await import('corner/tools/creative_corner/app.mjs');
 window.T=await import('corner/web/vendor/three/build/three.module.min.js');
 window.topView=()=>{m.camera.position.set(0,7.5,.01);m.camera.lookAt(0,.18,0);m.camera.updateMatrixWorld();m.renderer.render(m.manual.parent,m.camera);};
 window.pt=(x,y,z)=>{let q=new T.Vector3(x,y,z).project(m.camera);return[(q.x+1)*innerWidth/2,(1-q.y)*innerHeight/2]};
 window.parts=()=>m.board.list().map(r=>({id:r.id,origin:r.part.origin,yaw:r.part.yaw,version:r.version,part:r.part.meta}));
 window.short=()=>parts().map(({id,origin,yaw,part})=>[id,origin,yaw,part.openings?.length??0,!!part.roof])
 }""")
 def clear():
  p.locator('#menu summary').click()
  p.locator('#clear-empty').click()
  p.locator('#menu summary').click()
 def place(x,z,angle):
  p.locator('#add').click()
  if angle:
   p.locator('#rotate').click()
   p.locator('#rotation-angle').evaluate("(e,a)=>{e.value=String(a);e.dispatchEvent(new Event('input',{bubbles:true}));}",angle)
   p.locator('#rotation-apply').click()
  p.evaluate('topView()')
  xy=p.evaluate('q=>pt(q[0],.18,q[1])',[x,z])
  assert p.evaluate("xy=>document.elementFromPoint(...xy)===document.querySelector('canvas')",xy)
  p.mouse.move(*xy)
  ghost=p.evaluate('m.getPlacementPreview()')
  assert ghost and ghost['valid'] and ghost['part']['yaw']==angle*3.141592653589793/180, ghost
  n=p.evaluate('m.board.list().length')
  p.mouse.click(*xy)
  assert p.evaluate('m.board.list().length')==n+1,p.locator('footer').inner_text()
  p.locator('#select-mode').click()
  return p.evaluate('m.selected')
 clear()
 assert p.evaluate('m.board.list().length')==0
 p.evaluate('topView()')
 ids=[place(x,z,a) for x,z,a in [(0,-.81,0),(0,.81,0),(-.81,0,90),(.81,0,90)]]
 nloop=p.evaluate('m.getBuildingLoops().length')
 print('REAL_POINTER_4_WALLS',p.evaluate('short()'),'detected loops',nloop,flush=True)
 assert nloop==1
 p.locator('#abc-panel summary').click()
 p.locator('#add-window').click()
 n1=p.evaluate('m.board.get(m.selected).part.meta.openings.length')
 p.locator('#add-window').click()
 print('SECOND_WINDOW_REAL_UI',n1,p.evaluate('m.board.get(m.selected).part.meta.openings.length'),p.locator('footer').inner_text(),flush=True)
 p.locator('#generate-roof').click()
 assert p.evaluate('m.board.get(m.selected).part.meta.roof.footprintKind')=='rectangle'
 p.locator('#abc-panel summary').click()
 p.locator('#menu summary').click()
 p.locator('#save-scene').click()
 pre=p.evaluate('short()')
 p.locator('#clear-empty').click()
 empty=p.evaluate('m.board.list().length')
 p.locator('#restore-scene').click()
 post=p.evaluate('short()')
 assert pre==post and empty==0
 p.locator('#clear-empty').click()
 p.locator('#menu summary').click()
 p.locator('#undo').click()
 print('REAL_UI_CLEAR_UNDO',len(pre),p.evaluate('m.board.list().length'),flush=True)
 assert not errs and not net
 print('REAL_POINTER_FULL_UI_BASIC_PASS','parts',len(post),'GL',p.evaluate('m.renderer.getContext().getError()'),'errors',errs,'net',net,flush=True)
 b.close()
