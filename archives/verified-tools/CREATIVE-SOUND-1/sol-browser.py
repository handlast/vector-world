from pathlib import Path
import json,hashlib,base64,io
from PIL import Image
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parent
src=root.parent/'creative-sound-joint-1'
exe=root.parent/'path/to/chromium'
def record(k,v):print(k,json.dumps(v,ensure_ascii=False),flush=True)
def open_page(b,base=False,mobile=False):
 p=b.new_page(viewport={'width':430 if mobile else 1120,'height':900 if mobile else 740},device_scale_factor=.5 if mobile else 1,is_mobile=mobile,has_touch=mobile)
 err=[];net=[]
 p.set_default_timeout(100000)
 p.on('pageerror',lambda e:err.append(str(e)))
 p.on('request',lambda r:net.append(r.url) if not r.url.startswith(('file:','data:')) else None)
 p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:')) else r.abort())
 p.goto((src/('baseline.html' if base else 'out/Vector-World-Corner.html')).as_uri())
 p.wait_for_function("document.querySelector('#parts').length===7")
 p.evaluate("""async()=>{window.m=await import('corner/tools/creative_corner/app.mjs');window.T=await import('corner/web/vendor/three/build/three.module.min.js');window.scene=m.platform.parent;
 window.sha=async a=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',a)),v=>v.toString(16).padStart(2,'0')).join('');
 window.hashGeo=async g=>Promise.all([...['position','normal','aCol','aUv','aSem'].map(k=>sha(g.attributes[k].array)),sha(g.index.array)]);
 window.snap=async()=>({board:m.board.list(),revision:m.board.revision,selected:m.selected,depth:m.board.historyDepth,geo:await hashGeo(m.baked.geometry),cam:m.camera.matrixWorld.toArray(),city:await Promise.all(m.city.blockBatches.map(b=>hashGeo(b.mesh.geometry))),gl:m.renderer.getContext().getError()});
 window.frame=()=>{m.renderer.render(scene,m.camera);return m.renderer.domElement.toDataURL()};
 window.pt=(x,y,z)=>{let q=new T.Vector3(x,y,z).project(m.camera),c=m.renderer.domElement.getBoundingClientRect();return[c.x+(q.x+1)*c.width/2,c.y+(1-q.y)*c.height/2]};
 window.Native=AudioContext;window.contexts=[];window.ctx=null;window.starts=[];window.resumes=[];window.chunks=[];
 window.AudioContext=class extends Native{constructor(...args){super(...args);contexts.push(this);ctx=this;}resume(){resumes.push([performance.now(),this.state,navigator.userActivation.isActive]);return super.resume();}};
 const set=AudioParam.prototype.setValueAtTime;AudioParam.prototype.setValueAtTime=function(v,t){this.solStart=v;return set.call(this,v,t)};
 const exp=AudioParam.prototype.exponentialRampToValueAtTime;AudioParam.prototype.exponentialRampToValueAtTime=function(v,t){this.solEnd=v;return exp.call(this,v,t)};
 const start=OscillatorNode.prototype.start;OscillatorNode.prototype.start=function(...args){let r=start.apply(this,args);starts.push({revision:m.board.revision,role:m.board.get(m.selected).part.role,wave:this.type,hz:this.frequency.solStart,end:this.frequency.solEnd,state:this.context.state,time:performance.now()});return r};
 const connect=AudioNode.prototype.connect;
 AudioNode.prototype.connect=function(dest,...rest){if(dest===this.context.destination&&!(this instanceof ScriptProcessorNode)){const tap=this.context.createScriptProcessor(1024,1,1);tap.onaudioprocess=e=>{const a=e.inputBuffer.getChannelData(0);if(a.some(x=>Math.abs(x)>1e-4))chunks.push({event:starts.length,buf:Array.from(a),peak:a.reduce((m,x)=>Math.max(m,Math.abs(x)),0),sampleRate:e.inputBuffer.sampleRate})};connect.call(this,tap);connect.call(tap,dest)}
 return connect.call(this,dest,...rest)};
 window.input=[];for(const kind of ['pointerup','click'])document.addEventListener(kind,e=>{if(e.target.id==='confirm-placement'||e.target.tagName==='CANVAS')input.push([kind,e.pointerType,e.isTrusted,performance.now(),m.board.revision])},true);
 window.state=()=>({revision:m.board.revision,length:m.board.list().length,feedback:m.getAppearanceFeedback(),starts:starts.length,ctxs:contexts.map(c=>c.state),preview:m.getPlacementPreview()?.valid??null})
 }""")
 return p,err,net
