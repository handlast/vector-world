from pathlib import Path
from playwright.sync_api import sync_playwright
import os,base64,hashlib,json,math
out=Path(__file__).parent
R=dict(errors=[],external=[],dialogs=[])
def persist():(out/'browser.json').write_text(json.dumps(R,ensure_ascii=False,indent=2))
def settle():p.evaluate('()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r())))')
def launch():
 global b,p
 shell='/workspace/scratch/47c84ac6d5b2/ascii-desktop-threejs-evidence/shell'
 b=pw.chromium.launch(executable_path=shell+'/chromium',env={**os.environ,'LD_LIBRARY_PATH':shell},headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 p=b.new_page(viewport={'width':1280,'height':800},device_scale_factor=.4,accept_downloads=True)
 p.set_default_timeout(120000);R['browser']=b.version
 p.on('pageerror',lambda e:R['errors'].append(str(e)[:300]));p.on('console',lambda m:R['errors'].append(m.text[:450]) if m.type=='error' and 'favicon' not in m.text else None)
 p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:','blob:')) else (R['external'].append(r.request.url),r.abort()))
 p.goto((out/'Corner.html').resolve().as_uri(),wait_until='commit')
 p.wait_for_function("document.querySelector('#parts')?.length===7")
 p.evaluate("""async()=>{window.m=await import('corner/tools/creative_corner/app.mjs');window.T=await import('corner/web/vendor/three/build/three.module.min.js');window.canvas=m.renderer.domElement;window.board=m.board;
 window.pt=([x,z])=>{const q=new T.Vector3(x,.18,z).project(m.camera);return [(q.x+1)*640,(1-q.y)*400]}
 }""")
 print('launch',p.evaluate('[typeof Buffer,m.board.revision,m.city.group.name]'),flush=True)
def snap(k):
 d=p.evaluate("""async()=>{
 const {renderer,camera,manual,baked,city}=m;camera.updateMatrixWorld();city.update(camera,0);renderer.render(manual.parent,camera);
 const data=canvas.toDataURL(),gl=renderer.getContext(),dbg=gl.getExtension('WEBGL_debug_renderer_info'),g=baked.geometry;
 const hash=async a=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',a)),x=>x.toString(16).padStart(2,'0')).join('');
 const rows=JSON.stringify(board.list()),sha=await hash(new TextEncoder().encode(rows));
 const six=await Promise.all(['position','normal','aUv','aCol','aSem','index'].map(a=>hash(a==='index'?g.index.array:g.attributes[a].array)));
 return {same:m.board===board,source:sha,rows:JSON.parse(rows),six,n:board.list().length,rev:board.revision,h:board.historyDepth,sel:m.selected,seed:document.querySelector('#seed').value,look:city.state.preset,pos:camera.position.toArray(),target:m.getCameraTarget(),data,gl:gl.getError(),gpu:dbg?gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL):null,links:renderer.info.programs.map(x=>gl.getProgramParameter(x.program,gl.LINK_STATUS)),note:document.querySelector('#file-note').textContent}
 }""")
 data=base64.b64decode(d.pop('data').split(',')[1]);(out/(k+'.png')).write_bytes(data);d['png']=hashlib.sha256(data).hexdigest()
 R[k]=d;persist();print(k,d['n'],d['rev'],d['h'],d['seed'],d['look'],d['note'],d['png'][:10],flush=True)
 assert d['same'] and d['gl']==0 and all(d['links'])
 return d
def menu():
 if not p.evaluate("document.querySelector('#menu').open"):p.locator('#menu summary').click()
def load(path,accept=True):
 menu()
 def dialog(d):
  R['dialogs'].append(d.message)
  if accept:d.accept()
  else:d.dismiss()
 p.on('dialog',dialog)
 with p.expect_file_chooser() as ch:p.locator('#load-work').click()
 ch.value.set_files(path)
 p.wait_for_function("!document.querySelector('#file-note').textContent.includes('正在读取')")
 p.remove_listener('dialog',dialog)
 print('open',p.locator('#file-note').inner_text(),flush=True)
def draw(s1,s2):
 p.mouse.move(1120,470);p.mouse.wheel(0,920);settle()
 p.locator('#draw-path').click();settle()
 def point(s):
  r=math.hypot(5.2,6.45);return p.evaluate('q=>pt(q)',[(6.45*s+5.2*2.55)/r,(-5.2*s+6.45*2.55)/r])
 q=point(s1);z=point(s2);p.mouse.move(*q);p.mouse.down();p.mouse.move(*z);p.mouse.up();settle();p.keyboard.press('Escape');settle()
 print('draw',p.evaluate('[m.board.list().length,m.board.revision]'),flush=True)
with sync_playwright() as pw:
 try:
  launch()
  p.locator('#move-selected').click()
  p.mouse.move(500,414);p.mouse.down();p.mouse.move(521,418)
  p.context.new_cdp_session(p).send('Input.dispatchMouseEvent',{'type':'mouseReleased','x':565,'y':426,'button':'left','buttons':0,'clickCount':1,'pointerType':'mouse'})
  settle();assert p.evaluate('board.revision')==8
  draw(-4,-2);assert p.evaluate('board.revision')==9
  menu();p.locator('#seed').fill('23');p.locator('#district button').click();p.locator('#lighting').select_option('dusk');p.locator('#home').click();settle()
  a=snap('A1')
  with p.expect_download(timeout=20000) as dl:p.locator('#save-work').click()
  path=out/'actual.json';dl.value.save_as(path)
  packet=json.loads(path.read_text());assert packet['records']==a['rows'];print('saved',packet['district'],flush=True)
  b.close()
  launch();menu();mid=snap('B')
  load(path,False);cancel=snap('cancel');assert cancel=={**mid,'note':cancel['note']}
  bad=json.loads(path.read_text());bad['records'][0]['part']['meta']['construction']='unknown';tmp=out/'bad.json';tmp.write_text(json.dumps(bad))
  load(tmp);fail=snap('bad');assert fail=={**mid,'note':fail['note']}
  load(path);settle();end=snap('A2')
  for k in ['six','source','sel','seed','look','n','rows','png']:assert a[k]==end[k],k
  assert end['h']==0 and p.locator('#undo').is_disabled()
  p.locator('#menu summary').click();draw(2,4)
  assert p.evaluate('board.historyDepth')==1
  p.keyboard.press('Control+z');settle();menu();p.locator('#home').click();settle();undo=snap('undo');assert undo['six']==end['six'] and undo['source']==end['source']
  assert not R['errors'] and not R['external'];R['complete']=True
 finally:persist()
