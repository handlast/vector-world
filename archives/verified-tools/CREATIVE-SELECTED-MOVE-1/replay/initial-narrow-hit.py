import json,sys,math
from pathlib import Path
from playwright.sync_api import sync_playwright
html=Path(sys.argv[1]).resolve()
out=[]
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=sys.argv[2],headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 for size,mobile,target in [((1280,800),False,'柜台'),((1280,800),False,'背板'),((430,900),True,'柜台'),((360,740),True,'背板')]:
  if size[0]!=360:continue
  p=b.new_page(viewport={'width':size[0],'height':size[1]},device_scale_factor=.75,has_touch=mobile,is_mobile=mobile)
  err=[];net=[];p.on('pageerror',lambda e:err.append(str(e)));p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:')) else r.abort());p.on('request',lambda r:net.append(r.url) if not r.url.startswith(('file:','data:')) else None)
  p.goto(html.as_uri());p.wait_for_function("document.querySelector('#parts').length===7")
  p.evaluate("""async()=>{window.m=await import('corner/tools/creative_corner/app.mjs');window.T=await import('corner/web/vendor/three/build/three.module.min.js');window.state=async()=>{let g=m.baked.geometry,hash=async a=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',a))).map(v=>v.toString(16).padStart(2,'0')).join('');return {rev:m.board.revision,depth:m.board.historyDepth,selected:m.selected,records:await hash(new TextEncoder().encode(JSON.stringify(m.board.list()))),source:m.board.get(m.selected).part,geometry:await Promise.all(['position','normal','aCol','aUv','aSem','index'].map(k=>hash((k==='index'?g.index:g.attributes[k]).array))),camera:m.camera.position.toArray(),quat:m.camera.quaternion.toArray(),gl:m.renderer.getContext().getError(),footer:document.querySelector('footer').textContent}};window.anchor=name=>{let id='corner/'+name,g=m.baked.geometry,idx=g.index,p=g.attributes.position,r=document.querySelector('canvas').getBoundingClientRect();for(let i=0;i<g.drawRange.count;i+=3){if(m.baked.memberAt({faceIndex:i/3})!==id)continue;let pt=new T.Vector3();for(let j=i;j<i+3;j++)pt.add(new T.Vector3().fromBufferAttribute(p,idx.getX(j)));pt.multiplyScalar(1/3);let q=pt.clone().project(m.camera),x=(q.x+1)*r.width/2,y=(1-q.y)*r.height/2;let dx=x+55<r.width-10?55:-55,dy=-25;if(![[x,y],[x+dx,y+dy]].every(([a,b])=>document.elementFromPoint(a,b)?.tagName==='CANVAS'))continue;const ray=new T.Raycaster();ray.setFromCamera(new T.Vector2(2*x/r.width-1,1-2*y/r.height),m.camera);const hit=ray.intersectObjects([m.manual,m.platform],false)[0];if(hit?.object===m.manual&&m.baked.memberAt(hit)===id)return {x,y,dx,dy,hit:m.baked.memberAt(hit),world:hit.point.toArray()}}return null};}""")
  # Select via actual tool, then click a true visible projected triangle from the target.
  p.locator('#advanced summary').click();p.locator('#parts').select_option('corner/'+target);p.locator('#advanced summary').click()
  pos=p.evaluate('anchor',target)
  assert pos, (size,target)
  x,y,dx,dy=[pos[k] for k in ['x','y','dx','dy']]
  p.evaluate("window.t=[];for(let k of ['pointerdown','pointerup','click'])window.addEventListener(k,e=>t.push([k,e.target.id||e.target.tagName,e.target.closest?.('button')?.id,e.clientX,e.clientY,document.elementFromPoint(e.clientX,e.clientY)?.id]),true)")
  if mobile:p.touchscreen.tap(x,y)
  else:p.mouse.click(x,y)
  a=p.evaluate('state()')
  assert a['selected']=='corner/'+target

  print('point',pos,'events/control',p.evaluate('[t,m.getRotationPreview(),m.getSelectedControlsLayout(),document.querySelector("footer").textContent]'))
  print('rotation panel',p.locator('#rotation-panel').is_visible())
  if p.evaluate('m.getRotationPreview().open'):p.tap('#rotation-cancel')
  key=p.locator('#move-selected'); (key.tap if mobile else key.click)()
  assert key.get_attribute('aria-pressed')=='true'
  if mobile:
   c=p.context.new_cdp_session(p)
   def touch(typ,pt=None):c.send('Input.dispatchTouchEvent',{'type':typ,'touchPoints':[] if pt is None else [{'x':pt[0],'y':pt[1],'id':1,'radiusX':2,'radiusY':2}]})
   touch('touchStart',(x,y));touch('touchMove',(x+dx/2,y+dy/2));touch('touchMove',(x+dx,y+dy));mid=p.evaluate('m.getMovePreview()');touch('touchEnd')
  else:
   p.mouse.move(x,y);p.mouse.down();p.mouse.move(x+dx,y+dy,steps=5);mid=p.evaluate('m.getMovePreview()');p.mouse.up()
  p.wait_for_timeout(150);after=p.evaluate('state()')

  print(size,target,after['rev'],after['footer'],mid and mid['origin'],a['camera']==after['camera'],err,net,flush=True)
  if size[0]==430:p.screenshot(path='probe.png')
  p.close()
 b.close()
