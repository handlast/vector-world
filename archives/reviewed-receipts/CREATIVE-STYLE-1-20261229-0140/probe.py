from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image,ImageChops
import hashlib,base64,io,json
root=Path(__file__).resolve().parent
src=root.parent/'terrace-joint-review'
import os
exe=Path(os.environ['CHROME'])
def open_page(b,base=False,mobile=False,size=None):
 p=b.new_page(viewport=size or {'width':430 if mobile else 1120,'height':900 if mobile else 740},is_mobile=mobile,has_touch=mobile,device_scale_factor=1)
 p.set_default_timeout(100000)
 errors=[];net=[]
 p.on('pageerror',lambda e:errors.append(str(e)))
 p.on('request',lambda r:net.append(r.url) if not r.url.startswith(('file:','data:')) else None)
 p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:')) else r.abort())
 p.goto((src/('baseline.html' if base else 'out/Vector-World-Corner.html')).as_uri())
 p.wait_for_function("document.querySelector('#parts')?.length===7")
 p.evaluate("""async()=>{window.m=await import('corner/tools/creative_corner/app.mjs');window.T=await import('corner/web/vendor/three/build/three.module.min.js');window.scene=m.platform.parent;
 window.hash=async a=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',a))).map(n=>n.toString(16).padStart(2,'0')).join('');
 window.geo=async g=>Promise.all([...['position','normal','aCol','aUv','aSem'].map(k=>hash(g.attributes[k].array)),hash(g.index.array)]);
 window.snap=async()=>{const city=m.city,mat=m.manual.material;return {board:m.board.list(),revision:m.board.revision,selected:m.selected,history:m.board.historyHead,manual:await geo(m.baked.geometry),cam:m.camera.matrixWorld.toArray(),proj:m.camera.projectionMatrix.toArray(),gl:m.renderer.getContext().getError(),city:await Promise.all(city.blockBatches.map(x=>geo(x.mesh.geometry))),seed:city.info().seed,art:city.district.art??'stock',preset:city.state.preset,binding:(Array.isArray(mat)?mat[0]:mat)===city.blockBatches[0].mesh.material,glassBound:!m.baked.hasGlass||mat[1]===m.creativeGlass,cityScene:city.group.parent===scene,cityCount:scene.children.filter(x=>x.name==='tokyo-city').length}};
 window.frame=()=>{m.renderer.render(scene,m.camera);return m.renderer.domElement.toDataURL()};window.pt=(x,y,z)=>{let q=new T.Vector3(x,y,z).project(m.camera),c=m.renderer.domElement.getBoundingClientRect();return [c.x+(q.x+1)*c.width/2,c.y+(1-q.y)*c.height/2]};
 window.events=[];document.addEventListener('change',e=>events.push([e.target.id,e.target.value,e.isTrusted]),true);}""")
 return p,errors,net
def picture(p,tag):
 data=base64.b64decode(p.evaluate('frame()').split(',')[1]);(root/(tag+'.png')).write_bytes(data)
 return hashlib.sha256(Image.open(io.BytesIO(data)).convert('RGBA').tobytes()).hexdigest()
def click(p,sel,mob):
 (p.locator(sel).tap if mob else p.locator(sel).click)()
def menu(p,state,mob):
 if p.locator('#menu').evaluate('e=>e.open')!=state:click(p,'#menu summary',mob)
def style(p,val,mob):
 menu(p,True,mob)
 sel=p.locator('#art')
 if mob:
  sel.tap()
  p.keyboard.press('End' if val=='terrace' else 'Home');p.keyboard.press('Enter')
 else:
  sel.focus();p.keyboard.press('End' if val=='terrace' else 'Home')
 assert sel.input_value()==val
 assert p.evaluate('m.city.district.art??"stock"')==val
 menu(p,False,mob)
def same(a,b,keys):assert all(a[k]==b[k] for k in keys),[k for k in keys if a[k]!=b[k]]
def write(k,x):print(k,json.dumps(x,ensure_ascii=False),flush=True)
stable=['board','revision','selected','history','manual','cam','proj','seed','preset']
def place(p,mob,role='wood',family=True):
 click(p,'#add',mob);click(p,'[data-role='+role+']',mob)
 for xyz in [(3.3,.18,-1.4),(3,.18,2.2),(2.7,.18,1.9),(-3,.18,1.7),(0,.18,3)]:
  xy=p.evaluate('a=>pt(...a)',xyz)
  if not p.evaluate('xy=>document.elementFromPoint(...xy)===m.renderer.domElement',xy):continue
  if mob:p.touchscreen.tap(*xy)
  else:p.mouse.move(*xy)
  pv=p.evaluate('m.getPlacementPreview()')
  if pv and pv['valid'] and (not family or pv.get('childCount',0)>1):break
 assert pv and pv['valid'] and pv['part']['role']==role,pv
 if mob:click(p,'#confirm-placement',mob)
 else:p.mouse.click(*xy)
 return pv
