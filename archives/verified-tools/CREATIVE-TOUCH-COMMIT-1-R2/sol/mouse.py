from pathlib import Path
from playwright.sync_api import sync_playwright
import json,hashlib,base64,io
from PIL import Image
root=Path(__file__).resolve().parent
import os
src=Path(os.environ['TOUCH_R2_INPUTS']).resolve()
exe=Path(os.environ['CHROME']).resolve()
def log(k,v):print(k,json.dumps(v,ensure_ascii=False),flush=True)
def page(b,baseline=False):
 p=b.new_page(viewport={'width':393,'height':852},has_touch=True,is_mobile=True,device_scale_factor=.5)
 p.set_default_timeout(90000);err=[];net=[]
 p.on('pageerror',lambda e:err.append(str(e)));p.on('request',lambda r:net.append(r.url) if not r.url.startswith(('file:','data:')) else None);p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:')) else r.abort())
 p.goto((src/('out/Vector-World-Corner.html' if baseline else 'out-r2/Vector-World-Corner.html')).as_uri());p.wait_for_function("document.querySelector('#parts').length===7")
 p.evaluate("""async()=>{window.m=await import('corner/tools/creative_corner/app.mjs');window.T=await import('corner/web/vendor/three/build/three.module.min.js');
 window.trace=[];window.starts=[];window.frames=[];window.heads=new Map();
 for(const name of ['pointerdown','pointerup','pointercancel','gotpointercapture','lostpointercapture','click','keydown','keyup'])window.addEventListener(name,e=>trace.push({name,id:e.pointerId,kind:e.pointerType,trusted:e.isTrusted,button:e.button,key:e.key,repeat:e.repeat,detail:e.detail,x:e.clientX,y:e.clientY,target:e.target.closest?.('button')?.id||e.target.tagName,hit:document.elementFromPoint(e.clientX??-1,e.clientY??-1)?.closest?.('button')?.id||null}),true);
 const start=OscillatorNode.prototype.start;OscillatorNode.prototype.start=function(...a){let r=start.apply(this,a);starts.push({rev:m.board.revision,state:this.context.state,type:this.type});return r};
 const render=m.renderer.render;m.renderer.render=function(...a){const f=m.getAppearanceFeedback();if(f.active)frames.push([m.board.revision,f.id,f.progress]);return render.apply(this,a)};
 window.state=()=>{let f=m.getAppearanceFeedback(),v=m.getPlacementPreview(),h=m.board.historyHead,r=m.getRotationPreview();if(!heads.has(h))heads.set(h,heads.size);return {revision:m.board.revision,parts:m.board.list().length,depth:m.board.historyDepth,head:heads.get(h),plays:f.audioPlays,starts:starts.length,frames:frames.length,active:f.active,valid:v?.valid??null,ghost:m.placementGhost.visible,preview:v?.part??null,rotation:r,gl:m.renderer.getContext().getError(),audio:f.audioState}};
 window.hash=async a=>[...new Uint8Array(await crypto.subtle.digest('SHA-256',a))].map(v=>v.toString(16).padStart(2,'0')).join('');
 window.geo=async g=>Promise.all([...['position','normal','aCol','aUv','aSem'].map(k=>hash(g.attributes[k].array)),hash(g.index.array)]);
 window.snap=async()=>({board:m.board.list(),manual:await geo(m.baked.geometry),revision:m.board.revision,depth:m.board.historyDepth,selected:m.selected,cam:m.camera.matrixWorld.toArray(),city:await Promise.all(m.city.blockBatches.map(b=>geo(b.mesh.geometry)))});
 window.points=()=>{let a=[];for(let x of [3.2,-3.2,2.6,-2.6,0,1.8,-1.8])for(let z of [0,1.8,2.4,2.8,3.2,-2.2]){let v=new T.Vector3(x,.18,z).project(m.camera),xy=[(v.x+1)*innerWidth/2,(1-v.y)*innerHeight/2];if(document.elementFromPoint(...xy)?.tagName==='CANVAS')a.push(xy)}return a};}""")
 return p,err,net
def center(p,id):
 r=p.locator(id).bounding_box();return [r['x']+r['width']/2,r['y']+r['height']/2]
def touch(d,k,pts=[]):
 d.send('Input.dispatchTouchEvent',dict(type='touch'+k,touchPoints=[dict(x=x,y=y,radiusX=2,radiusY=2,id=i+1) for i,(x,y) in enumerate(pts)]))
