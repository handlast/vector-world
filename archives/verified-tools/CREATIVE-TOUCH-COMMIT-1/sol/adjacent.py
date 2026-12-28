from pathlib import Path
from playwright.sync_api import sync_playwright
import json,hashlib,base64,io
from PIL import Image
root=Path(__file__).resolve().parent
import os
src=Path(os.environ['TOUCH_RUN']).resolve()
exe=Path(os.environ['CHROME']).resolve()
def log(k,v):print(k,json.dumps(v,ensure_ascii=False),flush=True)
def page(b,baseline=False):
 p=b.new_page(viewport={'width':414,'height':896},has_touch=True,is_mobile=True,device_scale_factor=.5)
 p.set_default_timeout(90000);err=[];net=[]
 p.on('pageerror',lambda e:err.append(str(e)));p.on('request',lambda r:net.append(r.url) if not r.url.startswith(('file:','data:')) else None);p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:')) else r.abort())
 p.goto((src/('baseline.html' if baseline else 'out/Vector-World-Corner.html')).as_uri());p.wait_for_function("document.querySelector('#parts').length===7")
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
  assert_result(p,pre,'touch-reenter-valid',1)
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

with sync_playwright() as w:
 b=w.chromium.launch(executable_path=str(exe),headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 for old in [True,False]:
  p,err,net=page(b,old);d=p.context.new_cdp_session(p)
  aim(p);r=p.locator('#cancel-placement').bounding_box();x=r['x']+r['width']/2;y=r['y']
  inside=[x,y+2];outside=[x,y-2]
  assert p.evaluate("xy=>document.elementFromPoint(...xy)?.closest('#cancel-placement')!==null",inside)
  assert p.evaluate("xy=>document.elementFromPoint(...xy)?.closest('#cancel-placement')===null",outside)
  pre=invoke_state(p);touch(d,'Start',[inside]);touch(d,'Move',[outside]);touch(d,'End');p.wait_for_timeout(150)
  st=p.evaluate('state()');tr=p.evaluate('trace')
  log('base cancel edge' if old else 'candidate cancel edge',{'pre':{k:v for k,v in pre.items() if k not in ('preview','rotation')},'post':{k:v for k,v in st.items() if k not in ('preview','rotation')},'trace':tr})
  assert st['revision']==pre['revision'] and st['plays']==pre['plays']
  if not st['valid']:aim(p)
  # Keyboard auto-repeat on camera toggle: actual browser key events, no injection.
  p.locator('#camera-tool').focus();p.evaluate('trace=[]')
  before=p.evaluate('m.getRotationPreview().cameraMode')
  p.keyboard.down('Enter');first=p.evaluate('m.getRotationPreview().cameraMode')
  p.keyboard.down('Enter');second=p.evaluate('m.getRotationPreview().cameraMode')
  p.keyboard.down('Enter');third=p.evaluate('m.getRotationPreview().cameraMode')
  p.keyboard.up('Enter')
  log('base held Enter' if old else 'candidate held Enter',{'cameraStates':[before,first,second,third],'trace':p.evaluate('trace')})
  assert not err and not net
  p.close()
 b.close()