def picture(p,tag):
 data=base64.b64decode(p.evaluate('frame()').split(',')[1]);(root/(tag+'.png')).write_bytes(data);return hashlib.sha256(Image.open(io.BytesIO(data)).convert('RGBA').tobytes()).hexdigest()
def click(p,sel,mob=False):
 (p.locator(sel).tap if mob else p.locator(sel).click)()
def option(p,sel,mob=False):
 click(p,'#menu summary',mob);click(p,sel,mob);click(p,'#menu summary',mob)
def invariant(a,b):assert a==b,[k for k in a if a[k]!=b[k]]
def place(p,role,xy,mob=False,confirm='touch'):
 if p.locator('#add').get_attribute('aria-pressed')!='true':click(p,'#add',mob)
 if p.locator('[data-role='+role+']').get_attribute('aria-pressed')!='true':click(p,'[data-role='+role+']',mob)
 if mob:p.touchscreen.tap(*xy)
 else:p.mouse.move(*xy)
 pv=p.evaluate('m.getPlacementPreview()')
 assert pv and pv['valid'] and pv['part']['role']==role,pv
 before=p.evaluate('state()')
 if mob:
  if confirm=='touch':p.locator('#confirm-placement').tap()
  else:p.locator('#confirm-placement').click()
 else:p.mouse.click(*xy)
 p.wait_for_function('!m.getAppearanceFeedback().active')
 after=p.evaluate('state()')
 assert after['revision']==before['revision']+1 and after['length']==before['length']+1
 assert p.evaluate('m.board.get(m.selected).part')==pv['part']
 click(p,'#select-mode',mob)
 return before,after
def orbit(p):
 p.mouse.move(200,250);p.mouse.down();p.mouse.move(280,242);p.mouse.up();p.mouse.wheel(0,950)
 p.wait_for_function('m.camera.position.distanceTo(new T.Vector3(0,1.25,0))>10.98')
def save_audio(p,tag):
 import struct
 raw=p.evaluate('chunks')
 rows={}
 for r in raw:
  k=r['event'];a=rows.setdefault(k,{'samples':[],'peak':0,'rate':r['sampleRate']})
  a['samples'].extend(r['buf']);a['peak']=max(a['peak'],r['peak'])
 out={}
 for k,v in rows.items():
  buf=struct.pack('<%df'%len(v['samples']),*v['samples'])
  (root/(f'{tag}-event-{k}.f32')).write_bytes(buf)
  out[k]={'sha':hashlib.sha256(buf).hexdigest(),'peak':v['peak'],'nonzero':sum(abs(x)>1e-4 for x in v['samples']),'rate':v['rate']}
 return out
def desktop(b):
 old,err,net=open_page(b,True);initial=old.evaluate('snap()');oldpx=picture(old,'baseline-initial')
 xy=old.evaluate('pt(3.3,.18,-1.4)');place(old,'wood',xy);old_after=old.evaluate('snap()');p=old;px_after=picture(p,'baseline-wood')
 record('baseline default',p.evaluate('starts'));p.close();assert not err and not net
 p,err,net=open_page(b)
 invariant(initial,p.evaluate('snap()'));assert oldpx==picture(p,'candidate-initial')
 option(p,'#material-sound');invariant(initial,p.evaluate('snap()'));assert oldpx==picture(p,'candidate-opt-in-initial')
 # First actual placement in default mode identical to baseline.
 option(p,'#material-sound')
 xy=p.evaluate('pt(3.3,.18,-1.4)');_,a=place(p,'wood',xy);p.wait_for_timeout(300)
 assert a['feedback']['audioPlays']==1 and p.evaluate('starts[0].hz')==140
 invariant(old_after,p.evaluate('snap()'));assert px_after==picture(p,'candidate-wood')
 # Undo and opt-in, same type then four others.
 click(p,'#undo');option(p,'#material-sound')
 for i,role in enumerate(['wood','tile','concrete','metal','glass']):
  xy=p.evaluate('pt(3.3,.18,-1.4)');_,a=place(p,role,xy);p.wait_for_timeout(280)
  assert a['feedback']['audioPlays']==i+2 and a['starts']==i+2
  click(p,'#undo')
 record('candidate live starts',p.evaluate('starts'))
 assert p.evaluate('starts.slice(1).map(x=>x.wave)')==['triangle','square','sine','sine','sine']
 out=save_audio(p,'live');record('actual commit audio PCM',out)
 assert len(out)==6 and len({out[i]['sha'] for i in range(2,7)})==5 and all(0<x['peak']<=.25 for x in out.values())
 preserve=p.evaluate('snap()');option(p,'#material-sound');invariant(preserve,p.evaluate('snap()'))
 assert not err and not net and not preserve['gl']
 p.close()