def aim(p):
 if p.locator('#add').get_attribute('aria-pressed')!='true':p.tap('#add')
 for xy in p.evaluate('points()'):
  p.touchscreen.tap(*xy)
  if p.evaluate('m.getPlacementPreview()?.valid && !document.getElementById("confirm-placement").disabled'):return xy
 raise AssertionError(p.evaluate('state()'))
def opt(p,option):
 p.tap('#menu summary');p.tap(option);p.tap('#menu summary')
def invoke_state(p):
 p.evaluate('trace=[]')
 return p.evaluate('state()')
def assert_result(p,pre,tag,delta=0,preserve=True):
 p.wait_for_function('!m.getAppearanceFeedback().active');p.wait_for_timeout(100)
 st=p.evaluate('state()');trace=p.evaluate('trace')
 for k in ['revision','parts','depth','plays','starts']:
  assert st[k]==pre[k]+delta,(tag,k,pre,st,trace)
 if delta:
  assert st['head']!=pre['head'] and st['frames']>pre['frames'] and p.evaluate('m.manual.geometry===m.baked.geometry')
  assert p.evaluate('m.board.get(m.selected).part')==pre['preview']
 else:
  assert st['head']==pre['head'] and st['frames']==pre['frames']
  if preserve:assert st['preview']==pre['preview'] and st['ghost']==pre['ghost']
 assert st['gl']==0,st
 log(tag,{'post':{k:v for k,v in st.items() if k not in ('preview','rotation')},'trace':trace})
 return st
def shot(p,name):
 data=base64.b64decode(p.evaluate("()=>{m.renderer.render(m.platform.parent,m.camera);return m.renderer.domElement.toDataURL()}").split(',')[1]);(root/(name+'.png')).write_bytes(data);return hashlib.sha256(Image.open(io.BytesIO(data)).convert('RGBA').tobytes()).hexdigest()
def run(b,baseline=False):
 p,err,net=page(b,baseline);d=p.context.new_cdp_session(p)
 opt(p,'#material-sound')
 aim(p)
 initial=p.evaluate('snap()');initial_px=shot(p,'base-preview' if baseline else 'candidate-preview')
 c=center(p,'#confirm-placement')
 r=p.locator('#confirm-placement').bounding_box()
 # Both versions test same actual button left edge slip. Candidate rejects; prior miscommits.
 inside=[r['x']+1,c[1]];outside=[r['x']-4,c[1]]
 pre=invoke_state(p);touch(d,'Start',[inside]);touch(d,'Move',[outside]);touch(d,'End')
 assert_result(p,pre,'base-edge' if baseline else 'candidate-edge',1 if baseline else 0)
 if baseline:
  p.tap('#undo');aim(p)
 else:
  # Crossing into cancel button under pointer capture must neither confirm nor cancel; no latent action.
  pre=invoke_state(p);touch(d,'Start',[c]);touch(d,'Move',[center(p,'#cancel-placement')]);touch(d,'End')
  assert_result(p,pre,'touch-cross-into-cancel')
  # Mouse button edge slip, including pointer captured and native click irrelevant.
  pre=invoke_state(p);p.mouse.move(*inside);p.mouse.down();p.mouse.move(*outside);p.mouse.up()
  assert_result(p,pre,'mouse-edge-release')
  # User moves far away, then returns to the same button and releases. Allowed same source.
  pre=invoke_state(p);touch(d,'Start',[c]);touch(d,'Move',[[c[0],c[1]-100]]);touch(d,'Move',[c]);touch(d,'End')
  assert_result(p,pre,'touch-large-drag-browser-cancel',0)
  pre=invoke_state(p);touch(d,'Start',[inside]);touch(d,'Move',[outside]);touch(d,'Move',[inside]);touch(d,'End');assert_result(p,pre,'touch-short-reenter-valid',1)
  p.tap('#undo');aim(p);c=center(p,'#confirm-placement')
  # Physical cancellation path and retry.
  pre=invoke_state(p);touch(d,'Start',[c]);touch(d,'Cancel')
  assert_result(p,pre,'cancel-by-platform')
  # Actual pointer held, change preview size through keyboard UI. Then same button released.
  # Keep held pointer and use keyboard focus on accessible control (may cancel through focus or source).
  pre=invoke_state(p);touch(d,'Start',[c]);p.locator('[data-role=metal]').press('Enter')
  changed=p.evaluate('state()');assert changed['preview']['role']=='metal'
  touch(d,'End')
  assert_result(p,pre,'held-confirm-material-change',preserve=False)
  # Return tile, new independent confirmation.
  p.locator('[data-role=tile]').press('Enter');aim(p);c=center(p,'#confirm-placement')
  # Mouse press from outside into confirm region does not acquire a valid transaction.
  r=p.locator('#confirm-placement').bounding_box();inside=[r['x']+2,c[1]];outside=[r['x']-2,c[1]]
  pre=invoke_state(p);p.mouse.move(*outside);p.mouse.down();p.mouse.move(*inside);p.mouse.up()
  assert_result(p,pre,'mouse-outside-origin')
  # Hold confirmation while a second true touch targets another visible ground point: no extra placement.
  pre=invoke_state(p);touch(d,'Start',[c]);xy=p.evaluate('points()[0]');touch(d,'Start',[c,xy]);touch(d,'End')
  assert_result(p,pre,'second-contact-canvas',preserve=False)
  if not p.evaluate('m.getPlacementPreview()?.valid'):aim(p)
 # final intended actual placement
 aim(p)
 pre=invoke_state(p)
 # save the actual expected source, no board injection
 touch(d,'Start',[center(p,'#confirm-placement')]);touch(d,'End')
 assert_result(p,pre,'base-valid' if baseline else 'candidate-valid',1)
 finale=p.evaluate('snap()');final_px=shot(p,'base-built' if baseline else 'candidate-built')
 assert not err and not net,(err,net)
 p.close();return initial,initial_px,finale,final_px

