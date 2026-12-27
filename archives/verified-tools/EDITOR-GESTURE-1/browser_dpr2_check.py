import os,json
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from threading import Thread
from playwright.sync_api import sync_playwright
class Quiet(SimpleHTTPRequestHandler):
 def log_message(self,*args): pass
with ThreadingHTTPServer(('127.0.0.1',0),Quiet) as server, sync_playwright() as p:
 Thread(target=server.serve_forever,daemon=True).start()
 b=p.chromium.launch(executable_path=os.environ['CHROME'],headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
 page=b.new_page(viewport={'width':1000,'height':720},device_scale_factor=2)
 page.goto(f'http://127.0.0.1:{server.server_port}/tools/editor_gesture/')
 page.wait_for_function("document.querySelector('#state').textContent.includes('就绪')")
 page.evaluate('''async()=>{window.demo=await import('./example.mjs');window.canvas=document.querySelector('canvas');window.state=()=>({dpr:devicePixelRatio,css:canvas.clientWidth,buffer:canvas.width,rev:demo.board.revision,depth:demo.board.historyDepth,selected:demo.editor.selected,preview:demo.editor.preview?.meta.widthM,width:demo.board.get('studio/A').part.meta.widthM,other:demo.board.get('studio/B').part.meta,enabled:demo.controls.enabled,status:demo.editor.status,canUndo:demo.editor.canUndo})}''')
 initial=page.evaluate('state()'); assert initial['buffer']==2*initial['css']; print('initial',json.dumps(initial))
 # Same CSS pointer coordinates, independently measure real device pixel ratio, different drag distance.
 page.mouse.move(405,276);page.mouse.down();page.mouse.move(430,276,steps=5);page.wait_for_function('demo.editor.preview!==null')
 mid=page.evaluate('state()');assert mid['selected']=='studio/A' and mid['rev']==2 and mid['preview']>initial['width']
 page.mouse.up();page.wait_for_function('demo.board.revision===3');committed=page.evaluate('state()');assert committed['width']>initial['width'] and committed['depth']==3 and committed['other']==initial['other']; print('dpr2 commit',json.dumps(committed))
 page.click('#undo');page.wait_for_function('demo.board.revision===4');assert page.evaluate('state().width')==initial['width']
 # Actual hide of mesh while an active valid drag has captured input must not mutate state.
 page.mouse.move(405,276);page.mouse.down();page.mouse.move(430,276,steps=3);page.wait_for_function('demo.editor.preview!==null');page.evaluate('demo.editor.mesh.visible=false');page.mouse.up();page.wait_for_function('demo.editor.selected===null');hidden=page.evaluate('state()');assert hidden['rev']==4 and hidden['width']==initial['width'] and hidden['enabled']; print('hidden rejection',json.dumps(hidden)); page.evaluate('demo.editor.mesh.visible=true')
 # Validate immediate foreign edit makes undo unavailable after normal gesture.
 page.mouse.move(405,276);page.mouse.down();page.mouse.move(430,276,steps=3);page.mouse.up();page.wait_for_function('demo.board.revision===5');page.evaluate("demo.board.move('studio/B',{dxM:0.1});demo.editor.refresh()");foreign=page.evaluate('state()');assert not foreign['canUndo'] and foreign['rev']==6;print('foreign undo protected',json.dumps(foreign))
 b.close();server.shutdown()
