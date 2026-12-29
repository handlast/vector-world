"""Real selected-parent gestures. No game command is invoked by the harness."""
from pathlib import Path
from common import *
from joint import stage
import base64,sys,math
def log(*x):print(json.dumps(x,ensure_ascii=False),flush=True)
probe="""async()=>{
 window.m=await import('corner/tools/creative_corner/app.mjs');
 window.T=await import('corner/web/vendor/three/build/three.module.min.js');
 window.bake=await import('corner/tools/creative_corner/creative_material_consumer.mjs');
 window.mt=await import('corner/tools/creative_corner/manual_tilt.mjs');
 window.c=m.renderer.domElement;window.btn=document.getElementById('move-selected');
 window.moves=[];window.starts=0;window.motion=0;window.heads=new Map();window.blurs=0;
 const osc=OscillatorNode.prototype.start,render=m.renderer.render;
 OscillatorNode.prototype.start=function(...args){let r=osc.apply(this,args);starts++;return r};
 m.renderer.render=function(...args){if(m.getAppearanceFeedback().active)motion++;return render.apply(this,args)};
 for(const k of ['pointerdown','pointermove','pointerup','pointercancel','lostpointercapture','gotpointercapture','click','keydown','keyup'])
 window.addEventListener(k,e=>moves.push([k,e.pointerId,e.pointerType,e.isTrusted,e.target.closest?.('button')?.id||e.target.tagName,e.clientX,e.clientY,e.key]),true);
 window.addEventListener('blur',e=>{if(e.isTrusted)blurs++});
 window.hash=async a=>[...new Uint8Array(await crypto.subtle.digest('SHA-256',a))].map(n=>n.toString(16).padStart(2,'0')).join('');
 window.geo=async g=>Promise.all(['position','normal','aCol','aUv','aSem','index'].map(k=>hash((k==='index'?g.index:g.attributes[k]).array)));
 window.scene=m.platform.parent;
 window.image=()=>{m.renderer.render(scene,m.camera);return c.toDataURL()};
 window.pt=(x,y,z)=>{const q=new T.Vector3(x,y,z).project(m.camera);return [(q.x+1)*innerWidth/2,(1-q.y)*innerHeight/2]};
 window.cast=([x,y])=>{let r=new T.Raycaster();r.setFromCamera({x:2*x/innerWidth-1,y:1-2*y/innerHeight},m.camera);return r};
 window.front=q=>cast(q).intersectObjects([m.manual,m.platform,...m.city.blockBatches.map(b=>b.mesh)],false)[0];
 window.pick=()=>{
   let g=m.baked.geometry,points=[];
   for(let i=0;i<g.drawRange.count;i+=3){
    if(m.baked.memberAt({faceIndex:i/3})!==m.selected)continue;
    const v=new T.Vector3();
    for(let j=i;j<i+3;j++)v.add(new T.Vector3().fromBufferAttribute(g.attributes.position,g.index.getX(j)));
    let q=pt(...v.multiplyScalar(1/3).toArray());
    if(document.elementFromPoint(...q)!==c)continue;
    const h=front(q);if(h?.object===m.manual&&m.baked.memberAt(h)===m.selected)points.push(q);
   }
   return points.sort((a,b)=>Math.abs(a[1]-innerHeight/2)-Math.abs(b[1]-innerHeight/2))[0];
 };
 window.snapshot=async()=>{
  const rec=m.board.get(m.selected),h=m.board.historyHead,f=m.getAppearanceFeedback(),draft=m.getMovePreview?.()??null;
  if(!heads.has(h))heads.set(h,heads.size);
  return {id:m.selected,record:rec,rev:m.board.revision,depth:m.board.historyDepth,head:heads.get(h),n:m.board.list().length,
   records:await hash(new TextEncoder().encode(JSON.stringify(m.board.list()))),baked:await geo(m.baked.geometry),
   visible:await geo(m.manual.geometry),onBoard:m.manual.geometry===m.baked.geometry,
   draft,cam:m.camera.matrixWorld.toArray(),proj:m.camera.projectionMatrix.toArray(),plays:f.audioPlays,starts,motion,
   preset:m.city.state.preset,gl:m.renderer.getContext().getError(),mode:btn?.getAttribute('aria-pressed'),status:document.querySelector('footer').textContent};
 };
 window.remember=()=>{window.original=m.board.list();window.old=m.board.get(m.selected);window.base=m.baked;moves=[];rawDown=[]};
 window.inspect=async()=>{
   const q=m.getMovePreview(),g=m.manual.geometry,r=old.part;
   if(!q)throw Error('Missing real draft '+document.querySelector('footer').textContent);
   const expected=bake.bakeCreativeParts(original.map(a=>a===old?q:a.part));
   try{
    let down=moves.find(e=>e[0]==='pointerdown'&&e[4]==='CANVAS'),last=moves.filter(e=>e[0]==='pointermove').at(-1);
    const dx=q.origin[0]-r.origin[0],dz=q.origin[1]-r.origin[1];
    let max=0,vertices=0,neighbors=0,otherError=0;const before=base.geometry;
    for(let i=0;i<g.drawRange.count;i++){
     const hit={faceIndex:Math.floor(i/3)},id=base.memberAt(hit),child=base.childAt(hit).childId;
     if(expected.memberAt(hit)!==id||expected.childAt(hit).childId!==child)throw Error('owner drift');
     const a=new T.Vector3().fromBufferAttribute(before.attributes.position,before.index.getX(i));
     const v=new T.Vector3().fromBufferAttribute(g.attributes.position,g.index.getX(i)).sub(a);
     if(id===old.id){vertices++;max=Math.max(max,v.sub(new T.Vector3(dx,0,dz)).length())}
     else{neighbors++;otherError=Math.max(otherError,v.length())}
    }
    const ref=new T.Mesh(before,m.manual.material);
    const ray0=cast(down.slice(5,7)),hit=ray0.intersectObject(ref,false)[0];
    const grab=hit.point.clone().add(new T.Vector3(dx,0,dz));const projected=pt(...grab.toArray());
    const equal=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
    const exact=equal({...q,origin:r.origin,meta:{...q.meta,origin:r.meta.origin}},r)&&equal(q.origin,q.meta.origin);
    const meta=mt.manualTiltFrame(q);
    return {dx,dz,exact,lowest:meta.lowestCenter,tilt:meta.angleRad,role:q.role,recipe:bake.constructionOf(q),
      vertices,neighbors,otherError,max,expected:await geo(expected.geometry),children:expected.counts.get(old.id),
      unchanged:original.every(a=>m.board.get(a.id)===a),hit:base.memberAt(hit),
      grabErrorPx:Math.hypot(projected[0]-last[5],projected[1]-last[6])};
   }finally{expected.geometry.dispose()}
 };
 const gl=m.renderer.getContext();return [gl.getParameter(gl.VERSION),gl.getParameter(gl.getExtension('WEBGL_debug_renderer_info').UNMASKED_RENDERER_WEBGL)];
}"""
class Trial:
 def __init__(self,b,size,touch):
  self.size,self.touch=size,touch
  p=self.p=b.new_page(viewport={'width':size[0],'height':size[1]},is_mobile=touch,has_touch=touch,device_scale_factor=.75)
  p.set_default_timeout(120000);self.errors=[]
  p.on('pageerror',lambda e:self.errors.append(str(e)))
  p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:')) else (self.errors.append(r.request.url),r.abort()))
  # Observe second contacts before a consumer stops propagation on the window.
  p.add_init_script("window.rawDown=[];window.addEventListener('pointerdown',e=>rawDown.push([e.pointerId,e.pointerType,e.isTrusted,e.isPrimary,e.clientX,e.clientY]),true)")
  p.goto(Path(os.environ['CORNER_HTML']).resolve().as_uri());p.wait_for_function("document.querySelector('#parts').length===7")
  self.js=p.evaluate;self.cdp=p.context.new_cdp_session(p)
  log('page',size,touch,self.js(probe))
 def tap(self,sel): (self.p.tap if self.touch else self.p.click)(sel)
 def select(self,id):
  self.p.click('#advanced summary');self.p.select_option('#parts',id);self.p.click('#advanced summary');assert self.js('m.selected')==id
 def arm(self):
  if self.js("btn.getAttribute('aria-pressed')!=='true'"):self.tap('#move-selected')
  assert self.js("btn.getAttribute('aria-pressed')==='true' && document.getElementById('selected-rotation-tools').hidden")
 def send(self,typ,*xy):
  self.cdp.send('Input.dispatchTouchEvent',dict(type='touch'+typ,touchPoints=[dict(x=x,y=y,id=i+1,radiusX=2,radiusY=2) for i,(x,y) in enumerate(xy)]))
 def down(self,q):
  if self.touch:self.send('Start',q)
  else:self.p.mouse.move(*q);self.p.mouse.down()
 def move(self,q):
  if self.touch:self.send('Move',q)
  else:self.p.mouse.move(*q)
 def up(self):
  if self.touch:self.send('End')
  else:self.p.mouse.up()
 def state(self):
  x=self.js('snapshot()');assert not x['gl'] and not self.errors,self.errors
  return x
 def pixels(self,tag):
  png=base64.b64decode(self.js('image()').split(',')[1]);(OUT/(tag+'.png')).write_bytes(png)
  return hashlib.sha256(Image.open(io.BytesIO(png)).convert('RGBA').tobytes()).hexdigest()
 def fixed(self,a,b,keys):
  for k in keys.split():assert a[k]==b[k],(k,a[k],b[k])
 def positive(self,name,delta,q=None,pix=False):
  self.arm();j=self.js;q=q or j('pick()')
  assert q and j("q=>{let h=front(q);return document.elementFromPoint(...q)===c&&h?.object===m.manual&&m.baked.memberAt(h)===m.selected}",q),(name,q)
  j('remember()');a=self.state()
  imgs=[self.pixels(name+'-before')] if pix else []
  self.down(q);self.move([q[i]+delta[i]*.5 for i in (0,1)])
  mid=self.state();assert mid['draft'] and mid['draft']!=a['record']['part'],(name,mid['status'],j('moves'))
  self.move([q[i]+delta[i] for i in (0,1)])
  v=self.state();test=j('inspect()')
  if pix:imgs.append(self.pixels(name+'-drag'))
  assert test['max']<2e-6 and test['otherError']==0 and test['vertices']>0 and test['neighbors']>0 and test['exact'] and test['unchanged'] and test['hit']==a['id'] and test['grabErrorPx']<.001,test
  if not (test['expected']==v['visible'] and mid['draft']!=v['draft'] and v['visible']!=a['visible'] and not v['onBoard']):
   log('diagnostic',name,{'expected_matches':test['expected']==v['visible'],'mid_diff':mid['draft']!=v['draft'],'visible_diff':v['visible']!=a['visible'],'onBoard':v['onBoard']},[a,mid,v],test,j('moves'))
   self.p.wait_for_timeout(150)
   v=self.state();test=j('inspect()')
   log('after_wait',name,{'expected_matches':test['expected']==v['visible'],'mid_diff':mid['draft']!=v['draft'],'visible_diff':v['visible']!=a['visible'],'onBoard':v['onBoard']},v,test,j('moves'))
  assert test['expected']==v['visible'] and mid['draft']!=v['draft'] and v['visible']!=a['visible'] and not v['onBoard']
  for t in [mid,v]:self.fixed(a,t,'rev depth head records baked n id cam proj plays starts motion preset')
  self.up();self.p.wait_for_timeout(80);z=self.state();tr=j('moves')
  assert all(e[3] for e in tr) and sum(e[0]=='pointerup' for e in tr)==1
  assert z['rev']==a['rev']+1 and z['depth']==a['depth']+1 and z['head']!=a['head'] and not z['draft'] and z['mode']=='false' and z['onBoard'],(name,z['status'],tr)
  assert z['record']['part']==v['draft'] and z['baked']==v['visible']==z['visible']
  assert j('original.every(a=>a===old||m.board.get(a.id)===a)')
  self.fixed(a,z,'id n cam proj plays starts motion preset')
  self.fixed(a['record'],z['record'],'id sourceId generation')
  if pix:imgs.append(self.pixels(name+'-built'))
  self.tap('#undo');u=self.state()
  self.fixed(a,u,'id depth head baked visible n cam proj plays starts motion preset')
  assert u['rev']==z['rev']+1 and j('m.board.get(m.selected).part===old.part && original.every(a=>a===old||m.board.get(a.id)===a)')
  if pix:
   imgs.append(self.pixels(name+'-undo'));assert imgs[0]==imgs[-1] and len(set(imgs))==3,imgs
  log('valid',name,test,[a,mid,v,z,u],tr,imgs)
 def close(self):
  assert not self.errors,self.errors
  self.p.close()