def unchanged(p,pre,tag,ghost=None,valid=None,new_preview=None):
 p.wait_for_timeout(100);st=p.evaluate('state()');tr=p.evaluate('trace')
 for k in ['revision','parts','depth','head','plays','starts','frames']:
  assert st[k]==pre[k],(tag,k,pre,st,tr)
 if ghost is None:ghost=pre['ghost']
 if valid is None:valid=pre['valid']
 assert st['ghost']==ghost and st['valid']==valid,(tag,st,tr)
 if ghost:assert st['preview']==(new_preview if new_preview is not None else pre['preview']),tag
 assert st['gl']==0
 log(tag,{'post':{k:v for k,v in st.items() if k not in ('preview','rotation')},'trace':tr})
 return st
def activate_red(p):
 # Actual ray on non-horizontal city face; aim to make red preview with disabled confirm.
 xy=None
 for y in range(72,310,35):
  for x in range(20,375,60):
   if not p.evaluate('xy=>document.elementFromPoint(...xy)?.tagName==="CANVAS"',[x,y]):continue
   p.touchscreen.tap(x,y)
   if p.evaluate("m.getPlacementPreview()?.valid===false && document.querySelector('#confirm-placement').disabled && m.placementGhost.visible"):xy=[x,y];break
  if xy:break
 assert xy,p.evaluate('state()')
 return xy
