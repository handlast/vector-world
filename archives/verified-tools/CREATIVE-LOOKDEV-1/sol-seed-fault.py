from pathlib import Path
from playwright.sync_api import sync_playwright
import os, json
root=Path(__file__).resolve().parent
source=Path(os.environ.get('LOOKDEV_EVIDENCE_ROOT', '.') ).resolve()
exe=Path(os.environ['CHROME'])
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=str(exe),headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 for tag,html in [('base',source/'baseline.html'),('joint',source/'out/Vector-World-Corner.html')]:
  p=b.new_page(viewport={'width':860,'height':640})
  p.set_default_timeout(90000)
  errors=[];net=[]
  p.on('pageerror',lambda e:errors.append(str(e)))
  p.on('request',lambda r:net.append(r.url) if not r.url.startswith(('file:', 'data:')) else None)
  p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:', 'data:')) else r.abort())
  p.goto(html.as_uri());p.wait_for_function("document.querySelector('#parts')?.length===7")
  p.evaluate("""async()=>{window.m=await import('corner/tools/creative_corner/app.mjs');const scene=m.platform.parent;window.read=()=>({seed:m.city.info().seed,attached:scene.children.includes(m.city.group),ready:m.manual.material===m.city.blockBatches[0].mesh.material,preset:m.city.state.preset,revision:m.board.revision,ids:m.board.list().map(x=>x.id)})}""")
  p.locator('#menu summary').click()
  if tag=='joint':p.locator('#lighting').select_option('warm_oblique_dusk')
  before=p.evaluate('read()')
  p.evaluate("""()=>{m.city.state.sun.tex.addEventListener('dispose',()=>{throw Error('injected disposer exception')})}""")
  p.locator('#seed').fill('17');p.locator('#district button').click()
  after=p.evaluate('read()')
  print(tag,json.dumps({'before':before,'after':after,'footer':p.locator('footer').inner_text(),'pageErrors':errors,'net':net}),flush=True)
  assert not errors and not net
  p.close()
 b.close()
