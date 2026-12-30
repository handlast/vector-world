from pathlib import Path
from playwright.sync_api import sync_playwright, TimeoutError as BrowserTimeout
import os, sys, math, json, hashlib, base64, traceback, time

out=Path(__file__).resolve().parent
workspace=Path(os.environ.get('VW_WORKSPACE',out.parent.parent))
chromium=workspace/'ascii-desktop-threejs-evidence/shell/chromium'
case=sys.argv[1]
mobile=case.startswith('touch')
width,height={'desk':(1280,800),'touch360':(360,740),'touch430':(430,900),'ab':(1280,800),'cp-ab':(1280,800),'cp-fps':(1280,800),'cp-negative':(1280,800),'direct-wall':(1280,800),'direct-floor':(1280,800),'direct-fps':(1280,800),'direct-no':(1280,800),'direct-compare':(1280,800),'cp-chord':(1280,800),'lock':(1280,800),'safety':(1280,800)}[case]
result=dict(case=case,tree=(out/'TREE').read_text().strip(),htmlSha=hashlib.sha256((out/'Corner.html').read_bytes()).hexdigest(),checks=[],errors=[],external=[],states={})
def persist(): (out/f'{case}.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
def check(name,test):
    result['checks'].append([name,bool(test)])
    persist()
    print(name,bool(test),flush=True)
    if not test: raise AssertionError(name)
def close_enough(a,b):return math.dist(a,b)<1e-10

with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=str(chromium),headless=True,env={**os.environ,'LD_LIBRARY_PATH':str(chromium.parent)},args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
    def setup(file='Corner.html'):
        ctx=browser.new_context(viewport=dict(width=width,height=height), device_scale_factor=.38 if not mobile else .5,has_touch=mobile,is_mobile=mobile)
        p=ctx.new_page()
        p.set_default_timeout(35000)
        p.on('pageerror',lambda e:result['errors'].append(str(e)))
        p.on('console',lambda m:result['errors'].append(m.text) if m.type=='error' and 'favicon' not in m.text else None)
        p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:','blob:')) else (result['external'].append(r.request.url),r.abort()))
        p.add_init_script("""window.rawInput=[];for(const type of ['pointermove','pointerup','mousedown','mouseup','mousemove','lostpointercapture'])window.addEventListener(type,e=>{if(window.rawInput.length<1400)rawInput.push([type,e.target.id||e.target.tagName,e.button,e.buttons,e.clientX,e.clientY,e.movementX,e.movementY])},true)""")
        p.goto((out/file).as_uri(),wait_until='commit')
        p.wait_for_function("document.querySelector('#parts')?.length===7",timeout=180000)
        p.evaluate("""async()=>{
          window.m=await import('corner/tools/creative_corner/app.mjs');
          window.THREE=await import('corner/web/vendor/three/build/three.module.min.js');
          window.actual={board:m.board,scene:m.manual.parent,city:m.city};
          window.inputs=[];
          for(const type of ['pointerdown','pointerup','mousedown','mouseup','keydown','keyup','pointercancel','pointerlockchange','blur'])
            document.addEventListener(type,e=>inputs.push([type,e.target.id||e.target.tagName,e.button,e.buttons,e.code,e.isTrusted]),true);
          const {bakeCreativeParts}=await import('corner/tools/creative_corner/creative_material_consumer.mjs');
          window.newGeo=async ids=>{
            const g=bakeCreativeParts(m.board.list().filter(r=>ids.includes(r.id)).map(r=>r.part)).geometry;
            try{return await window.sixHashes(g);}finally{g.dispose();}
          };
          window.sixHashes=async g=>Promise.all(['position','normal','aUv','aCol','aSem','index'].map(async a=>{
            const data=a==='index'?g.index.array:g.attributes[a].array;
            return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data)),x=>x.toString(16).padStart(2,'0')).join('');
          }));
          window.blurCount=0;
          window.addEventListener('blur',()=>blurCount++);
          window.state=async()=>{
            const details=m.board.list().map(r=>({id:r.id,part:r.part}));
            const {camera,renderer,baked,board}=m,g=baked.geometry,gl=renderer.getContext();
            const sha=async a=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',a)),x=>x.toString(16).padStart(2,'0')).join('');
            const ghost=m.placementGhost;
            const visible=ghost.visible && ghost.geometry.index;
            return {details,view:m.getFirstPersonState?.(),blurCount,buttonEvent:rawInput.findLast(e=>['pointermove','pointerup','mousedown','mouseup'].includes(e[0])),
              ghost:visible?{triangles:ghost.geometry.index.count/3,six:await sixHashes(ghost.geometry),position:await sha(ghost.geometry.attributes.position.array),index:await sha(ghost.geometry.index.array)}:null,camera:camera.position.toArray(),facing:camera.getWorldDirection(new THREE.Vector3()).toArray(),target:m.getCameraTarget(),
              revision:board.revision,history:board.historyDepth,count:board.list().length,sel:m.selected,board:actual.board===board&&actual.scene===m.manual.parent&&actual.city===m.city,
              records:await sha(new TextEncoder().encode(JSON.stringify(board.list().map(x=>x.part)))),
              six:await Promise.all(['position','normal','aUv','aCol','aSem','index'].map(a=>sha(a==='index'?g.index.array:g.attributes[a].array))),
              status:document.querySelector('footer').textContent,gesture:m.getGesturePreview(),gl:gl.getError(),links:renderer.info.programs.map(x=>gl.getProgramParameter(x.program,gl.LINK_STATUS)),
              gpu:gl.getParameter(gl.getExtension('WEBGL_debug_renderer_info').UNMASKED_RENDERER_WEBGL)};
          };
          window.pt=([x,z,y=.18])=>{
            const v=new THREE.Vector3(x,y,z).project(m.camera), xy=[(1+v.x)*innerWidth/2,(1-v.y)*innerHeight/2],r=new THREE.Raycaster();
            r.setFromCamera({x:v.x,y:v.y},m.camera);
            const h=r.intersectObjects([m.manual,m.platform,...m.city.blockBatches.map(b=>b.mesh)],false)[0];
            return {xy,valid:document.elementFromPoint(...xy)===m.renderer.domElement&&h?.object===m.platform&&v.z<1&&v.z>-1};
          };
          window.frame=()=>{
            m.renderer.render(m.manual.parent,m.camera);
            return m.renderer.domElement.toDataURL().split(',')[1];
          };
        }""")
        return p
    p=setup('Orbit-A.html' if case=='direct-compare' else 'Corner.html')
    def snap(k):
        s=p.evaluate('state()')
        result['states'][k]=s;persist()
        return s
    def image(k):
        raw=base64.b64decode(p.evaluate('frame()'))
        (out/f'{case}-{k}.png').write_bytes(raw)
        return hashlib.sha256(raw).hexdigest()
    def wait(frames=2):
        p.evaluate("""n=>new Promise(resolve=>{function tick(){if(--n<=0)resolve();else requestAnimationFrame(tick)}requestAnimationFrame(tick)})""",frames)
    def click(sel):
        (p.locator(sel).tap if mobile else p.locator(sel).click)()
    def unchanged(a,b):
        return all(a[k]==b[k] for k in ['revision','history','count','records','six','sel'])
    def perform_undo():
        click('#undo')
    def points():
        return p.evaluate("""()=>{
          for(const z of [2.3,1.9,1.55,2.65,3.1,1.25,3.4,.8,3.75,4.1,4.4,4.65,4.85,.3,-.3,-1,-1.7,-2.5]){
            for(const x of [-1,-.5,0,.5,1,1.5,2,-2,-2.5,2.5,2.8,3.1,3.4,3.75,3.95,-3,-3.5,-4]){
              const a=pt([x,z]), b=pt([x+.45,z]), c=pt([x+.9,z]);
              if(a.valid&&b.valid&&c.valid)return [a.xy,b.xy,c.xy];
            }
          }
          return null;
        }""")
    def event(k,xy=None,button='left'):
        if mobile:
            cdp.send('Input.dispatchTouchEvent',dict(type='touch'+k,touchPoints=[dict(x=xy[0],y=xy[1],id=1)] if xy else []))
        else:
            if xy:p.mouse.move(*xy)
            if k=='Start':p.mouse.down(button=button)
            if k=='End':p.mouse.up(button=button)
    cdp=p.context.new_cdp_session(p)
    def put(q):
        p.evaluate("()=>document.activeElement?.blur()")
        xy=[p.evaluate('q=>pt(q).xy',w) for w in q]
        event('Start',xy[0])
        for pos in xy[1:]:event('Move',pos)
        wait()
        return xy
    def path(shape):
        world=p.evaluate("""shape=>{
          const centers=[];
          for(const z of [2.3,2.65,3.1,1.9,1.55,3.45,3.7,4.05,4.4,1.1,.6,-.1])
            for(const x of [-.5,0,.5,1,-1,1.5,-1.5,2,2.5,3,-2,-2.5])centers.push([x,z]);
          for(const [x,z] of centers){
            let q=shape==='short'?[[x,z],[x+.42,z]]:
              shape==='floor'?[[x,z],[x+.8,z+.65]]:
              shape==='long'?[[x,z],[x+1.65,z]]:
              shape==='line'?[[x,z],[x+.9,z]]:
              shape==='L'?[[x,z],[x+.68,z],[x+.68,z+.6]]:
              shape==='close'?[[x,z],[x+.6,z],[x+.6,z+.6],[x,z+.6],[x,z]]:
              shape==='cross'?[[x,z],[x+.75,z],[x+.75,z+.035],[x+.25,z+.035],[x+.25,z-.035]]:
              shape==='tiny'?[[x,z],[x+.035,z]]:shape==='minimum'?[[x,z],[x+.051,z]]:null;
            if(shape==='circle')q=Array.from({length:51},(_,i)=>[x+.28*Math.cos(i/50*361*Math.PI/180),z+.28*Math.sin(i/50*361*Math.PI/180)]);
            if(q&&q.every(v=>pt(v).valid))return q;
          }
          return null;
        }""",shape)
        assert world,shape
        return world
    def densify(q,n):
        return [[x+(a-x)*i/n,z+(b-z)*i/n] for ((x,z),(a,b)) in zip(q,q[1:]) for i in range(n)]+[q[-1]]
    def enter_b(adjust=False):
        click('#draw-path');click('#cp-toggle')
        if adjust:click('#cp-adjust')
    def use_wood():
        click('#finish button[data-role=wood]')
    def use_brick():
        click('#finish button[data-role=tile]')
        p.locator('#construction-select').select_option('runningBond')
    def choose(tool,role):
        click('#add' if tool=='wall' else '#add-slab')
        click('#finish button[data-role='+role+']')
    def wheel(delta):
        p.mouse.wheel(0,delta)
        wait(3)
    def new_details(a,b):
        ids={i['id'] for i in a['details']}
        return [x for x in b['details'] if x['id'] not in ids]
    def matches_visible(previous,draft,committed):
        added=new_details(previous,committed)
        return committed['history']==previous['history']+1 and committed['revision']==previous['revision']+1 and bool(added) and draft['ghost']['six']==p.evaluate('ids=>newGeo(ids)',[x['id'] for x in added])
    def press_undo(original,key):
        perform_undo();u=snap(key)
        return u['six']==original['six'] and u['records']==original['records'] and u['history']==original['history']
    def optional_shot(name):
        if os.environ.get('DIRECT_LIGHT'):return
        try:p.screenshot(path=out/(case+'-'+name+'.png'),timeout=18000)
        except BrowserTimeout:result['captureTimeout']=True
    try:
        a=snap('initial')
        if case=='direct-wall':
            choose('wall','wood')
            check('P wall and material directly arm draw; no path or A/B interaction',p.locator('#add').get_attribute('aria-pressed')=='true' and not p.locator('#draw-path').is_visible() and p.locator('#direct-build').is_visible())
            q=path('short');put(q);b=snap('short-held')
            check('P short wall grows real geometry while held',b['gesture']['direct']=='wall' and b['ghost'] and unchanged(a,b) and b['gesture']['segmentCount']==1)
            wheel(240);thin=snap('thin-held')
            check('P scroll thins mesh; camera and ledger stay still',thin['ghost']['six']!=b['ghost']['six'] and thin['status'] and thin['camera']==b['camera'] and unchanged(a,thin))
            if not os.environ.get('DIRECT_LIGHT'):image('thin')
            optional_shot('thin-controls')
            event('End');wait();short=snap('short-placed')
            check('JP thin wall matches the preview byte-for-byte and commits once',matches_visible(a,thin,short))
            q=path('long');put(densify(q,7));wide=snap('long-held');event('End');wait()
            long=snap('long-placed')
            check('JP second and longer wall succeeds with the same selected tool',matches_visible(short,wide,long) and new_details(short,long)[0]['part']['meta']['widthM']>new_details(a,short)[0]['part']['meta']['widthM'])
            check('P repeated wall inherits successful thickness',new_details(short,long)[0]['part']['meta']['depthM']==new_details(a,short)[0]['part']['meta']['depthM'])
            check('JN undo second restores first exactly',press_undo(short,'one-undo'))
            check('JN undo first restores original exactly',press_undo(a,'two-undo'))
            q0=snap('restored')
            choose('wall','concrete')
            q=path('L');put(densify(q,5));b=snap('bend-held')
            wheel(-240);thick=snap('thick-held')
            check('P solid concrete bend shows two real parts; wheel thickens them',thick['gesture']['segmentCount']==2 and thick['ghost']['six']!=b['ghost']['six'] and unchanged(q0,thick))
            event('End');wait();c=snap('concrete-placed')
            check('JP bend one write and both concrete parents use thicker physical geometry',matches_visible(q0,thick,c) and len(new_details(q0,c))==2 and all(r['part']['role']=='concrete' and r['part']['meta']['depthM']>.18 for r in new_details(q0,c)))
            check('JN undo concrete exact',press_undo(a,'concrete-undo'))
        elif case=='direct-floor':
            choose('floor','concrete')
            q=path('floor');put(q)
            b=snap('floor-held')
            check('P floor tool draws true rectangle immediately',b['gesture']['direct']=='floor' and b['ghost'] and unchanged(a,b))
            wheel(160);c=snap('floor-thinner')
            check('P floor wheel changes actual mesh with fixed camera',c['ghost']['six']!=b['ghost']['six'] and c['camera']==b['camera'] and unchanged(a,c))
            if not os.environ.get('DIRECT_LIGHT'):image('footprint')
            event('End');wait()
            f=snap('floor-placed')
            added=new_details(a,f)
            meta=added[0]['part']['meta']
            check('JP floor width, depth and thickness derived from world drag and wheel',len(added)==1 and abs(meta['widthM']-.8)<.005 and abs(meta['depthM']-.65)<.005 and meta['height']<.18 and matches_visible(a,c,f))
            check('JN floor undo restores exact world',press_undo(a,'floor-undo'))
        elif case=='direct-fps':
            click('#view-mode')
            event('Start',(640,330));event('Move',(675,380));event('End')
            p.keyboard.press('Tab')
            choose('wall','wood')
            q=path('line');coords=put(densify(q,3)[:2]);prior=snap('first-held')
            event('Start',coords[-1],button='right');event('Move',(coords[-1][0]+2,coords[-1][1]))
            hold=snap('right-held')
            check('JN FPS right look freezes actual visible wall and samples',hold['view']['observing'] and hold['ghost']==prior['ghost'] and unchanged(a,hold))
            event('End',button='right');wait()
            old=snap('right-resumed')
            check('P FPS right release restores real projected shape',old['gesture']['active'] and old['buttonEvent'][3]==1)
            p.keyboard.down('d');wait(2);p.keyboard.up('d');wait()
            pan=snap('walk-held')
            check('P FPS WASD moves camera while wall stays a zero-write draft',pan['gesture']['active'] and math.dist(old['camera'],pan['camera'])>.005 and unchanged(a,pan))
            q1,q2=pan['gesture']['points'][-2:]
            length=math.dist(q1,q2)
            along=[b+(b-a)*.34/length for a,b in zip(q1,q2)]
            p2=p.evaluate('w=>pt(w)',along)
            if p2['valid']:
                event('Move',p2['xy']);wait()
            d=snap('fps-final-ghost');event('End');wait();committed=snap('fps-wall')
            check('JP FPS matches actual last ghost in a single write',matches_visible(a,d,committed))
            click('#view-mode');check('JN bird undo restores FPS wall exactly',press_undo(a,'bird-undo'))
            choose('wall','wood')
            click('#direct-adjust')
            q=path('L');put(q);event('End');wait()
            draft=snap('adjustable')
            check('P optional handles appear on actual floor points and height',draft['gesture']['phase']=='draft' and p.locator('#direct-height').is_visible() and p.locator('#cp-handles button:visible').count()==3)
            box=p.locator('#direct-height').bounding_box()
            x,y=box['x']+box['width']/2,box['y']+box['height']/2
            event('Start',(x,y));event('Move',(x,y-35));event('End');wait()
            h=snap('height-adjusted')
            check('P world height handle changes actual draft mesh without changing endpoints',h['ghost']['six']!=draft['ghost']['six'] and h['gesture']['controlPoints']==draft['gesture']['controlPoints'] and unchanged(draft,h))
            box=p.locator('#cp-handles button').nth(2).bounding_box()
            x,y=box['x']+box['width']/2,box['y']+box['height']/2
            event('Start',(x,y));event('Move',(x+18,y+10));event('End');wait()
            k=snap('length-adjusted')
            check('P world endpoint handle changes actual length before commit',k['ghost']['six']!=h['ghost']['six'] and k['gesture']['controlPoints']!=h['gesture']['controlPoints'] and unchanged(h,k))
            if not os.environ.get('DIRECT_LIGHT'):image('handles')
            optional_shot('handle-controls')
            click('#cp-commit');wait();final=snap('adjusted-placement')
            actual=new_details(k,final)
            check('JP adjusted geometry one write with actual height',matches_visible(k,k,final) and all(r['part']['meta']['height']>1.8 for r in actual))
            check('JN adjusted wall undo exact',press_undo(a,'adjusted-undo'))
        elif case=='direct-compare':
            choose('wall','wood');q=path('line');put(q);event('End');wait()
            old=snap('A-drag')
            check('P exact A wall tool cannot place the same drag',unchanged(a,old))
            p.close();p=setup();cdp=p.context.new_cdp_session(p)
            choose('wall','wood');put(q);b=snap('B-held');event('End');wait();n=snap('B-placement')
            check('P exact same tool through B creates one wall with one drag',matches_visible(a,b,n))
            p.close();p=setup('Orbit-A2.html');cdp=p.context.new_cdp_session(p)
            choose('wall','wood');put(q);event('End');wait()
            check('JN independent source reversal restores old input behavior',unchanged(a,snap('A2-drag')))
        else:
            choose('wall','wood')
            event('Start',(640,83));event('Move',(700,110));event('End');wait()
            check('JN no horizontal host cannot start real geometry',unchanged(a,snap('no-host')) and not p.evaluate('m.getGesturePreview().active'))
            for shape in ['tiny','cross','close','circle']:
                q=path(shape);put(q);b=snap(shape+'-held');event('End');wait()
                c=snap(shape+'-release')
                check('JN direct '+shape+' does not write',unchanged(a,c) and not c['gesture']['active'])
            q=path('line');put(q);p.keyboard.press('Escape');event('End');wait()
            check('JN Escape cancels held draw',unchanged(a,snap('escape')))
            choose('wall','wood');q=path('line');coords=put(q)
            button=p.locator('#add-slab').bounding_box()
            event('Move',(button['x']+button['width']/2,button['y']+button['height']/2));event('End');wait()
            check('JN release over tool cannot place',unchanged(a,snap('toolbar-release')))
            q=path('line');put(q)
            p.locator('#add-slab').focus();p.keyboard.press('Enter')
            event('End');wait()
            check('JN changing tool while left is held cancels stale wall',unchanged(a,snap('tool-changed')))
            choose('wall','wood')
            q=path('line');put(q);p.evaluate("window.dispatchEvent(new Event('blur'))");event('End');wait()
            check('JN blur handler cancels and preserves authoritative geometry',unchanged(a,snap('blur')))
            choose('wall','wood')
            q=path('line');xy=p.evaluate('w=>pt(w).xy',q[0]);event('Move',xy)
            v=snap('before-wheel');wheel(-240);w=snap('after-wheel')
            check('JN outside direct gesture wheel still zooms and never writes',math.dist(v['camera'],w['camera'])>.002 and unchanged(v,w))
        check('JN real software WebGL2 linked',all(v['gl']==0 and v['links'] and all(v['links']) for v in result['states'].values()))
        check('JN zero external requests and no page errors',not result['errors'] and not result['external'])
        result['complete']=True
    except Exception:
        result['exception']=traceback.format_exc();print(result['exception'],flush=True);raise
    finally:
        result['rawInput']=p.evaluate('window.rawInput')
        persist()
        browser.close()