def rig(b,mob):
 tag='mobile' if mob else 'desktop'
 old,err,net=open_page(b,True,mob)
 menu(old,True,mob);click(old,'#street',mob);menu(old,False,mob)
 bp=picture(old,tag+'-baseline-street');bs=old.evaluate('snap()');old.close()
 assert not err and not net
 p,err,net=open_page(b,False,mob)
 menu(p,True,mob);click(p,'#street',mob);menu(p,False,mob)
 a=picture(p,tag+'-stock');as_=p.evaluate('snap()')
 same(bs,as_,stable+['city'])
 assert a==bp
 style(p,'terrace',mob);t=picture(p,tag+'-terrace');ts=p.evaluate('snap()')
 same(as_,ts,stable)
 assert t!=a and ts['city']!=as_['city'] and ts['binding'] and ts['cityCount']==1 and ts['cityScene']
 style(p,'stock',mob);r=picture(p,tag+'-return');rs=p.evaluate('snap()')
 same(as_,rs,stable+['city']);assert r==a
 menu(p,True,mob)
 geom=p.evaluate("""()=>Object.fromEntries(['#menu .surface','#art','#lighting','#seed','#district button','#street','#home','#sound'].map(id=>[id,document.querySelector(id).getBoundingClientRect().toJSON()]))""")
 p.screenshot(path=root/(tag+'-menu.png'))
 assert all(x['left']>=0 and x['right']<=p.viewport_size['width'] and x['top']>=0 and x['bottom']<=p.viewport_size['height'] for x in geom.values()),geom
 click(p,'#home',mob);menu(p,False,mob)
 style(p,'terrace',mob)
 before=p.evaluate('snap()')
 pv=place(p,mob,'glass',True)
 p.wait_for_function('!m.getAppearanceFeedback().active')
 click(p,'#select-mode',mob)
 after=p.evaluate('snap()')
 assert after['revision']==before['revision']+1 and after['glassBound'] and after['binding'] and len(after['board'])==8
 editedPic=picture(p,tag+'-terrace-glass')
 style(p,'stock',mob);ed_st=p.evaluate('snap()')
 same(after,ed_st,stable);assert ed_st['glassBound'] and ed_st['binding']
 picture(p,tag+'-stock-glass')
 style(p,'terrace',mob);ed_ret=p.evaluate('snap()')
 same(after,ed_ret,stable+['city']);assert picture(p,tag+'-terrace-glass-return')==editedPic
 click(p,'#undo',mob);un=p.evaluate('snap()')
 assert un['manual']==before['manual'] and len(un['board'])==7 and un['art']=='terrace'
 assert not err and not net and not un['gl'],(err,net,un['gl'])
 write(tag,{'baseline_exact':a,'terrace':t,'return':r,'glass_preview_children':pv['childCount'],'undo_exact_manual':un['manual']==before['manual'],'real_changes':p.evaluate('events.filter(x=>x[0]==="art")'),'menu':geom,'errors':err,'net':net})
 p.close()
def cramped(b):
 p,err,net=open_page(b,mobile=True,size={'width':320,'height':568})
 menu(p,True,True);p.screenshot(path=root/'compact-menu.png')
 results=p.evaluate("""()=>Object.fromEntries(['#menu .surface','#art','#lighting','#seed','#district button','#street','#home','#sound'].map(id=>{let e=document.querySelector(id),r=e.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2,hit=document.elementFromPoint(x,y);return [id,{rect:r.toJSON(),hit:hit?.id||hit?.tagName||null,ok:!!hit&&(e===hit||e.contains(hit))}]}))""")
 write('compact',results)
 p.close()
if __name__=='__main__':
 with sync_playwright() as w:
  b=w.chromium.launch(executable_path=str(exe),headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
  for mob in [False,True]:rig(b,mob)
  cramped(b)
  b.close()
