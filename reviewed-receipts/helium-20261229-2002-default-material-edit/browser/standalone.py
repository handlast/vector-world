from playwright.sync_api import sync_playwright
from pathlib import Path
import json,os,sys,time,math,hashlib
from urllib.parse import urlparse
from datetime import datetime,timezone
OUT=Path(__file__).resolve().parent
URL=os.environ.get('VW_URL','http://127.0.0.1:18477/tools/creative_corner/')
def open_test(pw, report):
 from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
 from threading import Thread
 from functools import partial
 global URL
 URL=os.environ.get("VW_URL",URL)
 if not os.environ.get('VW_URL'):
  root=os.environ.get('VW_ROOT','/tmp/vw-astra-1747')
  server=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=root))
  Thread(target=server.serve_forever,daemon=True).start()
  URL=f'http://127.0.0.1:{server.server_port}/tools/creative_corner/'
  report['root']=root
 b=pw.chromium.launch(executable_path='/workspace/scratch/47c84ac6d5b2/ascii-desktop-threejs-evidence/shell/chromium',env={**os.environ,'LD_LIBRARY_PATH':'/workspace/scratch/47c84ac6d5b2/ascii-desktop-threejs-evidence/shell'},headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 p=b.new_page(viewport={'width':1280,'height':800},device_scale_factor=0.625,has_touch=True)
 p.set_default_timeout(30000)
 errors=[];net=[];report.update({'errors':errors,'external':net,'url':URL,'browser':b.version,'start':datetime.now(timezone.utc).isoformat()})
 p.on('pageerror',lambda e:errors.append(str(e)))
 p.on('console',lambda m:errors.append(m.text) if m.type=='error' and not 'favicon' in m.text else None)
 p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:','blob:')) or urlparse(r.request.url).netloc==urlparse(URL).netloc else (net.append(r.request.url),r.abort()))
 p.goto(URL,wait_until='commit',timeout=90000)
 p.wait_for_function("document.querySelector('#parts')?.length===7",timeout=90000)
 p.evaluate("""async()=>{window.m=await import('corner/tools/creative_corner/app.mjs');window.T=await import('corner/web/vendor/three/build/three.module.min.js');
 window.canvas=m.renderer.domElement;
 window.pt=([x,z,y=.18])=>{let q=new T.Vector3(x,y,z).project(m.camera), px=(q.x+1)*innerWidth/2,py=(1-q.y)*innerHeight/2, el=document.elementFromPoint(px,py);
 let ray=new T.Raycaster();ray.setFromCamera({x:q.x,y:q.y},m.camera);let h=ray.intersectObjects([m.manual,m.platform,...m.city.blockBatches.map(b=>b.mesh)],false)[0];return {world:[x,y,z],screen:[px,py],hit:h?.object===m.platform?'platform':h?.object===m.manual?m.baked.memberAt(h):'other',target:el?.id||el?.tagName}}
 window.events=[];
 for (const typ of ['pointerdown','pointermove','pointerup','pointercancel','lostpointercapture','gotpointercapture','wheel'])window.addEventListener(typ,e=>{events.push({type:typ,at:performance.now(),trusted:e.isTrusted,id:e.pointerId,kind:e.pointerType,where:e.target.id||e.target.tagName,xy:[e.clientX,e.clientY],buttons:e.buttons,rev:m.board.revision,ghost:m.placementGhost.visible,cap:canvas.hasPointerCapture(e.pointerId??0),coalesced:e.getCoalescedEvents?.().length})},true);
 const hash=a=>{let h=2166136261;for(const x of new Uint8Array(a.buffer,a.byteOffset,a.byteLength))h=Math.imul(h^x,16777619);return(h>>>0).toString(16)};
 window.geo=g=>g?.index?[...['position','normal','aCol','aUv','aSem'].map(k=>g.attributes[k]?hash(g.attributes[k].array):null),hash(g.index.array)]:null;
 window.snap=()=>{let g=m.placementGhost, r=m.board.list(),gl=m.renderer.getContext(),dbg=gl.getExtension('WEBGL_debug_renderer_info');return {rev:m.board.revision,n:r.length,head:m.board.historyHead,rows:r.map(row=>[row.id,row.version,row.part.meta,row.part.role]),visible:g.visible,ghostBuffers:g.visible?geo(g.geometry):null,realBuffers:geo(m.baked.geometry),ghostTris:g.visible&&g.geometry.index?g.geometry.index.count/3:null,gesture:m.getGesturePreview?.()??null,
 active:document.querySelector('#draw-path')?.getAttribute('aria-pressed')??null,selected:m.selected,status:document.querySelector('footer').textContent,camera:[...m.camera.position.toArray(),...m.camera.quaternion.toArray()],metrics:m.getMaterialRealismDiagnostics(),gl:gl.getError(),gpu:dbg?gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL):null,webgl2:gl instanceof WebGL2RenderingContext}};
 }""")
 p.mouse.move(1120,470);p.mouse.wheel(0,920)
 settle(p)
 report['initial']=state(p)
 print('initial',summary(report['initial']),report['initial']['gpu'],report['initial']['camera'],flush=True)
 return b,p
def settle(p): p.evaluate('()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r())))')
def state(p):return p.evaluate('snap()')
def summary(s):return {k:s[k] for k in ['n','rev','active','visible','gesture','status']}
def screenshot(p,name):p.screenshot(path=str(OUT/(name+'.png')),timeout=60000)
def point(p,xyz):return p.evaluate('q=>pt(q)',xyz)
def wp(s,d=2.55):
 r=math.hypot(5.2,6.45)
 return [(6.45*s+5.2*d)/r,(-5.2*s+6.45*d)/r]
def pts(p,*xy):return [point(p,x)['screen'] for x in xy]
def persist(report,name):
 (OUT/(name+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2))
