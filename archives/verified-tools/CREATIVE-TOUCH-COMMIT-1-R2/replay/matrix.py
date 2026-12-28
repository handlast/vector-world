"""Offline integration. Instrument rendering and real Web Audio, send native CDP inputs only."""
from pathlib import Path
import os, json, sys, hashlib, base64, io
from PIL import Image
from playwright.sync_api import sync_playwright
html,stage=sys.argv[1:]
def log(*items):print(json.dumps(items,ensure_ascii=False),flush=True)
probe="""async()=>{
 window.m=await import('corner/tools/creative_corner/app.mjs');
 window.T=await import('corner/web/vendor/three/build/three.module.min.js');
 window.btn=document.getElementById('confirm-placement');
 window.ev=[];window.frames=[];window.sounds=[];window.pcm=[];
 window.heads=new Map();
 window.state=()=>{let a=m.getAppearanceFeedback(),v=m.getPlacementPreview(),h=m.board.historyHead;
 if(!heads.has(h))heads.set(h,heads.size);
 return {rev:m.board.revision,count:m.board.list().length,depth:m.board.historyDepth,head:heads.get(h),
 plays:a.audioPlays,starts:sounds.length,audio:a.audioState,active:a.active,frames:frames.length,
 ghost:m.placementGhost.visible,valid:v?.valid??null,role:v?.part.role,gl:m.renderer.getContext().getError()}};
 for(let t of ['pointerdown','pointerup','pointercancel','lostpointercapture','gotpointercapture','click','blur','resize','keydown','keyup'])
 window.addEventListener(t,e=>{if((t==='blur'||t==='resize')&&e.target!==window)return;
 ev.push([t,e.pointerId,e.isTrusted,e.pointerType,e.target.closest?.('button')?.id||e.target.tagName,
 e.clientX==null?null:document.elementFromPoint(e.clientX,e.clientY)?.closest('button')?.id,e.detail,e.key,e.clientX,e.clientY,performance.now()])},true);
 const draw=m.renderer.render;
 m.renderer.render=function(...args){let f=m.getAppearanceFeedback();if(f.active)frames.push([m.board.revision,f.id,f.progress]);return draw.apply(this,args)};
 const start=OscillatorNode.prototype.start,connect=AudioNode.prototype.connect;
 OscillatorNode.prototype.start=function(...args){let x=start.apply(this,args);sounds.push([m.board.revision,this.type,this.context.state]);return x};
 AudioNode.prototype.connect=function(to,...args){
 if(to===this.context.destination){let c=this.context,t=c.createScriptProcessor(1024,1,1);
 window.tap=t;t.onaudioprocess=e=>{let a=e.inputBuffer.getChannelData(0),peak=Math.max(...a.map(Math.abs));if(peak>0)pcm.push([sounds.length,peak])};
 connect.call(this,t);connect.call(t,to)}
 return connect.call(this,to,...args)};
 window.points=()=>{let a=[];for(let x of [3.2,-3.2,2.6,-2.6,0,1.8,-1.8])for(let z of [0,1.8,2.4,2.8,3.2,-2.2]){
 let v=new T.Vector3(x,.18,z).project(m.camera),xy=[(v.x+1)*innerWidth/2,(1-v.y)*innerHeight/2];
 if(document.elementFromPoint(...xy)?.tagName==='CANVAS')a.push(xy)}return a};
 window.geometry=async g=>Promise.all(['position','normal','aCol','aUv','aSem','index'].map(async k=>{
 const a=(k==='index'?g.index:g.attributes[k]).array;
 return [...new Uint8Array(await crypto.subtle.digest('SHA-256',a))].map(v=>v.toString(16).padStart(2,'0')).join('')}));
 window.image=()=>{m.renderer.render(m.platform.parent,m.camera);return m.renderer.domElement.toDataURL()};
 let gl=m.renderer.getContext();return [gl.getParameter(gl.VERSION),gl.getParameter(gl.getExtension('WEBGL_debug_renderer_info').UNMASKED_RENDERER_WEBGL),devicePixelRatio]
}"""
keys=['rev','count','depth','head','plays','starts','frames']
def test(b,size):
 ctx=b.new_context(viewport=dict(width=size[0],height=size[1]),device_scale_factor=.75,has_touch=True,is_mobile=True)
 p=ctx.new_page()
 p.set_default_timeout(90000)
 errors=[]
 p.on('pageerror',lambda e:errors.append(str(e)))
 p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:')) else (errors.append(r.request.url),r.abort()))
 p.goto(Path(html).resolve().as_uri())
 p.wait_for_function("document.querySelector('#parts').length===7")
 js=p.evaluate
 log(stage,size,b.version,js(probe))
 d=p.context.new_cdp_session(p)
 def touch(kind,*pts):
  d.send('Input.dispatchTouchEvent',{'type':'touch'+kind,'touchPoints':[dict(x=x,y=y,id=i+1,radiusX=2,radiusY=2) for i,(x,y) in enumerate(pts)]})
 def start(*pts):touch('Start',*pts)
 def end():touch('End')
 def aim():
  if js("document.getElementById('add').getAttribute('aria-pressed')!=='true'"):p.tap('#add')
  for xy in js('points()'):
   p.touchscreen.tap(*xy)
   if js("m.getPlacementPreview()?.valid && !btn.disabled"):return
  raise AssertionError(js('state()'))
 def reset():
  p.tap('#undo');aim()
 def begin():
  return js('ev=[];state()')
 def check(name,pre,positive=False,mute=False):
  if positive:
   p.wait_for_function('!m.getAppearanceFeedback().active')
   if not mute:p.wait_for_function('pcm.some(a=>a[0]===sounds.length)',timeout=5000)
  p.wait_for_timeout(100)
  post,events,osc,peaks,frames=js('''[state(),ev,sounds.slice(%d),pcm.filter(a=>a[0]>%d),frames.slice(%d)]'''%(pre['starts'],pre['starts'],pre['frames']))
  log(name,pre,post,events,osc,peaks,frames)
  assert not errors and not post['gl'] and not post['active'],errors
  assert all(t[2] for t in events) and events
  for k in keys:
   if k=='head' and positive:assert post[k]!=pre[k];continue
   if k=='frames' and positive:assert any(0<f[2]<1 for f in frames);continue
   assert post[k]-pre[k]==int(positive and not (mute and k in ['starts','plays'])),(name,k,pre,post)
  assert bool(peaks)==(positive and not mute) and all(0<a[1]<=.25 for a in peaks)
  if positive:
   assert js('JSON.stringify(m.board.get(m.selected).part)===JSON.stringify(expected) && m.manual.geometry===m.baked.geometry')
   assert not post['ghost']
  return events
 def positive(name,mode='tap',xy=None,mute=False):
  pre=begin()
  assert pre['valid'] and js('window.expected=m.getPlacementPreview().part;!btn.disabled')
  if mode=='mouse':p.mouse.click(*center)
  elif mode in ('Space','Enter'):p.locator('#confirm-placement').press(mode)
  else:start(xy or center);end()
  trace=check(name,pre,True,mute)
  if mode in ('Space','Enter'):assert any(t[0]=='click' and t[6]==0 for t in trace)
  else:assert any(t[0]=='pointerup' and t[3]==('mouse' if mode=='mouse' else 'touch') and t[4]==t[5]=='confirm-placement' for t in trace)
 def coords():
  r=p.locator('#confirm-placement').bounding_box()
  x,y=r['x']+r['width']/2,r['y']+r['height']/2
  return [x,y],[([x+dx*(r['width']/2-2),y+dy*(r['height']/2-2)],[x+dx*(r['width']/2+2),y+dy*(r['height']/2+2)]) for dx,dy in [(-1,0),(1,0),(0,-1),(0,1)]]
 def snap(label):
  url=js('image()')
  rgb=Image.open(io.BytesIO(base64.b64decode(url.split(',')[1]))).convert('RGBA')
  info=js('async()=>({board:m.board.list(),manual:await geometry(m.manual.geometry),ghost:m.placementGhost.visible?await geometry(m.placementGhost.geometry):null,preview:m.getPlacementPreview(),camera:m.camera.matrixWorld.toArray(),selected:m.selected})')
  log('snapshot',label,hashlib.sha256(rgb.tobytes()).hexdigest(),hashlib.sha256(json.dumps(info,sort_keys=True).encode()).hexdigest(),info['manual'],info['ghost'])
 p.tap('#menu summary');p.tap('#material-sound');p.tap('#menu summary')
 aim()
 center,edges=coords()
 if size!=(390,844):
  for k,(inside,outside) in enumerate(edges):
   pre=begin();start(inside);touch('Move',outside);end()
   events=check('outside-'+str(k),pre)
   assert any(t[0]=='pointerup' and t[4]=='confirm-placement' and not t[5] for t in events)
   assert js('m.getPlacementPreview()?.valid') and not js('pcm.length')
  positive('edge-recover',xy=edges[0][0])
 else:
  snap('preview')
  positive('center')
  snap('placed')
  if stage=='B':
   reset()
   p.locator('#confirm-placement').focus()
   pre=begin()
   p.keyboard.down('Space')
   original=js('m.getPlacementPreview().spec.origin')
   for point in js('points()'):
    p.mouse.move(*point)
    if js("m.getPlacementPreview()?.valid") and js("m.getPlacementPreview().spec.origin")!=original:break
   assert js("m.getPlacementPreview()?.valid && document.activeElement===btn") and js("m.getPlacementPreview().spec.origin")!=original
   p.keyboard.up('Space')
   check('held-space-new-preview',pre)
   for label in ['blur','cancel','capture-lost','second-touch','mouse-out','mixed-contact','right-click','touch-outside-start','long-out','new-material','same-material-again','resize','escape','invalid']:
    if label=='invalid':
     for x,y in js("""()=>{let a=[];for(let y=70;y<300;y+=45)for(let x=22;x<innerWidth-15;x+=70)if(document.elementFromPoint(x,y)?.tagName==='CANVAS')a.push([x,y]);return a}"""):
      p.touchscreen.tap(x,y)
      if js('m.getPlacementPreview()?.valid===false && btn.disabled'):break
     assert js('m.getPlacementPreview()?.valid===false && btn.disabled')
    if label=='blur':js("window.frameEl=document.createElement('iframe');frameEl.style='position:fixed;left:0;top:0;width:1px;height:1px';document.body.append(frameEl)");p.wait_for_timeout(200);aim()
    pre=begin();inside,outside=edges[0]
    assert pre['valid']==(label!='invalid'),(label,pre)
    if label=='mouse-out':
     p.mouse.move(*inside);p.mouse.down();p.mouse.move(*outside);p.mouse.up()
    elif label=='right-click':p.mouse.click(*center,button='right')
    elif label=='touch-outside-start':
     start(outside);touch('Move',inside);end()
    else:
     start(center)
     if label=='cancel':touch('Cancel')
     else:
      if label=='capture-lost':
       touch('Move',[center[0]+2,center[1]])
       js("let id=ev.find(t=>t[0]==='pointerdown')[1];if(!btn.hasPointerCapture(id))throw Error('capture');btn.releasePointerCapture(id)")
      if label=='second-touch':start(center,[center[0]+14,center[1]])
      if label=='mixed-contact':p.mouse.click(*center)
      if label=='long-out':touch('Move',[center[0],center[1]-105])
      if label=='escape':p.keyboard.press('Escape')
      if label=='resize':
       p.set_viewport_size(dict(width=396,height=844));p.wait_for_timeout(200)
      if label=='blur':
       js("frameEl.contentWindow.focus()");p.wait_for_timeout(120)
       assert js("ev.some(t=>t[0]==='blur' && t[2])"),js("ev")
      if label in ('new-material','same-material-again'):
       p.locator('[data-role=wood]').press('Enter')
       assert js("state().role==='wood'")
       if label=='same-material-again':p.locator('[data-role=tile]').press('Enter')
      end()
      if label=='blur':js('frameEl.remove();window.focus()')
    trace=check(label,pre)
    if label=='capture-lost':assert [e[0] for e in trace].index('lostpointercapture')<[e[0] for e in trace].index('pointerup')
    if label=='second-touch':assert len({e[1] for e in trace if e[0]=='pointerdown'})==2
    if label in ('blur','resize'):assert any(t[0]==label for t in trace)
    if label=='resize':p.set_viewport_size(dict(width=390,height=844));p.wait_for_timeout(200)
    if label=='new-material':p.locator('[data-role=tile]').press('Enter')
    if not js("m.getPlacementPreview()?.valid"):aim()
    center,edges=coords()
   for i,(pt,_) in enumerate(edges):
    positive('inside-'+str(i),xy=pt);reset()
   for mode in ('mouse','Space','Enter'):
    positive(mode,mode);reset()
   p.tap('#menu summary');p.tap('#sound');p.tap('#menu summary')
   positive('mute',mute=True)
   # Undo through the native shortcut while a second preview is held.
   aim();center,edges=coords();before=begin();start(center);p.keyboard.press('Control+z');pre=js('state()')
   assert pre['rev']==before['rev']+1 and pre['depth']==before['depth']-1 and pre['head']!=before['head']
   end();check('undo-under-press',pre)
 assert not errors,errors
 log('PASS',size,errors);ctx.close()
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=os.environ['CHROME'],headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 for size in ([(390,844),(430,900),(360,740)] if stage=='B' else [(390,844)]):test(b,size)
 b.close()
