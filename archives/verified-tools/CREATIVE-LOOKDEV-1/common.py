import os, json, pathlib, hashlib, io
from playwright.sync_api import sync_playwright
from PIL import Image
import numpy as np
ROOT=pathlib.Path(__file__).resolve().parent
OUT=ROOT/'evidence'
EXE=os.environ.get('CHROME','/path/to/chromium')
def browser(pw):
 return pw.chromium.launch(executable_path=EXE,headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
def page(b,base=False):
 p=b.new_page(viewport={'width':1120,'height':740},device_scale_factor=1)
 p.set_default_timeout(180000)
 errors=[];p.on('pageerror',lambda e: errors.append(str(e)))
 p.on('console',lambda e:errors.append(e.text[:200]) if e.type=='error' else None)
 p.on('request',lambda r:errors.append(r.url[:120]) if not r.url.startswith(('file:','data:')) else None)
 p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:')) else r.abort())
 p.goto((ROOT/('baseline.html' if base else 'out/Vector-World-Corner.html')).as_uri())
 p.wait_for_function("document.querySelector('#parts').length===7")
 p.evaluate("""async()=>{window.m=await import('corner/tools/creative_corner/app.mjs');window.T=await import('corner/web/vendor/three/build/three.module.min.js');window.scene=m.platform.parent;
 window.pt=(x,y,z)=>{let q=new T.Vector3(x,y,z).project(m.camera);return [(q.x+1)*innerWidth/2,(1-q.y)*innerHeight/2]};
 window.hash=async a=>[...new Uint8Array(await crypto.subtle.digest('SHA-256',a))].map(v=>v.toString(16).padStart(2,'0')).join('');
 window.geo=async g=>Promise.all([...['position','normal','aCol','aUv','aSem'].map(k=>hash(g.attributes[k].array)),hash(g.index.array)]);
 window.info=async()=>{let gl=m.renderer.getContext(),s=scene.children.find(x=>x.isDirectionalLight),h=scene.children.find(x=>x.isHemisphereLight);return {gl:gl.getError(),renderer:gl.getParameter(gl.getExtension('WEBGL_debug_renderer_info').UNMASKED_RENDERER_WEBGL),webgl:gl.getParameter(gl.VERSION),cam:m.camera.matrixWorld.toArray(),proj:m.camera.projectionMatrix.toArray(),seed:m.city.info().seed,preset:m.city.state.preset,city:await Promise.all(m.city.blockBatches.map(x=>geo(x.mesh.geometry))),street:await geo(m.city.group.getObjectByName('city-streetscape').geometry),board:m.board.list(),revision:m.board.revision,selected:m.selected,manual:await geo(m.manual.geometry),shadow:await hash(m.city.state.sun.tex.image.data),direct:[s.position.toArray(),s.color.toArray(),s.intensity],ambient:[h.color.toArray(),h.groundColor.toArray(),h.intensity]}};
 window.frame=()=>{m.renderer.render(scene,m.camera);return m.renderer.domElement.toDataURL()};}""")
 assert not errors,errors
 return p,errors
def snap(p,tag):
 import base64
 data=base64.b64decode(p.evaluate('frame()').split(',')[1])
 (OUT/(tag+'.png')).write_bytes(data)
 result=p.evaluate('info()')
 assert not result['gl']
 result['pixels']=hashlib.sha256(Image.open(io.BytesIO(data)).convert('RGBA').tobytes()).hexdigest()
 (OUT/(tag+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=1))
 print(tag,result['seed'],result['preset'],result['pixels'],flush=True)
 return result
def menu(p,state=True):
 if p.locator('#menu').evaluate('e=>e.open')!=state:p.click('#menu summary')
if __name__=='__main__':
 with sync_playwright() as pw:
  b=browser(pw)
  p,err=page(b,True)
  print('baseline',b.version,p.locator('#lighting').count(),p.evaluate('m.city.state.preset'))
  assert p.locator('#lighting').count()==0
  snap(p,'old-home')
  menu(p);p.click('#street');menu(p,False);snap(p,'old-street')
  assert not err,err
  b.close()