def run_r2(b,old):
 p,err,net=page(b,old);d=p.context.new_cdp_session(p)
 opt(p,'#material-sound');aim(p)
 p.evaluate("""()=>{window.defaults=[];window.addEventListener('keydown',e=>defaults.push([e.key,e.repeat,e.defaultPrevented,e.isTrusted]));}""")
 # Exact prior failure, same actual button-edge direction, independent viewport.
 c=center(p,'#cancel-placement');r=p.locator('#cancel-placement').bounding_box()
 inside=[c[0],r['y']+2];outside=[c[0],r['y']-2]
 assert p.evaluate("xy=>!!document.elementFromPoint(...xy)?.closest('#cancel-placement')",inside)
 assert not p.evaluate("xy=>!!document.elementFromPoint(...xy)?.closest('#cancel-placement')",outside)
 pre=invoke_state(p);touch(d,'Start',[inside]);touch(d,'Move',[outside]);touch(d,'End')
 if not old:unchanged(p,pre,'R2 cancel slip')
 if old:
  st=p.evaluate('state()');assert st['revision']==pre['revision'] and st['starts']==pre['starts'] and not st['ghost'] and st['valid'] is None
  log('R1 cancel slip',{'post':{k:v for k,v in st.items() if k not in ('preview','rotation')},'trace':p.evaluate('trace')});aim(p)
 p.locator('#camera-tool').focus();p.evaluate('trace=[];defaults=[]')
 seq=[p.evaluate('m.getRotationPreview().cameraMode')]
 for _ in range(3):p.keyboard.down('Enter');seq.append(p.evaluate('m.getRotationPreview().cameraMode'))
 p.keyboard.up('Enter');trace=p.evaluate('trace');defs=p.evaluate('defaults')
 log('R1 held Enter' if old else 'R2 held Enter',{'camera':seq,'defaults':defs,'trace':trace})
 assert seq==([False,True,False,True] if old else [False,True,True,True])
 assert [x[2] for x in defs]==([False]*3 if old else [False,True,True]) and all(x[3] for x in defs)
 if old:
  assert not err and not net;p.close();return
 # New physical key release and press/touch/mouse alternate without time cooldown.
 p.keyboard.press('Enter');assert not p.evaluate('m.getRotationPreview().cameraMode')
 p.locator('#camera-tool').tap();assert p.evaluate('m.getRotationPreview().cameraMode')
 p.locator('#camera-tool').click();assert not p.evaluate('m.getRotationPreview().cameraMode')
 # While Space held on cancel, make a different actual canvas preview via mouse, keep focus.
 aim(p);p.locator('#cancel-placement').focus();pre=invoke_state(p);p.keyboard.down('Space')
 changed=False
 for xy in p.evaluate('points()'):
  p.mouse.move(*xy)
  st=p.evaluate('state()')
  if st['valid'] and st['preview']!=pre['preview']:
   changed=True;break
 assert changed and p.evaluate("document.activeElement.id==='cancel-placement'")
 expected=p.evaluate('state().preview');p.keyboard.up('Space')
 unchanged(p,pre,'R2 held Space with new source refuses cancel',new_preview=expected)
 # User can cancel red preview, confirm is disabled. Slip outside cancellation must preserve red.
 aim(p);xy=activate_red(p);log('actual red invalid anchor',xy)
 pre=invoke_state(p);r=p.locator('#cancel-placement').bounding_box();c=center(p,'#cancel-placement')
 inside=[r['x']+2,c[1]];outside=[r['x']-2,c[1]]
 assert p.evaluate("xy=>!!document.elementFromPoint(...xy)?.closest('#cancel-placement')",inside)
 assert not p.evaluate("xy=>!!document.elementFromPoint(...xy)?.closest('#cancel-placement')",outside)
 touch(d,'Start',[inside]);touch(d,'Move',[outside]);touch(d,'End')
 unchanged(p,pre,'R2 red preview cancel-slip',ghost=True,valid=False)
 pre=invoke_state(p);p.locator('#cancel-placement').tap();st=p.evaluate('state()')
 assert st['revision']==pre['revision'] and st['head']==pre['head'] and not st['ghost'] and st['valid'] is None and st['starts']==pre['starts'] and st['frames']==pre['frames']
 log('R2 intentionally cancels invalid red preview',{'post':{k:v for k,v in st.items() if k not in ('preview','rotation')},'trace':p.evaluate('trace')})
 # Valid cancel even camera mode has disabled confirm.
 aim(p);p.locator('#camera-tool').tap();assert p.evaluate("m.getRotationPreview().cameraMode && document.querySelector('#confirm-placement').disabled")
 pre=invoke_state(p);p.locator('#cancel-placement').click();st=p.evaluate('state()')
 assert st['revision']==pre['revision'] and st['head']==pre['head'] and not st['ghost'] and not st['rotation']['cameraMode'] and st['starts']==pre['starts'] and st['frames']==pre['frames']
 log('R2 intentional cancel while camera mode active',{'post':{k:v for k,v in st.items() if k not in ('preview','rotation')},'trace':p.evaluate('trace')})
 # Subsequent real building must still work. Verify exact preview source/one actual sound/one edit.
 aim(p);pre=invoke_state(p);p.locator('#confirm-placement').tap();assert_result(p,pre,'R2 legal place after multiple cancel variants',1)
 px=shot(p,'R2-placed');log('R2 placed pixel',px)
 assert not err and not net,(err,net);p.close()

with sync_playwright() as w:
 b=w.chromium.launch(executable_path=str(exe),headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 for old in [True,False]:
  p,err,net=page(b,old);aim(p)
  r=p.locator('#cancel-placement').bounding_box();c=center(p,'#cancel-placement')
  inside=[c[0],r['y']+2];outside=[c[0],r['y']-2]
  pre=invoke_state(p);p.mouse.move(*inside);p.mouse.down();p.mouse.move(*outside);p.mouse.up()
  unchanged(p,pre,'R1 mouse cancel slip' if old else 'R2 mouse cancel slip')
  # Real keyboard normal activation must still be possible.
  pre=invoke_state(p);p.locator('#cancel-placement').press('Space');st=p.evaluate('state()')
  assert not st['ghost'] and st['valid'] is None and st['revision']==pre['revision'] and st['head']==pre['head'] and st['starts']==pre['starts'] and st['frames']==pre['frames']
  log('R1 valid space cancel' if old else 'R2 valid space cancel',{'post':{k:v for k,v in st.items() if k not in ('preview','rotation')},'trace':p.evaluate('trace')})
  assert not err and not net;p.close()
 b.close()
