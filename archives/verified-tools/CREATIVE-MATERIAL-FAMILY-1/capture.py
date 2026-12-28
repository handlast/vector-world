from pathlib import Path
from playwright.sync_api import sync_playwright
import os, shutil
root=Path(__file__).resolve().parent
exe=Path(os.environ.get('CHROME') or shutil.which('chromium') or '/usr/bin/chromium')
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=str(exe),headless=True,env={**os.environ,'LD_LIBRARY_PATH':str(exe.parent)},args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 p=b.new_page(viewport={'width':1400,'height':850},device_scale_factor=1)
 errors=[];net=[];p.on('pageerror',lambda e: errors.append(str(e)));p.on('request',lambda r:net.append(r.url) if not r.url.startswith(('data:','file:')) else None)
 p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('data:','file:')) else r.abort())
 p.goto((root/'Material-Family-Evidence.html').as_uri())
 p.wait_for_function("document.body.dataset.ready==='yes'")
 print(p.evaluate('result'),errors,net,flush=True)
 assert p.evaluate('result.gl')==0 and not errors and not net
 p.screenshot(path=str(root/'panel-family.png'),timeout=90000)
 b.close()
