from pathlib import Path
from playwright.sync_api import sync_playwright, TimeoutError as BrowserTimeout
import os, sys, math, json, hashlib, base64, traceback, time

out=Path(__file__).resolve().parent
workspace=Path(os.environ.get('VW_WORKSPACE',out.parent.parent))
chromium=workspace/'ascii-desktop-threejs-evidence/shell/chromium'
case=sys.argv[1]
mobile=case.startswith('touch')
width,height={'desk':(1280,800),'touch360':(360,740),'touch430':(430,900),'ab':(1280,800),'cp-ab':(1280,800),'cp-fps':(1280,800),'cp-negative':(1280,800),'cp-chord':(1280,800),'lock':(1280,800),'safety':(1280,800)}[case]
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
          window.blurCount=0;
          window.addEventListener('blur',()=>blurCount++);
          window.state=async()=>{
            const details=m.board.list().map(r=>({id:r.id,part:r.part}));
            const {camera,renderer,baked,board}=m,g=baked.geometry,gl=renderer.getContext();
            const sha=async a=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',a)),x=>x.toString(16).padStart(2,'0')).join('');
            const ghost=m.placementGhost;
            const visible=ghost.visible && ghost.geometry.index;
            return {details,view:m.getFirstPersonState?.(),blurCount,buttonEvent:rawInput.findLast(e=>['pointermove','pointerup','mousedown','mouseup'].includes(e[0])),
              ghost:visible?{triangles:ghost.geometry.index.count/3,position:await sha(ghost.geometry.attributes.position.array),index:await sha(ghost.geometry.index.array)}:null,camera:camera.position.toArray(),facing:camera.getWorldDirection(new THREE.Vector3()).toArray(),target:m.getCameraTarget(),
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
    p=setup('Orbit-A.html' if case=='ab' else 'Corner.html')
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
            let q=shape==='line'?[[x,z],[x+.9,z]]:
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
    try:
        a=snap('initial')
        if case=='cp-ab':
            click('#draw-path');use_wood()
            q=path('line');put(q);draftA=snap('A-draft');event('End');wait()
            committedA=snap('A-committed')
            check('JP A straight visible before a single write',draftA['gesture']['visible'] and unchanged(a,draftA) and committedA['history']==a['history']+1)
            p.close();p=setup();cdp=p.context.new_cdp_session(p)
            enter_b();use_wood()
            put(q);b_d=snap('B-sparse-draft');event('End');wait();b=snap('B-sparse')
            check('JP B sparse wooden straight commits real geometry and same source IDs as A',b_d['gesture']['visible'] and b_d['gesture']['segmentCount']==1 and unchanged(a,b_d) and b['details']==committedA['details'] and b['six']==committedA['six'])
            p.close();p=setup();cdp=p.context.new_cdp_session(p)
            enter_b();use_wood()
            put(densify(q,18));dense=snap('B-dense-draft');event('End');wait();b2=snap('B-dense')
            check('JP same exact mouse line with 18 intervals matches sparse B six hashes',dense['gesture']['samples']>b_d['gesture']['samples'] and b2['details']==b['details'] and b2['six']==b['six'])
            perform_undo();u=snap('B-undo')
            check('JP one ordinary undo restores wooden A/B source and six buffers',u['six']==a['six'] and u['records']==a['records'] and u['history']==a['history'])
            click('#draw-path');use_brick()
            q=path('L');put(densify(q,6));tile=snap('brick-L-draft')
            check('JP real brick L displays two segments and individual runningBond pieces',tile['gesture']['segmentCount']==2 and tile['ghost'] and tile['ghost']['triangles']>24 and unchanged(u,tile))
            event('End');wait();tile_commit=snap('brick-L')
            new=[v for v in tile_commit['details'] if v['id'] not in {r['id'] for r in u['details']}]
            check('JP runningBond only one real transaction despite two parents',len(new)==2 and all(v['part']['role']=='tile' and v['part']['meta']['construction']=='runningBond' for v in new) and tile_commit['history']==u['history']+1)
            image('brick-L')
            perform_undo();end=snap('brick-L-undo')
            check('JN brick undo restores A state',end['six']==a['six'] and end['records']==a['records'])
        elif case=='cp-chord':
            click('#view-mode')
            event('Start',(640,330));event('Move',(675,385));event('End');p.keyboard.press('Tab')
            enter_b();use_wood()
            q=path('line')
            extended=densify(q,3)
            coords=put(extended[:2])
            first=snap('held'); event('Start',coords[-1],button='right');event('Move',(coords[-1][0]+2,coords[-1][1]))
            paused=snap('observing')
            check('JN B right observation freezes actual shape and source',paused['view']['observing'] and paused['ghost']==first['ghost'] and paused['ghost'] and unchanged(first,paused))
            event('End',button='right');wait();resumed=snap('resumed')
            check('JP B reproduces current projected stroke after releasing right',resumed['gesture']['active'] and resumed['buttonEvent'][3]==1 and not resumed['view']['observing'])
            xy=p.evaluate('w=>pt(w).xy',q[-1])
            event('Move',xy);wait();event('End');wait();wall=snap('wall')
            check('JP B right-left chord ends with one durable edit',wall['revision']==a['revision']+1 and wall['history']==a['history']+1)
            perform_undo();end=snap('undo')
            check('JN B chord undo restores world',end['records']==a['records'] and end['six']==a['six'])
        elif case=='cp-fps':
            click('#view-mode')
            event('Start',(640,330));event('Move',(675,387));event('End')
            p.keyboard.press('Tab')
            enter_b(True);use_wood()
            q=path('L');put(densify(q,4));before=snap('control-live');event('End');wait()
            d=snap('editable')
            check('JP first person draws a real L candidate then releases into editable draft',before['ghost'] and d['view']['edit'] and d['gesture']['phase']=='draft' and len(d['gesture']['controlPoints'])==3 and unchanged(a,d))
            handle=p.locator('#cp-handles button').nth(1)
            box=handle.bounding_box()
            x,y=box['x']+box['width']/2,box['y']+box['height']/2
            event('Start',(x,y));event('Move',(x+18,y-13));event('End');wait()
            adjusted=snap('adjusted')
            check('JP dragging real control point changes visible baked preview with zero source writes',adjusted['ghost']!=d['ghost'] and adjusted['gesture']['controlPoints'][1]!=d['gesture']['controlPoints'][1] and adjusted['gesture']['controlPoints'][0]==d['gesture']['controlPoints'][0] and unchanged(d,adjusted))
            image('adjusted')
            try:p.screenshot(path=out/'cp-fps-controls.png',timeout=15000)
            except BrowserTimeout:result['screenshotTimeout']=True
            click('#cp-commit');wait();committed=snap('commit')
            check('JP adjusted wall publishes exactly two parents and one revision',committed['count']==a['count']+2 and committed['revision']==a['revision']+1 and committed['history']==a['history']+1)
            click('#view-mode');perform_undo();end=snap('undo-from-orbit')
            check('JP undo from bird view restores FPS wall edit',end['six']==a['six'] and end['records']==a['records'])
        else:
            enter_b();use_wood()
            for shape in ['tiny','cross','close','circle']:
                q=path(shape);put(q);b=snap(shape+'-draft');event('End');wait();c=snap(shape+'-release')
                check('JN '+shape+' cannot silently write',unchanged(a,c) and not c['gesture']['active'])
            q=path('minimum');put(q);event('End');wait();minimum=snap('near-5cm-accepted')
            check('JP browser stroke just above 5cm commits a real segment',minimum['history']==a['history']+1 and minimum['count']==a['count']+1)
            perform_undo();a=snap('minimum-undone');click('#draw-path')
            click('#cp-adjust')
            q=path('L');put(q);event('End');wait();d=snap('straighten-before')
            check('JP explicit alternative available after L',d['gesture']['phase']=='draft' and d['gesture']['segmentCount']==2 and p.locator('#cp-straighten').is_visible())
            click('#cp-straighten');s=snap('straighten-after')
            check('JP explicit straighten updates actual ghost without source edits',s['ghost']!=d['ghost'] and s['gesture']['segmentCount']==1 and unchanged(a,s))
            click('#cp-cancel');end=snap('dismissed')
            check('JN cancelling a draft is a zero-write action',unchanged(a,end) and end['ghost'] is None)
            q=path('line');put(q);event('End');wait()
            p.keyboard.press('Escape');end=snap('escape')
            check('JN Escape dismisses editable draft',unchanged(a,end) and end['ghost'] is None and not end['gesture']['active'])
            click('#draw-path')
            q=path('line');put(q);event('End');wait()
            p.locator('#path-height').fill('3')
            stopped=snap('settings-changed')
            check('JN changing height invalidates stale draft without a write',unchanged(a,stopped) and stopped['ghost'] is None and not stopped['gesture']['active'])
        check('JN software WebGL2 programs link and GL stays clean',all(q['gl']==0 and q['links'] and all(q['links']) for q in result['states'].values()))
        check('JN zero page errors and external requests',not result['errors'] and not result['external'])
        result['complete']=True
    except Exception:
        result['exception']=traceback.format_exc()
        print(result['exception'],flush=True)
        raise
    finally:
        result['rawInput']=p.evaluate('window.rawInput')
        persist()
        browser.close()
