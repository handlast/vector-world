from common import *
with sync_playwright() as pw:
 b=browser(pw)
 p=b.new_page(viewport={'width':1280,'height':800},has_touch=True,device_scale_factor=.25)
 p.set_default_timeout(90000)
 err=[]
 p.on('pageerror',lambda e:err.append(str(e)))
 p.on('request',lambda r:err.append(r.url[:120]) if not r.url.startswith(('file:','data:')) else None)
 p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:')) else r.abort())
 p.goto((ROOT/'out/Vector-World-Corner.html').as_uri())
 p.wait_for_function("document.querySelector('#parts').length===7")
 p.evaluate("""async()=>{
 window.m=await import('corner/tools/creative_corner/app.mjs');window.T=await import('corner/web/vendor/three/build/three.module.min.js');
 window.pt=(x,y,z)=>{let q=new T.Vector3(x,y,z).project(m.camera);return [(q.x+1)*innerWidth/2,(1-q.y)*innerHeight/2]};
 window.events=[];window.notes=[];
 document.addEventListener('pointerup',e=>events.push([e.target.id||e.target.tagName,e.isTrusted,e.pointerType,performance.now()]),true);
 const start=OscillatorNode.prototype.start;
 OscillatorNode.prototype.start=function(...args){let r=start.apply(this,args);notes.push([m.board.revision,m.selected,m.board.get(m.selected).part.role,this.type,this.context.state,performance.now()]);return r};
 }""")
 menu(p);p.click('#material-sound');menu(p,False);p.tap('#add-post')
 a,c=p.evaluate('[pt(3.3,.18,-1.4),pt(3.6,.18,.6)]')
 print('aim',a,c)
 p.touchscreen.tap(*a)
 assert p.evaluate('m.getPlacementPreview()?.valid')
 bb=p.locator('#confirm-placement').bounding_box()
 p.touchscreen.tap(bb['x']+bb['width']/2,bb['y']+bb['height']/2)
 p.mouse.click(*c)
 ev,notes,rev,fb=p.evaluate('[events,notes,m.board.revision,m.getAppearanceFeedback()]')
 print('trusted inputs',ev,'starts',notes,'revision',rev,fb)
 assert len(notes)==2 and [n[0] for n in notes]==[8,9] and notes[0][1]!=notes[1][1] and rev==9 and fb['audioPlays']==2
 assert [x[1:3] for x in ev[-2:]]==[[True,'touch'],[True,'mouse']]
 print('gap ms',ev[-1][-1]-ev[-2][-1])
 p.click('#select-mode')
 p.select_option('#construction-select','runningBond')
 pre=p.evaluate('[m.board.revision,m.board.get(m.selected),m.baked.totalChildren]')
 p.click('#advanced summary');p.fill('#widthM','500');p.press('#widthM','Enter')
 post=p.evaluate('[m.board.revision,m.board.get(m.selected),m.baked.totalChildren]')
 print('width 500',p.locator('footer').inner_text(),pre[0],post[0])
 assert pre==post and p.locator('footer').get_attribute('data-level')=='error'
 assert p.evaluate("notes.length===2&&m.getAppearanceFeedback().audioPlays===2")
 print('errors/network',err);assert not err
 b.close()
