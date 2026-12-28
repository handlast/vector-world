import sys,json,hashlib,base64
from pathlib import Path
from playwright.sync_api import sync_playwright
import numpy as np
from PIL import Image
from io import BytesIO
root=Path(sys.argv[1]).resolve();exe=sys.argv[2]
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=exe,headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 result={}
 for seed in [8,11]:
  for phase,filename,query in [('A1','Vector-World-Corner.html',''),('B','Vector-World-Corner-Trim.html',''),('A2','Vector-World-Corner-Trim.html','?facade=off')]:
   p=b.new_page(viewport={'width':1120,'height':740},device_scale_factor=.75)
   errors=[];net=[]
   p.on('pageerror',lambda e:errors.append(str(e)))
   p.on('request',lambda r:net.append(r.url) if not r.url.startswith(('file:','data:')) else None)
   p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:')) else r.abort())
   p.goto((root/filename).as_uri()+query);p.wait_for_function("document.querySelector('#parts').length===7")
   if seed!=11:
    p.click('#menu summary');p.fill('#seed',str(seed));p.click('#district button');p.click('#menu summary')
   data=p.evaluate("""async()=>{
   const m=await import('corner/tools/creative_corner/app.mjs'),T=await import('corner/web/vendor/three/build/three.module.min.js');
   const gl=m.renderer.getContext(),scene=m.platform.parent, w=gl.drawingBufferWidth,h=gl.drawingBufferHeight;
   const capture=()=>{m.city.update(m.camera,0);m.renderer.render(scene,m.camera);return m.renderer.domElement.toDataURL()};
   const home=capture();const host=m.city.buildings.find(b=>b.id==='nw_03');
   const win=host.parts.find(p=>p.id==='nw_03/main/f1/back/win1')??host.parts.find(p=>p.role==='glass'&&p.id.includes('/back/win'));
   const [a,,c]=win.poly;const x=(a[0]+c[0])/2,z=win.z[0],y=(a[1]+c[1])/2,co=Math.cos(win.yaw),si=Math.sin(win.yaw);
   const target=new T.Vector3(win.origin[0]+co*x+si*z,y,win.origin[1]-si*x+co*z);
   m.camera.position.copy(target).add(new T.Vector3(-si*7,1,-co*7));m.camera.lookAt(target);m.camera.updateMatrixWorld();
   const near=capture();
   const tiles=m.city.buildings.flatMap(b=>b.parts.filter(p=>p.secondaryTrimSig));
   const src=JSON.stringify(m.city.buildings.map(b=>{const {facadeSource,parts,...rest}=b;return {...rest,parts:parts.filter(p=>!p.secondaryTrimSig)}}));
   const manual=JSON.stringify(m.board.list());
   const out={seed:m.city.info().seed,home,near,selectedWindow:win.id,tail:tiles.length,source:await crypto.subtle.digest('SHA-256',new TextEncoder().encode(src)).then(a=>Array.from(new Uint8Array(a))),manual:await crypto.subtle.digest('SHA-256',new TextEncoder().encode(manual)).then(a=>Array.from(new Uint8Array(a))),gl:gl.getError(),w,h};
   if(tiles.length&&m.city.info().seed===8){const s=tiles.find(p=>p.id==='nw_03/main/f1/back/win1/trim_reveal/sill'),o=host.parts.find(p=>p.id==='nw_03/main/left/cornerL');out.failedTrimPresent=!!s;out.overlap=s?[Math.min(s.poly[2][0],o.poly[2][0])-Math.max(s.poly[0][0],o.poly[0][0]),Math.min(s.poly[2][1],o.poly[2][1])-Math.max(s.poly[0][1],o.poly[0][1]),Math.min(s.z[1],o.z[1])-Math.max(s.z[0],o.z[0])]:null;}
   return out}""")
   for v in ['home','near']:data[v]=np.array(Image.open(BytesIO(base64.b64decode(data[v].split(',')[1]))).convert('RGBA'))
   data.update(net=net,errors=errors)
   assert data['seed']==seed
   result[seed,phase]=data
   p.context.close()
 print(json.dumps([{'seed':s,'tails':[result[s,k]['tail'] for k in ['A1','B','A2']],'sourceEqual':result[s,'A1']['source']==result[s,'B']['source']==result[s,'A2']['source'],'manualEqual':result[s,'A1']['manual']==result[s,'B']['manual']==result[s,'A2']['manual'],'homeABA':np.array_equal(result[s,'A1']['home'],result[s,'A2']['home']),'nearABA':np.array_equal(result[s,'A1']['near'],result[s,'A2']['near']),'homeDiff':int(np.count_nonzero(np.any(result[s,'A1']['home']!=result[s,'B']['home'],axis=-1))),'nearDiff':int(np.count_nonzero(np.any(result[s,'A1']['near']!=result[s,'B']['near'],axis=-1))),'failedTrimPresent':result[s,'B'].get('failedTrimPresent'),'actualOverlap':result[s,'B'].get('overlap'),'gl':[result[s,k]['gl'] for k in ['A1','B','A2']],'errors':[result[s,k]['errors'] for k in ['A1','B','A2']],'net':[result[s,k]['net'] for k in ['A1','B','A2']]} for s in [8,11]],indent=2))
 b.close()
