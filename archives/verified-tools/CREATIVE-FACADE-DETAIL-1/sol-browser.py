from pathlib import Path
from PIL import Image
import json,base64,io,hashlib
import numpy as np
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parent
src=root.parent/'creative-facade-detail-joint-1/out-r2'
import sys
seed=int(sys.argv[1]);root=root/str(seed);root.mkdir(exist_ok=True)
exe=root.parent.parent/'root-evidence-v32.RXOfpV/bin/chromium'
def log(k,v):print(k,json.dumps(v,ensure_ascii=False),flush=True)
def open_page(b,mode):
 p=b.new_page(viewport={'width':840,'height':600},device_scale_factor=.5)
 p.set_default_timeout(90000);err=[];net=[]
 p.on('pageerror',lambda e:err.append(str(e)));p.on('request',lambda r:net.append(r.url) if not r.url.startswith(('file:','data:')) else None)
 p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:')) else r.abort())
 file=src/('Vector-World-Corner.html' if mode=='base' else 'Vector-World-Corner-Trim.html')
 q='?facade=off' if mode=='off' else ''
 p.goto(file.as_uri()+q)
 p.wait_for_function("document.querySelector('#parts').length===7")
 p.evaluate("""async()=>{window.m=await import('corner/tools/creative_corner/app.mjs');window.T=await import('corner/web/vendor/three/build/three.module.min.js');window.scene=m.platform.parent;window.hash=async a=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',a)),x=>x.toString(16).padStart(2,'0')).join('');window.geo=async g=>Promise.all([...['position','normal','aCol','aUv','aSem'].map(k=>hash(g.attributes[k].array)),hash(g.index.array)]);
 window.snap=async()=>({board:m.board.list(),revision:m.board.revision,depth:m.board.historyDepth,selected:m.selected,manual:await geo(m.baked.geometry),street:await geo(m.city.group.getObjectByName('city-streetscape').geometry),originalSource:await hash(new TextEncoder().encode(JSON.stringify(m.city.buildings.map(({facadeSource,parts,...rest})=>({...rest,parts:parts.filter(p=>!p.sourceWindowId)}))))),cam:m.camera.matrixWorld.toArray(),preset:m.city.state.preset,seed:m.city.info().seed,shadow:await hash(m.city.state.sun.tex.image.data),ao:await hash(m.city.uniforms.uAO.value.image.data),lightfield:await hash(m.city.uniforms.uLightField.value.image.data),gl:m.renderer.getContext().getError(),attachments:m.city.buildings.flatMap(b=>b.parts.filter(x=>x.sourceWindowId)).length});
 window.frame=()=>{m.renderer.render(scene,m.camera);return m.renderer.domElement.toDataURL()};
 window.pt=(x,y,z)=>{let q=new T.Vector3(x,y,z).project(m.camera),c=m.renderer.domElement.getBoundingClientRect();return [c.x+(q.x+1)*c.width/2,c.y+(1-q.y)*c.height/2]};
 window.pickSide=()=>{let views={};for(const b of m.city.buildings)for(const p of b.parts){if(!/\/trim_reveal\/sill$/.test(p.id))continue;let win=b.parts.find(q=>q.id===p.sourceWindowId),face=win.id.split('/')[3];if(views[face])continue;
 let [x0,y0]=win.poly[0],[x1,y1]=win.poly[2],x=(x0+x1)/2,z=(win.z[0]+win.z[1])/2,y=(y0+y1)/2,c=Math.cos(win.yaw),s=Math.sin(win.yaw),point=(u,v,w)=>new T.Vector3(win.origin[0]+c*u+s*w,v,win.origin[1]-s*u+c*w);
 let center=point(x,y,z),normal=face==='back'?point(x,y,z-1).sub(center):face==='left'?point(x-1,y,z).sub(center):point(x+1,y,z).sub(center);
 let cam=center.clone().addScaledVector(normal,5.5);cam.y+=.6;
 // Ensure the actual foremost geometry from the diagnostic camera is the source glass rather than another building.
 let ray=new T.Raycaster(cam,center.clone().sub(cam).normalize(),0,8);let hits=ray.intersectObjects(m.city.blockBatches.map(b=>b.mesh),false);if(!hits.length)continue;
 const bb=m.city.blockBatches.find(b=>b.mesh===hits[0].object);if(bb.baked.memberAt(hits[0])!==win.id)continue;
 views[face]={id:win.id,v:[...cam.toArray(),...center.toArray()]};}
 return views;};}""")
 return p,err,net
def menu(p,state=True):
 if p.locator('#menu').evaluate('e=>e.open')!=state:p.click('#menu summary')
def snap(p,tag):
 data=base64.b64decode(p.evaluate('frame()').split(',')[1]);(root/(tag+'.png')).write_bytes(data)
 s=p.evaluate('snap()');assert s['gl']==0
 s['pixels']=hashlib.sha256(Image.open(io.BytesIO(data)).convert('RGBA').tobytes()).hexdigest()
 (root/(tag+'.json')).write_text(json.dumps(s,ensure_ascii=False));log(tag,{'pixels':s['pixels'],'attachments':s['attachments'],'revision':s['revision'],'seed':s['seed']});return s
