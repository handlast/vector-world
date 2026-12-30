from pathlib import Path
from playwright.sync_api import sync_playwright, TimeoutError as BrowserTimeout
import os, sys, math, json, hashlib, base64, traceback, time

out=Path(__file__).resolve().parent
workspace=Path(os.environ.get('VW_WORKSPACE',out.parent.parent))
chromium=workspace/'ascii-desktop-threejs-evidence/shell/chromium'
case=sys.argv[1]
mobile=case!='1280'
width,height={'360':(360,740),'393':(393,852),'430':(430,900),'1280':(1280,800)}[case]
result=dict(case=case,tree=(out/'TREE').read_text().strip(),htmlSha=hashlib.sha256((out/'Corner.html').read_bytes()).hexdigest(),checks=[],errors=[],external=[],states={})
def persist(): (out/f'line-{case}.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
def check(name,test):
    result['checks'].append([name,bool(test)])
    persist()
    print(name,bool(test),flush=True)
    if not test: raise AssertionError(name)
def close_enough(a,b):return math.dist(a,b)<1e-10

with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=str(chromium),headless=True,env={**os.environ,'LD_LIBRARY_PATH':str(chromium.parent)},args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
    def setup(file='Corner.html'):
        ctx=browser.new_context(viewport=dict(width=width,height=height), device_scale_factor=.5,has_touch=mobile,is_mobile=mobile)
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
          window.frameOf=(await import('corner/tools/creative_corner/manual_tilt.mjs')).manualTiltFrame;
          window.THREE=await import('corner/web/vendor/three/build/three.module.min.js');
          window.actual={board:m.board,scene:m.manual.parent,city:m.city};
          window.inputs=[];
          for(const type of ['pointerdown','pointerup','mousedown','mouseup','keydown','keyup','pointercancel','pointerlockchange','blur'])
            document.addEventListener(type,e=>inputs.push([type,e.target.id||e.target.tagName,e.button,e.buttons,e.code,e.isTrusted]),true);
          window.blurCount=0;
          window.addEventListener('blur',()=>blurCount++);
          window.state=async()=>{
            const {camera,renderer,baked,board}=m,g=baked.geometry,gl=renderer.getContext();
            const sha=async a=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',a)),x=>x.toString(16).padStart(2,'0')).join('');
            const ghost=m.placementGhost;
            const visible=ghost.visible && ghost.geometry.index;
            return {selected:m.board.get(m.selected)?.part??null,view:m.getFirstPersonState?.(),blurCount,buttonEvent:rawInput.findLast(e=>['pointermove','pointerup','mousedown','mouseup'].includes(e[0])),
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
    p=setup('Orbit-A.html')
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
    def pair_test():
        return p.evaluate("""()=>{
        const pick=(e)=>{const r=e.getBoundingClientRect();return {id:e.id,x:r.left,y:r.top,w:r.width,h:r.height,style:getComputedStyle(e).backgroundColor};};
        const group=[...document.querySelectorAll('#selected-rotation-tools button,.handle')]
          .filter(e=>e.checkVisibility({checkVisibilityCSS:true})&&!e.hidden);
        const coords=group.map(e=>{
          const a=pick(e);
          const hit=document.elementFromPoint(a.x+a.w/2,a.y+a.h/2);
          const svg=e.querySelector('svg'),g=svg?.getBoundingClientRect();
          return {...a,hit:hit?.closest('button')?.id,area:g?.width*g?.height||0,
            glyphVisible:!!g?.width&&!!g?.height};
        });
        const box=pick(document.querySelector('#selected-rotation-tools'));
        const dock=pick(document.querySelector('#tools'));
        const top=['menu','advanced','view-mode'].map(id=>pick(document.getElementById(id).querySelector('summary')??document.getElementById(id)));
        const old=getComputedStyle(document.querySelector('#selected-rotation-tools')).position==='absolute'&&
            getComputedStyle(document.querySelector('#selected-rotation-tools')).backgroundColor!=='rgba(0, 0, 0, 0)';
        const ink=old?box.w*box.h+coords.filter(r=>r.id.startsWith('handle')).reduce((a,b)=>a+b.w*b.h,0):coords.reduce((a,b)=>a+b.area,0);
        const overlap=(a,b)=>a.x<b.x+b.w&&a.x+a.w>b.x&&a.y<b.y+b.h&&a.y+a.h>b.y;
        const eligible=[...document.querySelectorAll('#tools button,#tools select')].filter(e=>e.checkVisibility({checkVisibilityCSS:true})&&!e.hidden).map(pick);
        return {coords,ink,box,dock,top,eligible,
          collision:coords.some((a,i)=>overlap(a,dock)||coords.slice(i+1).some(b=>overlap(a,b))),
          topCollision:top.some((a,i)=>top.slice(i+1).some(b=>overlap(a,b))),
          dockCollision:eligible.some((a,i)=>eligible.slice(i+1).some(b=>overlap(a,b))),
          offscreen:coords.some(a=>a.x<0||a.y<0||a.x+a.w>innerWidth||a.y+a.h>innerHeight)};
        }""")
    def capture(label):
        p.screenshot(path=out/f'line-{case}-{label}.png',scale='css',timeout=45000)
    def button(id):
        r=p.locator(id).bounding_box()
        assert r,id
        return (r['x']+r['width']/2,r['y']+r['height']/2)
    def cancel_event():
        if mobile:cdp.send('Input.dispatchTouchEvent',dict(type='touchCancel',touchPoints=[]))
        else:p.keyboard.press('Escape');event('End')
    def drag(id,dx,dy,cancel=False):
        x,y=button(id)
        event('Start',(x,y));event('Move',(x+dx,y+dy));wait()
        held=snap('drag-'+id)
        if cancel:cancel_event()
        else:event('End')
        wait()
        return held,snap('release-'+id)
    def exact_undo(start,label):
        perform_undo();u=snap('undo-'+label)
        check('P undo restores six buffers and source for '+label,u['six']==start['six'] and u['records']==start['records'] and u['history']==start['history'])
        return u
    try:
        old=snap('old');result['oldLayout']=pair_test();persist()
        capture('old')
        p.close();p=setup();cdp=p.context.new_cdp_session(p)
        a=snap('new');metrics=pair_test();result['newLayout']=metrics
        capture('new')
        check('P same exact camera, source and selection',a['camera']==old['camera'] and a['target']==old['target'] and unchanged(old,a))
        check('P no object control overlap with other controls or dock',not metrics['collision'] and not metrics['offscreen'])
        check('P original top and bottom action hit targets do not overlap',not metrics['topCollision'] and not metrics['dockCollision'])
        check('P all six touch targets are >=44 CSS px with <=24px visible glyphs',len(metrics['coords'])==6 and all(x['w']>=44 and x['h']>=44 and x['glyphVisible'] and x['area']<=576 and x['hit']==x['id'] for x in metrics['coords']))
        check('P visible controls reduced to below half original area',metrics['ink']<result['oldLayout']['ink']/2)
        check('P action locations remain fully hit-tested',all(x['w']>=44 and x['h']>=44 for x in metrics['eligible']))
        check('JN deletion is available on dock only',p.locator('#remove-selected').is_visible() and not p.locator('#selected-remove').is_visible())
        check('JN no inline angle labels when idle',not p.locator('#selected-rotate output').is_visible() and not p.locator('#selected-tilt output').is_visible())
        if case=='393':
            for axis,key in [('x','widthM'),('y','height'),('z','depthM')]:
                start=snap('pre-'+key)
                vector=p.evaluate("""axis=>{
                    const f=frameOf(m.board.get(m.selected).part),a=f.handles[axis],v=f.axis[axis];
                    const project=q=>new THREE.Vector3(...q).project(m.camera);
                    const p=project(a),b=project(a.map((w,i)=>w+v[i]));
                    const x=(b.x-p.x)*innerWidth/2,y=(p.y-b.y)*innerHeight/2,d=Math.hypot(x,y);
                    return d<3 ? (axis==='y'?[0,-1]:[1,0]) : [x/d,y/d];
                }""",axis)
                held,end=drag('#handle-'+axis,vector[0]*15,vector[1]*15)
                check('JN resize '+key+' preview does not write',unchanged(start,held))
                check('P touch resize '+key+' commits exactly once',end['revision']==start['revision']+1 and end['selected']['meta'][key]>start['selected']['meta'][key])
                exact_undo(start,key)
            for ident,delta,prop in [('selected-rotate',(22,0),'yaw'),('selected-tilt',(0,-17),'poly')]:
                start=snap('pre-'+ident)
                held,end=drag('#'+ident,*delta)
                check('JN '+ident+' preview does not write',unchanged(start,held))
                check('P touch '+ident+' applies one change',end['revision']==start['revision']+1 and end['selected'][prop]!=start['selected'][prop])
                exact_undo(start,ident)
            start=snap('before-cancel')
            held,end=drag('#selected-rotate',19,0,cancel=True)
            check('JN touch cancel restores orientation without writing',unchanged(start,end))
            click('#selected-tilt')
            check('P tapping arc keeps the precision affordance',p.locator('#rotation-panel').is_visible())
            click('#rotation-cancel')
            check('JN canceling precision is a zero-write action',unchanged(start,snap('precision-cancel')))
            start=snap('before-move')
            click('#selected-move')
            xy=p.evaluate("""()=>{
              const f=frameOf(m.board.get(m.selected).part),v=new THREE.Vector3(...f.center).project(m.camera);
              const x=(1+v.x)*innerWidth/2,y=(1-v.y)*innerHeight/2;
              for(const dx of [0,7,-7,14,-14,21,-21,28,-28]) for(const dy of [0,6,-6,12,-12,18,-18]){
                const a=x+dx,b=y+dy;
                if(document.elementFromPoint(a,b)!==m.renderer.domElement)continue;
                const r=new THREE.Raycaster();
                r.setFromCamera({x:2*a/innerWidth-1,y:1-2*b/innerHeight},m.camera);
                const hit=r.intersectObjects([m.manual,m.platform,...m.city.blockBatches.map(z=>z.mesh)],false)[0];
                if(hit?.object===m.manual&&m.baked.memberAt(hit)===m.selected)return [a,b];
              }
              return null;
            }""")
            assert xy,'selected front face'
            event('Start',xy);event('Move',(xy[0]+20,xy[1]+8));wait();held=snap('move-held')
            check('JN touching and dragging selected face previews without a write',unchanged(start,held))
            event('End');wait();moved=snap('moved')
            check('P touch move one revision and real origin change',moved['revision']==start['revision']+1 and moved['selected']['origin']!=start['selected']['origin'])
            exact_undo(start,'move')
            start=snap('before-delete')
            click('#remove-selected');deleted=snap('deleted')
            check('P dock deletion is one transaction',deleted['count']==start['count']-1 and deleted['revision']==start['revision']+1)
            exact_undo(start,'delete')
            before=snap('before-settings')
            click('#advanced summary')
            check('P precision inspector retains resize and material inputs',p.locator('#widthM').is_visible() and p.locator('#construction-select').is_visible())
            click('#advanced summary')
            check('JN inspector toggle has no write',unchanged(before,snap('closed-inspector')))
        check('JN clean real software WebGL2 and no network',not result['external'] and not result['errors'] and all(v['gl']==0 and v['links'] and all(v['links']) for v in result['states'].values()))
        result['complete']=True
    except Exception:
        result['exception']=traceback.format_exc();print(result['exception'],flush=True);raise
    finally:
        result['events']=p.evaluate('window.rawInput')
        persist()
        browser.close()
