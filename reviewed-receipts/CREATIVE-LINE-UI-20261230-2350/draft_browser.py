from pathlib import Path
from playwright.sync_api import sync_playwright, TimeoutError as BrowserTimeout
import os, sys, math, json, hashlib, base64, traceback, time

out=Path(__file__).resolve().parent
workspace=Path(os.environ.get('VW_WORKSPACE',out.parent.parent))
chromium=workspace/'ascii-desktop-threejs-evidence/shell/chromium'
case='direct-compare'
mobile=case.startswith('touch')
width,height={'desk':(1280,800),'touch360':(360,740),'touch430':(430,900),'ab':(1280,800),'cp-ab':(1280,800),'cp-fps':(1280,800),'cp-negative':(1280,800),'direct-wall':(1280,800),'direct-floor':(1280,800),'direct-fps':(1280,800),'direct-no':(1280,800),'direct-compare':(1280,800),'cp-chord':(1280,800),'lock':(1280,800),'safety':(1280,800)}[case]
result=dict(case=case,tree=(out/'TREE').read_text().strip(),htmlSha=hashlib.sha256((out/'Corner.html').read_bytes()).hexdigest(),checks=[],errors=[],external=[],states={})
def persist(): (out/'line-draft.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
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
    def draft_capture(tag):
        click('#add')
        click('#finish button[data-role=wood]')
        click('#direct-adjust')
        xy=[p.evaluate('q=>pt(q).xy',w) for w in q]
        event('Start',xy[0])
        for o in xy[1:]:event('Move',o)
        wait()
        event('End');wait()
        state=snap(tag)
        check('P '+tag+' is same real editable draft',state['gesture']['phase']=='draft' and state['ghost'] and state['revision']==7)
        p.screenshot(path=out/('line-draft-'+tag+'.png'),scale='css',timeout=45000)
        return state
    try:
        a=snap('base')
        # Pick on the original viewport. Both builds receive the same world path.
        click('#add')
        q=path('L')
        click('#select-mode')
        old=draft_capture('old')
        p.close();p=setup('Corner.html');cdp=p.context.new_cdp_session(p)
        new=draft_capture('new')
        check('JN same camera and true preview six hashes',old['camera']==new['camera'] and old['target']==new['target'] and old['ghost']['six']==new['ghost']['six'] and old['records']==new['records'])
        metrics=p.evaluate("""()=>{
          const visible=e=>e.checkVisibility({checkVisibilityCSS:true})&&e.offsetWidth&&e.offsetHeight;
          const rect=e=>{const r=e.getBoundingClientRect();return [r.x,r.y,r.right,r.bottom];};
          const items=[...document.querySelectorAll('#cp-handles button,#direct-height')].filter(visible);
          const obs=[...items,...document.querySelectorAll('#tools,#cp-draft,#menu,#advanced,#direct-build,#direct-measure')].filter(visible);
          const overlaps=(a,b)=>a[0]<b[2]&&a[2]>b[0]&&a[1]<b[3]&&a[3]>b[1];
          return {sizes:items.map(e=>[e.offsetWidth,e.offsetHeight]),
            hit:items.every(e=>{const r=e.getBoundingClientRect();return e.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));}),
            clear:items.every(e=>obs.every(o=>o===e||!overlaps(rect(e),rect(o))))};
        }""")
        result['draftLayout']=metrics
        check('P draft handle hit zones stay clear of readout and dock',len(metrics['sizes'])==4 and metrics['hit'] and metrics['clear'] and all(min(x)>=44 for x in metrics['sizes']))
        click('#cp-cancel');wait()
        check('JN cancelling direct draft leaves board unchanged',unchanged(a,snap('cancelled')))
        check('JN no page errors or requests',not result['errors'] and not result['external'])
        result['complete']=True
    except Exception:
        result['exception']=traceback.format_exc();print(result['exception'],flush=True);raise
    finally:
        result['events']=p.evaluate('window.rawInput')
        persist()
        browser.close()
