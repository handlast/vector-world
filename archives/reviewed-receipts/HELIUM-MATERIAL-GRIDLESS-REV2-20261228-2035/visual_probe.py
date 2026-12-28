from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image, ImageChops
import os, json
root=Path('/tmp/vw-he-rev2-sol')
exe=Path('/workspace/scratch/47c84ac6d5b2/ascii-desktop-threejs-evidence/shell/chromium')
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=str(exe),headless=True,env={**os.environ,'LD_LIBRARY_PATH':str(exe.parent)},args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 outs=[]
 for kind in ['base','candidate','base']:
  p=b.new_page(viewport={'width':880,'height':640},device_scale_factor=1)
  errs=[];net=[];p.on('pageerror',lambda e:errs.append(str(e)));p.on('console',lambda m:errs.append(m.text) if m.type=='error' else None);p.on('request',lambda r:net.append(r.url) if not r.url.startswith(('file:','data:')) else None)
  p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:')) else r.abort())
  p.goto((root/f'material-{kind}.html').as_uri());p.wait_for_function("document.querySelector('#parts').length===7")
  s=p.evaluate("""async()=>{let m=await import('corner/tools/creative_corner/app.mjs');let gl=m.renderer.getContext();return {gl:gl.getError(),webgl2:gl instanceof WebGL2RenderingContext,draw:m.renderer.info.render.calls,programs:m.renderer.info.programs.length,camera:m.camera.position.toArray(),cityTris:m.city.blockBatches.reduce((a,b)=>a+b.mesh.geometry.index.count/3,0)}}""")
  fn=root/f'{kind}-{len(outs)}.png'
  p.screenshot(path=str(fn),timeout=90000)
  outs.append((str(fn),s,errs,net)); print(kind,s,errs,net,flush=True)
  p.close()
 b.close()
a,b,c=[Image.open(x[0]).convert('RGB') for x in outs]
print('DIFF_CANDIDATE', ImageChops.difference(a,b).getbbox(),'BASE_REPEAT',ImageChops.difference(a,c).getbbox(),flush=True)
(root/'visual-evidence.json').write_text(json.dumps(outs,indent=2))