def touch_and_fault(b):
 p,err,net=open_page(b,mobile=True)
 option(p,'#material-sound',True)
 def aim(role):
  if p.locator('#add').get_attribute('aria-pressed')!='true':click(p,'#add',True)
  if p.locator('[data-role='+role+']').get_attribute('aria-pressed')!='true':click(p,'[data-role='+role+']',True)
  for xyz in [(3.3,.18,-1.4),(3,.18,2.2),(2.7,.18,1.9),(-3,.18,1.7),(0,.18,3)]:
   xy=p.evaluate('a=>pt(...a)',xyz)
   if not p.evaluate('xy=>document.elementFromPoint(...xy)===m.renderer.domElement',xy):continue
   p.touchscreen.tap(*xy)
   pv=p.evaluate('m.getPlacementPreview()')
   if pv and pv['valid']:return xy
  assert False,'no valid anchor'
 xy=aim('tile');a=p.evaluate('state()');assert a['starts']==0 and a['revision']==7
 p.locator('#confirm-placement').tap();p.locator('#confirm-placement').evaluate('e=>e.click()');p.wait_for_function('!m.getAppearanceFeedback().active')
 s=p.evaluate('state()');assert s['starts']==1 and s['revision']==8;record('touch then duplicate click',s)
 click(p,'#undo',True)
 # Real context paused followed by a timed resume rejection: user placement still succeeds, not audible.
 xy=aim('tile');p.evaluate('async()=>{await ctx.suspend();ctx.resume=()=>Promise.reject(Error("test resume denial"))}');p.locator('#confirm-placement').tap();p.wait_for_function('!m.getAppearanceFeedback().active')
 s=p.evaluate('state()');assert s['revision']==10 and s['starts']==1 and s['feedback']['audioState']=='unavailable';record('pause resume rejected',s)
 click(p,'#undo',True)
 option(p,'#sound',True);xy=aim('wood');p.locator('#confirm-placement').tap();p.wait_for_function('!m.getAppearanceFeedback().active')
 s=p.evaluate('state()');assert s['revision']==12 and s['starts']==1 and s['feedback']['audioState']=='muted';record('muted still builds',s)
 click(p,'#undo',True);option(p,'#sound',True);p.wait_for_function('ctx.state==="running"')
 xy=aim('wood');p.locator('#confirm-placement').click();p.wait_for_function('!m.getAppearanceFeedback().active')
 s=p.evaluate('state()');assert s['revision']==14 and s['starts']==2;record('separate mouse confirmation',s)
 # New independent failure: real browser AudioContext closed unexpectedly by its owning device/service.
 click(p,'#undo',True);p.evaluate('ctx.close()');p.wait_for_function('ctx.state==="closed"')
 n=p.evaluate('contexts.length')
 xy=aim('glass');p.locator('#confirm-placement').tap();p.wait_for_function('!m.getAppearanceFeedback().active')
 s=p.evaluate('state()');record('external context close: next real gesture cannot recover',s)
 assert s['revision']==16 and s['starts']==2 and s['feedback']['audioState']=='closed' and p.evaluate('contexts.length')==n
 click(p,'#undo',True)
 option(p,'#sound',True);option(p,'#sound',True);p.wait_for_function('ctx.state==="running"')
 xy=aim('glass');p.locator('#confirm-placement').tap();p.wait_for_function('!m.getAppearanceFeedback().active')
 s=p.evaluate('state()');record('manual mute cycle recovery',s);assert s['revision']==18 and s['starts']==3 and p.evaluate('contexts.length')==n+1
 p.evaluate('m.close();m.close()');p.wait_for_function('contexts.every(c=>c.state==="closed")')
 assert p.evaluate('m.getAppearanceFeedback().audioState==="closed"') and not err and not net
 record('closed',p.evaluate('state()'));record('trusted input',p.evaluate('input'));p.close()
if __name__=='__main__':
 import sys
 with sync_playwright() as w:
  b=w.chromium.launch(executable_path=str(exe),headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
  record('browser',b.version)
  globals()[sys.argv[1]](b);b.close()
