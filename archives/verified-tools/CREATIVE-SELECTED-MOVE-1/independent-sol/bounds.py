import json,math,base64,hashlib,io
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image
R=Path(__file__).resolve().parent
src=R.parent/'creative-selected-move-joint-1/out/Vector-World-Corner.html'
exe=R.parent/'root-evidence-v32.RXOfpV/bin/chromium'
def log(*v):print(json.dumps(v,ensure_ascii=False),flush=True)
def state(p):return p.evaluate('state()')
def shot(p,n):
 data=base64.b64decode(p.evaluate('()=>{m.renderer.render(m.platform.parent,m.camera);return c.toDataURL()}').split(',')[1]);(R/(n+'.png')).write_bytes(data);return hashlib.sha256(Image.open(io.BytesIO(data)).convert('RGBA').tobytes()).hexdigest()
def setup(b,size,touch):
 p=b.new_page(viewport=dict(width=size[0],height=size[1]),device_scale_factor=.75,has_touch=touch,is_mobile=touch)
 p.set_default_timeout(60000)
 errs=[];net=[];p.on('pageerror',lambda e:errs.append(str(e)));p.on('request',lambda r:net.append(r.url) if not r.url.startswith(('file:','data:')) else None);p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:')) else r.abort())
 p.goto(src.as_uri());p.wait_for_function("document.querySelector('#parts').length===7")
 p.evaluate("""async()=>{window.m=await import('corner/tools/creative_corner/app.mjs');window.T=await import('corner/web/vendor/three/build/three.module.min.js');window.c=m.renderer.domElement;window.mt=await import('corner/tools/creative_corner/manual_tilt.mjs');window.trace=[];window.starts=0;const start=OscillatorNode.prototype.start;OscillatorNode.prototype.start=function(...a){let r=start.apply(this,a);starts++;return r};window.heads=new Map();
 for(const name of ['pointerdown','pointermove','pointerup','pointercancel','gotpointercapture','lostpointercapture','click','keydown','keyup'])window.addEventListener(name,e=>trace.push([name,e.pointerId,e.pointerType,e.isTrusted,e.key,e.repeat,e.target.id||e.target.tagName,e.clientX,e.clientY]),true);
 window.hash=async a=>[...new Uint8Array(await crypto.subtle.digest('SHA-256',a))].map(v=>v.toString(16).padStart(2,'0')).join('');
 window.geo=async g=>Promise.all([...['position','normal','aCol','aUv','aSem'].map(k=>hash(g.attributes[k].array)),hash(g.index.array)]);
 window.state=async()=>{let h=m.board.historyHead;if(!heads.has(h))heads.set(h,heads.size);return {id:m.selected,records:m.board.list(),revision:m.board.revision,depth:m.board.historyDepth,head:heads.get(h),manual:await geo(m.baked.geometry),visible:await geo(m.manual.geometry),onBoard:m.manual.geometry===m.baked.geometry,draft:m.getMovePreview(),cam:m.camera.matrixWorld.toArray(),mode:document.querySelector('#move-selected').getAttribute('aria-pressed'),rot:document.querySelector('#selected-rotation-tools').hidden,plays:m.getAppearanceFeedback().audioPlays,starts,gl:m.renderer.getContext().getError(),status:document.querySelector('footer').textContent,focus:document.activeElement.id}};
 window.cast=(x,y)=>{let r=c.getBoundingClientRect(),q=new T.Raycaster();q.setFromCamera(new T.Vector2(2*(x-r.left)/r.width-1,1-2*(y-r.top)/r.height),m.camera);return q};
 window.front=(x,y)=>cast(x,y).intersectObjects([m.manual,m.platform,...m.city.blockBatches.map(b=>b.mesh)],false)[0];
 window.proj=pt=>{let q=pt.clone().project(m.camera),r=c.getBoundingClientRect();return [r.left+(q.x+1)*r.width/2,r.top+(1-q.y)*r.height/2]};
 window.target=(delta)=>{let g=m.baked.geometry,idx=g.index,p=g.attributes.position,part=m.board.get(m.selected).part,center=new T.Vector3(...mt.manualTiltFrame(part).lowestCenter),bounds=new T.Box3().setFromObject(m.platform);
 let out=[];for(let i=0;i<g.drawRange.count;i+=3){if(m.baked.memberAt({faceIndex:i/3})!==m.selected)continue;let pt=new T.Vector3();for(let j=i;j<i+3;j++)pt.add(new T.Vector3().fromBufferAttribute(p,idx.getX(j)));pt.multiplyScalar(1/3);let q=proj(pt),dest=q.map((v,k)=>v+delta[k]);if(![q,dest,q.map((v,k)=>(v+dest[k])/2)].every(x=>document.elementFromPoint(...x)===c))continue;const a=front(...q);if(a?.object!==m.manual||m.baked.memberAt(a)!==m.selected)continue;const plane=new T.Plane(new T.Vector3(0,1,0),-a.point.y),hit=cast(...dest).ray.intersectPlane(plane,new T.Vector3());if(!hit)continue;const d=hit.clone().sub(a.point),p2=center.clone().add(d);if(p2.x<bounds.min.x||p2.x>bounds.max.x||p2.z<bounds.min.z||p2.z>bounds.max.z)continue;out.push({q,dest,delta:d.toArray(),center:p2.toArray(),grab:a.point.toArray()})}return out.sort((a,b)=>Math.abs(a.q[1]-innerHeight/2)-Math.abs(b.q[1]-innerHeight/2))[0]};
 window.vertexDiff=(beforePos,afterPos,delta)=>{let g=m.baked.geometry,counts=[0,0],errs=[0,0];for(let i=0;i<g.drawRange.count;i++){let j=g.index.getX(i)*3,own=m.baked.memberAt({faceIndex:Math.floor(i/3)})===m.selected?1:0;counts[own]++;let v=afterPos.slice(j,j+3).map((a,k)=>a-beforePos[j+k]-(own?delta[k]:0));errs[own]=Math.max(errs[own],Math.hypot(...v))}return {counts,errs}};
 window.pos=()=>Array.from(m.manual.geometry.attributes.position.array);
 }
 """)
 return p,errs,net
