"""Read only text from the actual Chromium playtest; no screenshot as input.
Start the game first. Run: python tools/probe_typed_shape_eye.py http://127.0.0.1:8767
"""
import sys, os, json, struct
from pathlib import Path
from playwright.sync_api import sync_playwright
def probe(url):
    rows = {}
    def received(f):
        if not isinstance(f,bytes) or not f.startswith(b'VEC1'):return
        flags,n,k,actors=struct.unpack_from('<4I',f,4)
        if flags & 64 and flags & 1:
            offset=24+k*(16+(2 if flags&12 else 0))+16*actors
            size=struct.unpack_from('<I',f,offset+12)[0]
            if size:
                for r in json.loads(f[offset+16:offset+16+size]):rows[tuple(r[:2])]=r
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('VW_CHROMIUM'),args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
        p=browser.new_page(viewport={'width':480,'height':270})
        p.on('websocket',lambda ws:ws.on('framereceived',received) if '/ws?' in ws.url else None)
        p.goto(url+'/playtest',wait_until='domcontentloaded')
        p.locator('#match select[name=fighter]').select_option('gojo')
        p.locator('#match button').click(no_wait_after=True)
        p.wait_for_function('window.__ANIME_ARENA__?.ready && __ANIME_ARENA__.diagnostics.shibuyaWard?.ready',timeout=175000)
        result=p.evaluate("""async ()=>{
          const a=__ANIME_ARENA__,snap=async q=>{
            const id=await a.captureShapeFrame(q);let out=[],cursor=0,x,n=0;
            do {x=a.readShapeFrame(id,{cursor,maxBytes:2048});if(new TextEncoder().encode(JSON.stringify(x)).length>2048)throw Error('budget');
                out.push(...x.records);cursor=x.next;n++;}while(cursor!==null);
            return {...x,pages:n,records:out};
          };
          const boxes=await snap({kind:'box'}), scalar=await snap({kind:'scalar',maxItems:8}),
          nowhere=await snap({kind:'box',region:[9000,9000,9000,9010,9010,9010]}),
          fracture=await snap({kind:'fracture',maxItems:2});
          const r=boxes.records[0], column=await snap({kind:'box',column:[r.center[0],r.center[2]],member:r.member,owner:r.owner});
          let expired=false;try{a.readShapeFrame(boxes.id);}catch{expired=true;}
          if(!expired||column.records.length!==1||column.records[0].member!==r.member)throw Error('column/expiry');
          return {boxes,scalar,nowhere,fracture,column};
        }""")
        if '--fracture-fixture' in sys.argv:
            result['fracture_calibration']=p.evaluate(Path(__file__).with_name('shape_eye_fracture_fixture.js').read_text())
        browser.close()
    b=result['boxes'];assert b['batch']=='submitted' and len(b['records'])>8 and b['pages']>1
    assert any(abs(r['yaw'])>.02 for r in b['records']) and any(max(r['size'])/min(r['size'])>3 for r in b['records'])
    import math
    for r in b['records']:
        original=rows[r['owner'],r['member']]
        assert all(math.isclose(x,y,rel_tol=2e-6,abs_tol=2e-5) for x,y in zip(r['center']+r['size']+[r['yaw']],original[2:9]))
    assert result['scalar']['batch']=='submitted' and result['scalar']['records']
    assert result['nowhere']['matched']==0 and b['pixels']=='unknown' and b['walkability']=='unknown'
    return result
if __name__=='__main__': print(json.dumps(probe(sys.argv[1]),ensure_ascii=False))
