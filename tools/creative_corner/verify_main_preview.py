import base64,hashlib,json,os,socket,subprocess,sys,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image
import numpy as np
project=Path(sys.argv[1]).resolve();chrome=Path(sys.argv[2]).resolve();out=Path(sys.argv[3]).resolve();out.mkdir(parents=True,exist_ok=True)
with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
url=f'http://127.0.0.1:{port}'
with (out/'server.log').open('w') as log:
 proc=subprocess.Popen([sys.executable,'engine/web_bridge.py','--host','127.0.0.1','--port',str(port),'--no-host-audio'],cwd=project,stdout=log,stderr=subprocess.STDOUT)
 try:
  for i in range(200):
   try:
    with urllib.request.urlopen(url+'/playtest',timeout=.4) as r:assert r.status==200
    break
   except Exception:
    if proc.poll() is not None:raise
    time.sleep(.15)
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=str(chrome),headless=True,env={**os.environ,'LD_LIBRARY_PATH':str(chrome.parent)},args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
   page=browser.new_page(viewport={'width':1280,'height':800},device_scale_factor=.65,accept_downloads=True)
   errors=[];extern=[];sockets=[]
   page.on('pageerror',lambda e:errors.append(str(e)));page.on('console',lambda x:errors.append(x.text) if x.type=='error' else None)
   page.on('websocket',lambda w:sockets.append(w.url))
   page.on('request',lambda r:extern.append(r.url) if not r.url.startswith((url,'data:','blob:')) else None)
   assert page.goto(url+'/playtest',wait_until='domcontentloaded').status==200
   page.wait_for_timeout(400)
   with page.expect_navigation(wait_until='commit') as nav:page.get_by_role('link',name='林间工坊 · 光影试玩').click()
   assert nav.value.status==200
   page.evaluate("""async()=>{window.m=await import('corner/tools/creative_corner/app.mjs');window.T=await import('corner/web/vendor/three/build/three.module.min.js')}""")
   print('ready',page.evaluate('''()=>({district:m.city.group.name,parts:m.board.list().length,lighting:m.getDistrictEnvironment(),shadow:m.getWoodlandHouseShadowDiagnostic()})'''),flush=True)
   assert page.evaluate("m.board.list().length===5&&m.city.group.name==='woodland-clearing'&&m.city.state.celMode==='cel_crisp'")
   def shot(name):
    s=page.evaluate('''async()=>{const g=m.baked.geometry, gl=m.renderer.getContext(),sha=async a=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',a)),x=>x.toString(16).padStart(2,'0')).join('');let buffers={};for(const k of Object.keys(g.attributes))buffers[k]=await sha(g.attributes[k].array);buffers.index=await sha(g.index.array);return {img:m.captureWalkFrame(),buffers,records:m.board.list(),camera:m.camera.position.toArray(),revision:m.board.revision,shadow:m.getWoodlandHouseShadowDiagnostic(),lighting:m.getDistrictEnvironment().lighting,gl:gl.getError(),links:m.renderer.info.programs.map(p=>gl.getProgramParameter(p.program,gl.LINK_STATUS)),tri:m.renderer.info.render.triangles};}''')
    raw=base64.b64decode(s.pop('img').split(',')[1]);(out/(name+'.png')).write_bytes(raw);s['sha']=hashlib.sha256(raw).hexdigest();assert s['gl']==0 and all(s['links']);return s
   page.evaluate("""()=>{m.camera.position.set(4.6,3.65,5.3);m.camera.lookAt(new T.Vector3(0,1.55,0));m.camera.updateMatrixWorld()}""")
   b=shot('B-light-on')
   page.evaluate('m.setWoodlandHouseShadowDiagnostic(false)');a=shot('A-shadow-off')
   page.evaluate('m.setWoodlandHouseShadowDiagnostic(true)');b2=shot('B2-light-restored')
   assert b['buffers']==a['buffers']==b2['buffers'] and b['records']==a['records']==b2['records'] and b['camera']==a['camera']==b2['camera']
   assert b['sha']==b2['sha'] and b['sha']!=a['sha']
   px=np.abs(np.asarray(Image.open(out/'A-shadow-off.png')).astype(int)-np.asarray(Image.open(out/'B-light-on.png')).astype(int));diff=int(np.count_nonzero(np.any(px[:,:,:3]>5,axis=-1)));assert diff>100
   print('shadow diff',diff,b['shadow'],a['shadow'],flush=True)
   page.locator('#menu summary').click();page.locator('#lighting').select_option('warm_oblique_dusk');page.locator('#menu summary').click();dusk=shot('C-dusk')
   assert dusk['sha']!=b['sha'] and dusk['buffers']==b['buffers']
   page.locator('#menu summary').click();page.locator('#lighting').select_option('neutral_clear_day');page.locator('#menu summary').click();day=shot('D-day')
   assert day['buffers']==b['buffers']
   page.screenshot(path=str(out/'E-player-view.png'),timeout=60000)
   # Use normal save control and reopen in a real fresh page.
   page.locator('#menu summary').click()
   with page.expect_download() as dl:page.locator('#save-work').click()
   dl.value.save_as(out/'player-save.json')
   saved=json.loads((out/'player-save.json').read_text());assert len(saved['records'])==5
   page.locator('#menu summary').click()
   # Real tab lifecycle, default server shutdown delay untouched.
   page.wait_for_timeout(5500);assert proc.poll() is None
   print('reload start',time.time(),flush=True);assert page.reload(wait_until='domcontentloaded').status==200;print('reload returned',time.time(),flush=True)
   page.wait_for_function("document.querySelector('#parts')?.length===5")
   print('back start',time.time(),flush=True);assert page.goto(url+'/playtest',wait_until='domcontentloaded').status==200;print('back returned',time.time(),flush=True)
   with page.expect_navigation(wait_until='commit') as nav:page.get_by_role('link',name='林间工坊 · 光影试玩').click()
   assert nav.value.status==200
   page.wait_for_function("document.querySelector('#parts')?.length===5")
   assert proc.poll() is None and len(sockets)>=3 and not errors and not extern,(sockets,errors,extern)
   page.close();time.sleep(4);assert proc.poll() is not None
   result={'diffPixelsGt5':diff,'A':a,'B':b,'B2':b2,'dusk':dusk,'day':day,'errors':errors,'external':extern,'sockets':sockets,'httpEntry':200,'refresh':200,'back':200,'lastTabShutdown':True}
   (out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
   print('PASS actual menu link, house shadows on/off/restore, dusk/day, save, refresh/back/reenter, default last-tab shutdown',flush=True)
   browser.close()
 finally:
  if proc.poll() is None:proc.terminate()
  try:proc.wait(timeout=8)
  except subprocess.TimeoutExpired:proc.kill();proc.wait()