def tap(p,s,touch): (p.tap if touch else p.click)(s)
def choose(p,id):
 p.click('#advanced summary');p.select_option('#parts',id);p.click('#advanced summary')
 assert p.evaluate('m.selected')==id
def arm(p,touch):
 tap(p,'#move-selected',touch);assert state(p)['mode']=='true'
def pointer(p,touch):
 d=p.context.new_cdp_session(p)
 def send(typ,q=None):
  d.send('Input.dispatchTouchEvent',dict(type='touch'+typ,touchPoints=[] if q is None else [dict(x=q[0],y=q[1],id=1,radiusX=2,radiusY=2)]))
 def down(q):
  if touch:send('Start',q)
  else:p.mouse.move(*q);p.mouse.down()
 def move(q):
  if touch:send('Move',q)
  else:p.mouse.move(*q)
 def up():
  if touch:send('End')
  else:p.mouse.up()
 return down,move,up
def fixed(a,b,keys):
 for k in keys.split():assert a[k]==b[k],(k,a[k],b[k])
def record(s):return next(x for x in s['records'] if x['id']==s['id'])
def main(b,size,touch):
 p,errs,net=setup(b,size,touch);down,move,up=pointer(p,touch)
 choose(p,'corner/背板' if touch else 'corner/柜台')
 # True material+rotation before moves, then independent repeated moves and two undos.
 tap(p,'[data-role=glass]' if touch else '[data-role=tile]',touch)
 tap(p,'#tilt',touch);tap(p,'#rotate-plus',touch);tap(p,'#rotation-apply',touch)
 a=state(p);a_px=shot(p,'portrait-before' if touch else 'desk-before');stages=[a]
 for delta in [[24,-14],[-21,12]]:
  arm(p,touch);t=p.evaluate('(d)=>target(d)',delta)
  assert t,(size,delta,state(p)['status'])
  pre=state(p);before=p.evaluate('pos()');p.evaluate('trace=[]');down(t['q']);move([(x+y)/2 for x,y in zip(t['q'],t['dest'])]);mid=state(p);move(t['dest']);draft=state(p)
  assert draft['draft'] and mid['draft']!=draft['draft'] and draft['visible']!=pre['visible'] and not draft['onBoard'],(size,draft['status'])
  fixed(pre,draft,'records revision depth head manual cam starts plays')
  # Each three-dimensional position must translate by the actual world origin difference.
  part=record(pre)['part'];q=draft['draft'];dx=q['origin'][0]-part['origin'][0];dz=q['origin'][1]-part['origin'][1]
  diff=p.evaluate('([before,after,d])=>vertexDiff(before,after,d)',[before,p.evaluate('pos()'),[dx,0,dz]])
  assert diff['errs'][0]==0 and diff['errs'][1]<1e-6,diff
  ref=json.loads(json.dumps(q));ref['origin']=part['origin'];ref['meta']['origin']=part['meta']['origin'];assert ref==part
  up();after=state(p)
  assert after['revision']==pre['revision']+1 and after['depth']==pre['depth']+1 and after['head']!=pre['head'] and after['onBoard'] and after['mode']=='false' and record(after)['part']==q and after['manual']==draft['visible']
  fixed(pre,after,'id cam plays starts')
  assert all(x==y for x,y in zip(pre['records'],after['records']) if x['id']!=pre['id'])
  log('successive-move',size,t,delta,[dx,dz],diff,record(after)['version'],after['revision'],after['status'],p.evaluate('trace'))
  stages.append(after)
 for prior in reversed(stages[:-1]):
  tap(p,'#undo',touch);cur=state(p);fixed(prior,cur,'id head depth records manual visible cam plays starts')
 a2=shot(p,'portrait-undo' if touch else 'desk-undo');assert a_px==a2
 log('double undo',size,a_px,cur['revision'],cur['depth'])
 # Cancel by dragging back to start, then release and successfully re-arm.
 arm(p,touch);t=p.evaluate('target([20,-12])');pre=state(p);down(t['q']);move(t['dest']);assert state(p)['draft'];move(t['q']);up();cur=state(p);fixed(pre,cur,'id head depth revision records manual visible cam plays starts');assert cur['mode']=='false' and cur['onBoard'] and cur['draft'] is None
 log('return-cancel',size,cur['status'])
 # New mixed-source scenario: hold Space on already-armed move button, cancel a physical drag by returning to origin, then release old key.
 if not touch:
  arm(p,touch);p.locator('#move-selected').focus();p.evaluate('trace=[]');pre=state(p)
  p.keyboard.down('Space')
  t=p.evaluate('target([18,-10])');down(t['q']);move(t['dest']);assert state(p)['draft'];move(t['q']);up();canceled=state(p)
  p.keyboard.up('Space');end=state(p)
  fixed(pre,end,'records revision depth head manual visible cam plays starts')
  log('held-key-after-cancel', {k:pre[k] for k in ['mode','focus','revision']},{k:canceled[k] for k in ['mode','focus','revision']},{k:end[k] for k in ['mode','focus','revision','status']},p.evaluate('trace'))
 else:
  # narrow actual hit-testing of all toolbar buttons including move; only inspect visible, no synthetic dispatch
  boxes=p.evaluate("""()=>[...document.querySelectorAll('#tools button')].filter(b=>b.getBoundingClientRect().width&&!b.hidden).map(b=>{let r=b.getBoundingClientRect(),x=r.left+r.width/2,y=r.top+r.height/2;return {id:b.id||b.dataset.toolId||b.dataset.role,x,y,hit:document.elementFromPoint(x,y)?.closest('button')===b,rect:[r.left,r.right,r.top,r.bottom]}})""")
  log('narrow toolbar',size,boxes);assert all(x['hit'] for x in boxes),boxes
 log('browser errors',size,errs,net,state(p)['gl']);assert not errs and not net and not state(p)['gl']
 p.close()
