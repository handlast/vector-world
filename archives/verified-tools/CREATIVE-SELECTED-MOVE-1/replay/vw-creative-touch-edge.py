import json,sys
from pathlib import Path
from playwright.sync_api import sync_playwright
html=Path(sys.argv[1]).resolve()
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=sys.argv[2],headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 out=[]
 for size in [(430,900),(360,740)]:
  for scenario in ['edge_left','edge_right','edge_top','edge_bottom']:
   p=b.new_page(viewport={'width':size[0],'height':size[1]},device_scale_factor=.75,has_touch=True,is_mobile=True)
   err=[];net=[]
   p.on('pageerror',lambda e:err.append(str(e)));p.on('request',lambda r:net.append(r.url) if not r.url.startswith(('file:','data:')) else None)
   p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:')) else r.abort())
   p.goto(html.as_uri());p.wait_for_function("document.querySelector('#parts').length===7")
   p.evaluate("""async()=>{window.m=await import('corner/tools/creative_corner/app.mjs');window.T=await import('corner/web/vendor/three/build/three.module.min.js');window.events=[];for(const type of ['pointerdown','pointermove','pointerup','pointercancel','click','gotpointercapture','lostpointercapture'])document.addEventListener(type,e=>events.push({type,id:e.pointerId,primary:e.isPrimary,pt:e.pointerType,target:e.target.id||e.target.tagName,x:e.clientX,y:e.clientY,actual:document.elementFromPoint(e.clientX,e.clientY)?.id||document.elementFromPoint(e.clientX,e.clientY)?.tagName}),true);window.state=()=>({rev:m.board.revision,n:m.board.list().length,head:m.board.historyDepth,preview:m.getPlacementPreview()?.valid??null,ghost:m.placementGhost.visible,feedback:m.getAppearanceFeedback(),gl:m.renderer.getContext().getError(),footer:document.querySelector('footer')?.textContent});}""")
   p.locator('#add').tap()
   pts=p.evaluate("""()=>{let a=[];for(const x of [3.2,-3.2,2.6,-2.6,0,1.8,-1.8])for(const z of [0,1.8,2.4,2.8,3.2,-2.2]){const r=document.querySelector('canvas').getBoundingClientRect(),v=new T.Vector3(x,.18,z).project(m.camera),xy=[r.left+(v.x+1)*r.width/2,r.top+(1-v.y)*r.height/2];if(document.elementFromPoint(...xy)===document.querySelector('canvas'))a.push(xy)}return a}""")
   for xy in pts:
    p.touchscreen.tap(*xy)
    if p.evaluate("m.getPlacementPreview()?.valid===true"):break
   assert p.evaluate("m.getPlacementPreview()?.valid===true"),size
   btn=p.locator('#confirm-placement');assert not btn.is_disabled()
   r=btn.bounding_box();center=[r['x']+r['width']/2,r['y']+r['height']/2]
   # Select a clear point over plain canvas far enough from confirm.
   outside=p.evaluate("""c=>{for(let y=80;y<innerHeight-140;y+=20)for(let x=30;x<innerWidth-20;x+=20)if(Math.hypot(x-c[0],y-c[1])>100&&document.elementFromPoint(x,y)?.tagName==='CANVAS')return [x,y]}""",center)
   assert outside
   for which in ['left','right','top','bottom']:
    if scenario=='edge_'+which:
     if which=='left':center=[r['x']+2,r['y']+r['height']/2];outside=[r['x']-2,r['y']+r['height']/2]
     elif which=='right':center=[r['x']+r['width']-2,r['y']+r['height']/2];outside=[r['x']+r['width']+2,r['y']+r['height']/2]
     elif which=='top':center=[r['x']+r['width']/2,r['y']+2];outside=[r['x']+r['width']/2,r['y']-2]
     else:center=[r['x']+r['width']/2,r['y']+r['height']-2];outside=[r['x']+r['width']/2,r['y']+r['height']+2]
   assert p.evaluate("xy=>document.elementFromPoint(...xy)?.closest('#confirm-placement')!==null",center),(scenario,center)
   assert p.evaluate("xy=>document.elementFromPoint(...xy)?.closest('#confirm-placement')===null",outside),(scenario,outside)
   state0=p.evaluate('state()');p.evaluate('events=[]')
   cdp=p.context.new_cdp_session(p)
   def touch(typ,pt=None):
    cdp.send('Input.dispatchTouchEvent',{'type':typ,'touchPoints':[] if pt is None else [{'x':pt[0],'y':pt[1],'radiusX':2,'radiusY':2,'id':1}]})
   if scenario.startswith('edge_'):touch('touchStart',center);touch('touchMove',outside);touch('touchEnd')
   elif scenario=='tap':touch('touchStart',center);touch('touchEnd')
   elif scenario=='drag_out':touch('touchStart',center);touch('touchMove',outside);touch('touchEnd')
   elif scenario=='cancel':touch('touchStart',center);touch('touchCancel')
   else:touch('touchStart',outside);touch('touchMove',center);touch('touchEnd')
   p.wait_for_timeout(300)
   state1=p.evaluate('state()')
   events=p.evaluate('events')
   out.append({'viewport':size,'scenario':scenario,'center':center,'outside':outside,'before':state0,'after':state1,'events':events,'errors':err,'external':net})
   p.close()
 print(json.dumps(out,ensure_ascii=False,indent=2));b.close()
