from pathlib import Path
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from functools import partial
from threading import Thread
from playwright.sync_api import sync_playwright
from PIL import Image,ImageChops
import os,json,hashlib,base64
root=Path('lane').resolve();out=Path('browser-direct');out.mkdir(exist_ok=True)
class Quiet(SimpleHTTPRequestHandler):
 def log_message(self,*args): pass
h=ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=str(root)));Thread(target=h.serve_forever,daemon=True).start()
exe='/workspace/scratch/47c84ac6d5b2/root-evidence-v32.RXOfpV/bin/chromium'
err=[];console=[]
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=exe,headless=True,env={**os.environ,'LD_LIBRARY_PATH':str(Path(exe).parent)},args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 p=b.new_page(viewport={'width':640,'height':420},device_scale_factor=1)
 p.on('pageerror',lambda e:err.append(str(e)))
 p.on('console',lambda m:console.append(m.text) if m.type=='error' else None)
 p.goto(f'http://127.0.0.1:{h.server_port}/tools/creative_corner/index.html',timeout=60000)
 p.wait_for_function("document.querySelector('#parts').length===7",timeout=60000)
 p.evaluate("async()=>{window.m=await import('./app.mjs');window.orig={...m.city.state.on};}")
 frames=[]; canvas=p.locator('canvas').first
 for label,mode in [('A1',0),('B2',1),('B3',2),('A2',0)]:
  data=p.evaluate("mode=>{m.city.setFlags({...orig,celMode:mode});m.renderer.render(m.manual.parent,m.camera);return {mode:m.city.uniforms.uFc.value.w,revision:m.board.revision,cam:m.camera.position.toArray(),n:m.board.list().length,png:m.renderer.domElement.toDataURL('image/png')}}",mode)
  target=out/(label+'.png');target.write_bytes(base64.b64decode(data.pop('png').split(',')[1]))
  data.update(label=label,error=p.evaluate("m.renderer.getContext().getError()"),sha256=hashlib.sha256(target.read_bytes()).hexdigest())
  frames.append(data)
 p.close();b.close()
 def pixels(a,b):
  im=ImageChops.difference(Image.open(out/(a+'.png')).convert('RGB'),Image.open(out/(b+'.png')).convert('RGB'))
  return sum(1 for v in im.getdata() if v!=(0,0,0))
 result={'frames':frames,'pixels':{'A1_B2':pixels('A1','B2'),'A1_B3':pixels('A1','B3'),'A1_A2':pixels('A1','A2')},'pageerrors':err,'console_errors':console}
 (out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(result,ensure_ascii=False))
