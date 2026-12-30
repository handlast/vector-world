from pathlib import Path
from playwright.sync_api import sync_playwright, TimeoutError as BrowserTimeout
import os, sys, math, json, hashlib, base64, traceback, time

out=Path(__file__).resolve().parent
workspace=Path(os.environ.get('VW_WORKSPACE',out.parent.parent))
chromium=workspace/'ascii-desktop-threejs-evidence/shell/chromium'
case=sys.argv[1]
mobile=case.startswith('touch')
width,height={'desk':(1280,800),'touch360':(360,740),'touch430':(430,900),'ab':(1280,800),'lock':(1280,800),'safety':(1280,800)}[case]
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
            const {camera,renderer,baked,board}=m,g=baked.geometry,gl=renderer.getContext();
            const sha=async a=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',a)),x=>x.toString(16).padStart(2,'0')).join('');
            const ghost=m.placementGhost;
            const visible=ghost.visible && ghost.geometry.index;
            return {view:m.getFirstPersonState?.(),blurCount,buttonEvent:rawInput.findLast(e=>['pointermove','pointerup','mousedown','mouseup'].includes(e[0])),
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
    try:
        a=snap('orbit')
        if case=='ab':
            result['A1']=image('A1');p.close();p=setup('Corner.html')
            b=snap('B-orbit');result['B-orbit']=image('B-orbit')
            check('P original orbit PNG matches candidate orbit',result['A1']==result['B-orbit'])
            click('#view-mode');result['B-first']=image('B-first')
            check('P first-person changes the real rendering',result['A1']!=result['B-first'])
            click('#view-mode');result['B-return']=image('B-return')
            check('P restoring bird view equals A1',result['A1']==result['B-return'])
            p.close();p=setup('Orbit-A2.html');result['A2']=image('A2')
            check('P independent reversed A2 exact',result['A1']==result['A2'])
        else:
            click('#view-mode');b=snap('first')
            check('P first-person on same scene and selected ID at 1.8m',b['view']['active'] and b['board'] and b['camera'][1]==1.8 and unchanged(a,b))
            if case=='safety':
                event('Start',(width*.52,height*.41));event('Move',(width*.52+25,height*.41+35));event('End')
                p.keyboard.down('w');wait(3);c=snap('held')
                p.keyboard.press('Tab');d=snap('whileHeld')
                wait(4);held=snap('heldAfterTab');p.keyboard.up('w')
                check('JN Tab releases held velocity without changing view again',d['view']['edit'] and held['camera']==d['camera'] and unchanged(c,held))
                click('#draw-path');line=points();assert line
                a=snap('armed')
                event('Start',line[0]);event('Move',line[1]);wait()
                check('JP actual captured draft before interrupted release',snap('safetyDraft')['gesture']['visible'])
                event('Start',line[1],button='right');event('Move',(line[1][0]+8,line[1][1]))
                paused=snap('safetyPaused')
                check('JN pause leaves board and geometry intact',paused['view']['observing'] and unchanged(a,paused) and paused['ghost'])
                check('P left and right are both still down',paused['buttonEvent'][3]==3)
                event('End');wait();left=snap('leftReleasedRightHeld')
                check('JN left released first cancels immediately with right held',left['buttonEvent'][3]==2 and left['view']['observing'] and not left['gesture']['active'] and left['ghost'] is None and unchanged(a,left))
                event('End',button='right');wait()
                r=snap('bothReleased')
                check('JN right release never writes the discarded draft',r['buttonEvent'][3]==0 and not r['view']['observing'] and unchanged(left,r))
                line=points();assert line
                event('Start',line[0]);event('Move',line[2]);wait();event('End');wait()
                fresh=snap('secondStroke')
                check('JP valid stroke succeeds after the interrupted chord',fresh['revision']==r['revision']+1 and fresh['history']==r['history']+1)
                perform_undo();undo=snap('safetyUndo')
                check('JN one undo restores source and all six buffers',undo['records']==a['records'] and undo['six']==a['six'] and undo['history']==a['history'])
                click('#advanced summary')
                inspector=snap('inspector');p.locator('#widthM').focus();p.keyboard.press('w');wait()
                no_move=snap('inspectorInput')
                check('JN inspected input owns W, with no camera or geometry change',inspector['camera']==no_move['camera'] and unchanged(inspector,no_move))
                click('#advanced summary')
                # Right-only observation must not activate the armed construction tool.
                click('#draw-path')
                line=points();assert line
                only=snap('rightOnlyBefore')
                event('Start',line[0],button='right')
                event('Move',(line[0][0]+10,line[0][1]+2))
                only_move=snap('rightOnlyHeld');event('End',button='right')
                check('JN right alone looks with button 2 and never draws',only_move['buttonEvent'][3]==2 and only_move['view']['observing'] and not close_enough(only['facing'],only_move['facing']) and not only_move['gesture']['active'] and unchanged(only,only_move))
                line=points();assert line
                event('Start',line[0]);event('Move',line[1]);p.keyboard.down('w');wait()
                focused=snap('beforeBlur')
                extra=p.context.new_page()
                extra.bring_to_front()
                try:
                    p.wait_for_function('n=>blurCount>n',arg=focused["blurCount"],polling=100,timeout=5000)
                    result['nativeBlur']=True
                except BrowserTimeout:
                    result['nativeBlur']=False
                p.bring_to_front();extra.close()
                result["nativeBlur"]=result["nativeBlur"] or p.evaluate("n=>blurCount>n",focused["blurCount"])
                if not result["nativeBlur"]:
                    p.evaluate("window.dispatchEvent(new Event('blur'))")

                after=snap('refocused');wait(3);stopped=snap('afterBlur')
                p.keyboard.up('w');event('End')
                check('JN blur aborts stroke and clears held movement',after['blurCount']>focused['blurCount'] and not stopped['gesture']['active'] and stopped['camera']==after['camera'] and unchanged(focused,stopped))
            elif case=='lock':
                click('#fps-lock')
                p.wait_for_function('m.getFirstPersonState().locked',timeout=10000)
                b=snap('locked')
                p.mouse.move(width/2+80,height/2+35);p.mouse.move(width/2+125,height/2+55,steps=3);wait()
                c=snap('turned')
                result['lockedMotionObserved']=not close_enough(b['facing'],c['facing'])
                check('P file HTML accepts pointer lock after user click',b['view']['locked'] and unchanged(b,c))
                p.keyboard.press('Tab');d=snap('tabUnlocked')
                check('P Tab builds with unlocked unchanged view',d['view']['edit'] and not d['view']['locked'] and d['view']['canEdit'] and close_enough(c['facing'],d['facing']) and unchanged(c,d))
            else:
                start=(width*.52,height*.42)
                stop=(start[0]+26,start[1]+32)
                event('Start',start);event('Move',stop);event('End')
                c=snap('turned')
                check('P free drag turns yaw and pitch at fixed position',abs(c['facing'][1]-b['facing'][1])>.02 and abs(c['facing'][0]-b['facing'][0])>.02 and c['camera']==b['camera'])
                check('N observation does not select or edit',unchanged(b,c))
                if mobile:
                    box=p.locator('#fps-walk [data-key=KeyW]').bounding_box()
                    event('Start',(box['x']+22,box['y']+22));wait(3);event('End')
                else:
                    p.keyboard.down('w');wait(3);p.keyboard.up('w')
                d=snap('walk')
                delta=[d['camera'][i]-c['camera'][i] for i in range(3)]
                check('P walks forward horizontally with view azimuth',abs(delta[1])<1e-10 and sum(delta[i]*c['facing'][i] for i in (0,2))>.005)
                check('N moving viewpoint never writes',unchanged(c,d))
                if mobile:click('#fps-edit')
                else:p.keyboard.press('Tab')
                e=snap('edit')
                check('P build mode keeps view and toggles free cursor',e['view']['edit'] and e['camera']==d['camera'] and e['facing']==d['facing'])
                click('#draw-path')
                line=points()
                check('P real horizontal platform can be targeted',line is not None)
                base=snap('armed')
                event('Start',line[0]);event('Move',line[1]);wait()
                mid=snap('drawing')
                check('P real left drag draws a visible draft only',mid['gesture']['captured'] and mid['gesture']['visible'])
                check('N no append to ledger during draft',unchanged(base,mid))
                if not mobile:
                    event('Start',line[1],button='right')
                    r=snap('rightDown')
                    check('P right observation while left remains captured',r['view']['observing'] and r['gesture']['active'])
                    event('Move',(line[1][0]+8,line[1][1]))
                    wait()
                    s=snap('rightMove')
                    check('N right look freezes visible ghost and samples',s['buttonEvent'][3]==3 and s['ghost']==r['ghost'] and s['ghost'] and s['gesture']['samples']==r['gesture']['samples'] and s['gesture']['points']==r['gesture']['points'] and not close_enough(r['facing'],s['facing']) and unchanged(r,s))
                    event('End',button='right');wait()
                    t=snap('rightUp')
                    check('P right release resumes viable projected draft',t['buttonEvent'][3]==1 and not t['view']['locked'] and t['gesture']['active'] and not t['view']['observing'] and t['gesture']['samples']>=s['gesture']['samples'])
                    p.keyboard.down('d');wait(2);p.keyboard.up('d');wait()
                    u=snap('walkWhileDraw')
                    check('P WASD shares live stroke',u['gesture']['active'] and math.dist(t['camera'],u['camera'])>.005 and unchanged(t,u))
                if not mobile:
                    # Continue the real projected segment in the same world heading
                    # after the deliberate camera displacement.
                    q=u['gesture']['points'][-1]
                    line[2]=p.evaluate('([x,z])=>pt([x+.65,z]).xy',q)
                event('Move',line[2]);wait();snap('beforeRelease')
                event('End')
                wait()
                v=snap('placed')
                check('P actual left release commits once',v['buttonEvent'][3]==0 and v['history']==base['history']+1 and v['revision']==base['revision']+1 and v['count']>base['count'] and not v['gesture']['active'])
                click('#view-mode');o=snap('returned')
                check('P bird view restores camera with FPS-created edits',o['camera']==a['camera'] and close_enough(o['facing'],a['facing']) and unchanged(o,v))
                perform_undo();u=snap('undo')
                check('P one ordinary undo restores six buffers and records',u['six']==a['six'] and u['records']==a['records'] and u['history']==a['history'])
                if not mobile:
                    click('#draw-path');line=points();assert line
                    event('Start',line[0]);event('Move',line[2]);wait();event('End');wait()
                    q=snap('orbitCreated')
                    check('JP orbit still edits normal platform',q['count']>u['count'] and q['history']==u['history']+1)
                    click('#view-mode');q2=snap('sameEditFromFirst')
                    check('JN no cloned district or selection on switching',q2['board'] and unchanged(q,q2))
                    perform_undo();q3=snap('firstUndo')
                    check('JP FPS undo covers birds-eye edit',q3['six']==u['six'] and q3['records']==u['records'])
                    click('#draw-path');line=points();assert line
                    event('Start',line[0]);event('Move',line[1]);p.keyboard.press('Escape');event('End');wait()
                    end=snap('escape')
                    check('JN Escape aborts captured stroke',unchanged(q3,end) and not end['gesture']['active'])
                    check('JN global keyboard suppression limited to movement',not end['view']['locked'])
                if os.environ.get('FPS_EXTRA_FRAME'):image('final')
        check('JN 0 GL errors, programs link',all(x['gl']==0 and x['links'] and all(x['links']) for x in result['states'].values()))
        check('JN no page errors or external requests',not result['errors'] and not result['external'])
        result['complete']=True
    except Exception:
        result['exception']=traceback.format_exc();print(result['exception'],flush=True)
        raise
    finally:
        result['inputs']=p.evaluate('window.inputs');result['rawInput']=p.evaluate('window.rawInput')
        persist()
        browser.close()
