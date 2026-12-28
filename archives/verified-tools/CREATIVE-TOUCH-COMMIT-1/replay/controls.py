import sys,json,os
from pathlib import Path
from playwright.sync_api import sync_playwright
html,stage=sys.argv[1:]
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=os.environ['CHROME'],headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 p=b.new_page(viewport=dict(width=430,height=900),has_touch=True,is_mobile=True,device_scale_factor=.75)
 errors=[]
 p.on('pageerror',lambda e: errors.append(str(e)))
 p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:')) else (errors.append(r.request.url),r.abort()))
 p.goto(Path(html).resolve().as_uri())
 p.wait_for_function("document.querySelector('#parts').length===7")
 p.evaluate("""async()=>{window.m=await import('corner/tools/creative_corner/app.mjs');window.trace=[];
 for(let t of ['pointerdown','pointerup','pointercancel','click'])document.addEventListener(t,e=>trace.push([e.type,e.target.closest('button')?.id,e.isTrusted,e.pointerType,document.elementFromPoint(e.clientX,e.clientY)?.closest('button')?.id,e.clientX,e.clientY,performance.now()]),true);
 window.s=()=>{let r=m.getRotationPreview();return [m.board.revision,m.board.historyDepth,r.open,!!r.draft,r.cameraMode,m.getAppearanceFeedback().audioPlays]}}""")
 d=p.context.new_cdp_session(p)
 def event(kind,xy=None):
  d.send('Input.dispatchTouchEvent',dict(type='touch'+kind,touchPoints=[] if not xy else [dict(x=xy[0],y=xy[1],radiusX=2,radiusY=2,id=1)]))
 for id in ['rotation-cancel','rotation-apply','camera-tool']:
  if id=='camera-tool':p.tap('#add')
  else:p.tap('#rotate');p.tap('#rotate-plus')
  r=p.locator('#'+id).bounding_box()
  x,y=r['x']+r['width']/2,r['y']
  before=p.evaluate('trace=[];s()')
  event('Start',(x,y+2));event('Move',(x,y-2));event('End')
  p.wait_for_timeout(120)
  after,trace=p.evaluate('[s(),trace]')
  print(json.dumps([stage,id,before,after,trace]),flush=True)
  assert any(t[0]=='pointerup' and t[1]==id and t[2] and t[4]!=id for t in trace)
  assert (before!=after)==(stage=='A')
  if stage=='B':
   event('Start',(x,y+2));event('End')
   if id=='camera-tool':
    assert p.evaluate('s()[4]')
    p.mouse.click(x,y+2)
   result,trace=p.evaluate('[s(),trace]')
   print(json.dumps(['inside',id,result,trace[3:]]))
   assert result=={'rotation-cancel':[7,7,False,False,False,0],'rotation-apply':[8,8,False,False,False,0],'camera-tool':[8,8,False,False,False,0]}[id]
   if id=='camera-tool':assert [t[3] for t in trace if t[0]=='pointerup']==['touch','touch','mouse']
 if stage=='B':
  p.click('#select-mode')
  p.click('#rotate');p.click('#rotate-plus')
  assert p.evaluate('s()[3]')
  p.evaluate('trace=[]')
  p.click('#rotation-apply')
  print(json.dumps(['mouse apply after focus',p.evaluate('[s(),trace]')]))
  assert p.evaluate('s()')==[9,9,False,False,False,0]
 assert not errors,errors
 b.close()
