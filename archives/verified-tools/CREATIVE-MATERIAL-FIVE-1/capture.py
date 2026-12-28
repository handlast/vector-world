from pathlib import Path
from playwright.sync_api import sync_playwright
import os
root=Path(__file__).resolve().parent;exe=root.parent/'ascii-desktop-threejs-evidence/shell/chromium'
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=str(exe),headless=True,env={**os.environ,'LD_LIBRARY_PATH':str(exe.parent)},args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 p=b.new_page(viewport={'width':1500,'height':1490},device_scale_factor=1)
 errors=[];net=[];p.on('pageerror',lambda e:errors.append(str(e)));p.on('request',lambda r:net.append(r.url) if not r.url.startswith(('data:','file:')) else None)
 p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('data:','file:')) else r.abort())
 p.goto((root/'Material-Five-Evidence.html').as_uri())
 p.wait_for_function("document.body.dataset.ready==='yes'")
 print(p.evaluate('result'),errors,net,flush=True)
 assert p.evaluate('result.gl')==0 and not errors and not net
 p.screenshot(path=str(root/'five-materials.png'),timeout=90000)
 p.evaluate('previewGlass(1)')
 p.screenshot(path=str(root/'glass-opaque-control.png'),timeout=90000)
 p.evaluate('previewGlass(.28)')
 p.screenshot(path=str(root/'glass-restored.png'),timeout=90000)
 b.close()