def originals(b):
 rows=json.loads((OUT/'A1-access.json').read_text())
 for w,h in [(430,900),(360,740)]:
  t=Trial(b,(w,h),w<600)
  for row in rows:
   if row['size']!=[w,h]:continue
   t.select(row['start']['hit']);xy=[row['start'][k] for k in ('x','y')]
   t.positive('root-'+str(w)+'-'+row['target'],[55,-25],xy,True)
  t.close()
def families(b):
 t=Trial(b,(1120,740),False);p=t.p
 p.click('#menu summary');p.click('#material-sound');p.click('#menu summary')
 stage(p)
 items=t.js("m.board.list().slice(7).map(r=>[r.id,r.part.role])")
 assert len(items)==5
 for id,role in items:
  t.select(id)
  if role in ('tile','glass'):
   p.click('#rotate');p.click('#rotate-plus');p.click('#rotation-apply')
   p.click('#tilt');p.click('#rotate-plus');p.click('#rotation-apply')
  if role=='concrete':
   p.click('#advanced summary');p.fill('#depthM','0.28');p.press('#depthM','Enter');p.click('#advanced summary')
   assert abs(t.js('m.board.get(m.selected).part.meta.depthM')-.28)<1e-7
   p.click('#menu summary');p.select_option('#lighting','warm_oblique_dusk');p.click('#menu summary')
  t.positive('family-'+role,[12 if role!='glass' else -14,-8],pix=role=='glass')
  if role=='wood':
   t.arm();q=t.js('pick()');t.down(q);t.move([q[0]+25,q[1]+6]);t.up()
   before=t.state();assert before['rev']>12
   p.click('#rotate');p.click('#rotate-plus');p.click('#rotation-apply')
   r=t.state();assert r['rev']==before['rev']+1 and r['record']['part']['yaw']!=before['record']['part']['yaw']
   t.tap('#undo');t.fixed(before,t.state(),'baked visible id n plays starts motion');t.tap('#undo')
   log('move-then-rotate-undo',before['rev'],r['rev'],t.state()['rev'])
 t.close()
if __name__=='__main__':
 with sync_playwright() as w:
  b=browser(w)
  for test in sys.argv[1:]:{'originals':originals,'families':families}[test](b)
  b.close()