def fast(b,size):
 p,errs,net=setup(b,size,True)
 choose(p,'corner/柜台');down,move,up=pointer(p,True)
 for i in range(3):
  arm(p,True);pre=state(p);t=p.evaluate('target([30,-16])');assert t,p.evaluate('m.selected')
  p.evaluate('trace=[]');down(t['q'])
  # First sample is genuinely rendered and authority unchanged. Wait for the actual event and draft.
  midxy=[(x+y)/2 for x,y in zip(t['q'],t['dest'])];move(midxy)
  p.wait_for_function("m.getMovePreview()!==null && trace.some(a=>a[0]==='pointermove')",timeout=10000)
  p.wait_for_timeout(180);mid=state(p);assert mid['revision']==pre['revision'] and mid['draft']
  # Last move + release immediately, with absolutely no read or wait in between.
  move(t['dest']);up()
  p.wait_for_function("(r)=>m.board.revision===r+1 && m.getMovePreview()===null",arg=pre['revision'],timeout=10000)
  p.wait_for_timeout(100);after=state(p);trace=p.evaluate('trace');
  actual_down=next(e for e in trace if e[0]=='pointerdown');actual_up=next(e for e in trace if e[0]=='pointerup');part=record(pre)['part'];q=record(after)['part']
  # Independently intersect trusted down and release events at the original grabbed plane.
  result=p.evaluate("""([a,b,y])=>{let plane=new T.Plane(new T.Vector3(0,1,0),-y);let p1=cast(...a).ray.intersectPlane(plane,new T.Vector3()),p2=cast(...b).ray.intersectPlane(plane,new T.Vector3());return p2.sub(p1).toArray()}""",[actual_down[-2:],actual_up[-2:],t['grab'][1]])
  actual=[q['origin'][0]-part['origin'][0],0,q['origin'][1]-part['origin'][1]]
  # grabbed y may differ slightly because true touch coordinates are rounded; compare with enough tolerance
  assert math.dist(actual,result)<.03,(actual,result,trace,t)
  assert q!=mid['draft'],(q,mid['draft'])
  assert after['onBoard'] and after['mode']=='false' and after['head']!=pre['head'] and after['depth']==pre['depth']+1
  fixed(pre,after,'id cam plays starts')
  log('fast last release',size,i,'mid origin',mid['draft']['origin'],'actual',actual,'release independent',result,'trusted event',trace)
  tap(p,'#undo',True);u=state(p);fixed(pre,u,'id depth head records manual visible cam plays starts')
 log('fast release errors',errs,net,state(p)['gl']);assert not errs and not net and not state(p)['gl'];p.close()
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=str(exe),headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 p,err,net=setup(b,(393,852),True);choose(p,'corner/柜台');down,move,up=pointer(p,True);arm(p,True);a=state(p);t=p.evaluate('target([20,-12])');assert t
 xy=p.evaluate("""t=>{const hit=front(...t.q),p=new T.Plane(new T.Vector3(0,1,0),-hit.point.y),b=new T.Box3().setFromObject(m.platform),ctr=new T.Vector3(...mt.manualTiltFrame(m.board.get(m.selected).part).lowestCenter),hits=[];for(let y=100;y<650;y+=10)for(let x=30;x<innerWidth-20;x+=10){if(document.elementFromPoint(x,y)!==c)continue;let ray=cast(x,y).ray;if(Math.abs(ray.direction.y)<.07)continue;let a=ray.intersectPlane(p,new T.Vector3());if(!a)continue;let q=a.sub(hit.point).add(ctr),over=Math.max(b.min.x-q.x,q.x-b.max.x,b.min.z-q.z,q.z-b.max.z);if(over>.15)hits.push([[x,y],q.toArray(),b.min.toArray(),b.max.toArray(),over,ray.direction.y])}return hits.sort((x,y)=>x[4]-y[4])[0]}""",t)
 assert xy
 p.evaluate('trace=[]');down(t['q']);move(t['dest']);p.wait_for_function('m.getMovePreview()!==null',timeout=10000);mid=state(p);assert mid['revision']==a['revision'];move(xy[0]);up()
 p.wait_for_function("m.getMovePreview()===null && document.querySelector('#move-selected').getAttribute('aria-pressed')==='false'",timeout=10000)
 p.wait_for_timeout(100);z=state(p);fixed(a,z,'id records revision depth head manual visible cam starts plays');assert z['onBoard'] and not z['gl'] and '超出平台' in z['status'],z['status']
 log('fast-release-outside-real-platform',xy,'status',z['status'],p.evaluate('trace'));assert not err and not net
 p.close();b.close()