def place(p):
 p.click('#add')
 pv=None
 for pos in [(2.6,.18,1.8),(-2.6,.18,1.8),(3.3,.18,-1.4),(0,.18,3)]:
  xy=p.evaluate('a=>pt(...a)',pos)
  if not p.evaluate("xy=>document.elementFromPoint(...xy)?.tagName==='CANVAS'",xy):continue
  p.mouse.move(*xy);pv=p.evaluate('m.getPlacementPreview()')
  if pv and pv['valid'] and pv['support']['kind']=='platform':break
 assert pv and pv['valid'],pv
 p.mouse.click(*xy);p.click('#select-mode');p.wait_for_function('!m.getAppearanceFeedback().active')
 assert p.evaluate('m.board.get(m.selected).part')==pv['part']
 return pv['part']
def lighting(p,k):
 menu(p);p.select_option('#lighting',k);menu(p,False)
def run(b,mode,views=None):
 p,errors,net=open_page(b,mode)
 menu(p);p.fill('#seed',str(seed));p.click('#district button');menu(p,False)
 assert p.evaluate('m.city.info().seed')==seed
 d={};d['home']=snap(p,mode+'-home')
 if mode=='trim':
  views=p.evaluate('pickSide()');log('actual source-camera',views)
  assert len(views)>=2
  # use distinct backside + one side, always derived from actual source window.
  views={k:views[k] for k in (['back']+next(([x] for x in ['left','right'] if x in views),[])) if k in views}
  assert len(views)==2
  if seed==8:
   bad=p.evaluate("()=>{const b=m.city.buildings.find(x=>x.id==='nw_03'),p=b.parts.find(x=>x.id==='nw_03/main/f1/back/win1');const missing=b.parts.filter(x=>x.sourceWindowId===p.id);const ranges=m.city.blockBatches.flatMap(b=>b.baked.ranges).filter(x=>x.id.startsWith(p.id+'/trim_reveal/'));const [x0,y0]=p.poly[0],[x1,y1]=p.poly[2],x=(x0+x1)/2,y=(y0+y1)/2,z=p.z[0];const c=Math.cos(p.yaw),s=Math.sin(p.yaw),w=(u,v,t)=>[p.origin[0]+c*u+s*t,v,p.origin[1]-s*u+c*t];return {missing:missing.length,ranges:ranges.length,corner:b.parts.find(x=>x.id==='nw_03/main/left/cornerL').id,id:p.id,v:[...w(x-.8,y+.6,z-4.5),...w(x,y,z)]}}")
   log('original failing source window, no new baked trim',bad);assert bad['missing']==bad['ranges']==0
   views['former-conflict']={'id':bad['id'],'v':bad['v']}
 # place, change dusk, undo, restore; real UI
 part=place(p);log(mode+'-actual-place',part['id'])
 d['placed']=snap(p,mode+'-placed')
 lighting(p,'warm_oblique_dusk');d['dusk']=snap(p,mode+'-dusk')
 assert d['placed']['board']==d['dusk']['board'] and d['placed']['manual']==d['dusk']['manual'] and d['placed']['depth']==d['dusk']['depth']
 p.click('#undo');lighting(p,'original');d['undo']=snap(p,mode+'-undo')
 # selection after undo may differ; compare original manual buffers and data.
 assert [x['part'] for x in d['undo']['board']]==[x['part'] for x in d['home']['board']] and d['undo']['manual']==d['home']['manual']
 menu(p);p.click('#street');menu(p,False);d['street']=snap(p,mode+'-street')
 for k,q in views.items():
  p.evaluate("v=>{m.camera.position.set(...v.slice(0,3));m.camera.lookAt(...v.slice(3));m.camera.updateMatrixWorld();m.city.update(m.camera,0)}",q['v'])
  d[k]=snap(p,mode+'-'+k)
 # use identical new near-miss seed invalid input, no world mutation.
 before=p.evaluate('snap()');menu(p);p.fill('#seed','019');p.click('#district button');menu(p,False)
 after=p.evaluate('snap()');assert before==after
 p.evaluate('m.close()');assert not errors and not net,(errors,net);p.close()
 return d,views
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=str(exe),headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 trim,v=run(b,'trim');base,_=run(b,'base',v);off,_=run(b,'off',v)
 counts={}
 for k in base:
  assert base[k]==off[k],k
  for fld in trim[k]:
   if fld not in ['pixels','attachments']:assert trim[k][fld]==base[k][fld],(k,fld)
  a=np.array(Image.open(root/('base-'+k+'.png')).convert('RGBA'));t=np.array(Image.open(root/('trim-'+k+'.png')).convert('RGBA'));counts[k]=int(np.any(a!=t,axis=2).sum())
 assert all(counts[k]>0 for k in v if k!='former-conflict')
 log('A/B/A exact, all matched except detail and visible pixels',counts)
 b.close()
