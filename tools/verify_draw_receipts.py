"""Actual /playtest locked frame; compare anonymous part-order and actual draw/zero delta."""
import argparse, base64, hashlib, json, os, socket, subprocess, sys, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
from visual_browser import enter

ROOT = Path(__file__).resolve().parents[1]

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', required=True, type=Path)
    p.add_argument('--chromium')
    p.add_argument('--local',action='store_true',help='run sampler on the real renderer, compile offline against the exact logged engine frame')
    p.add_argument('--quick',action='store_true',help='original player-frame draw telemetry only, no pixel claims')
    args = p.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
    url = f'http://127.0.0.1:{port}'
    with (out/'server.log').open('wb') as log:
        server = subprocess.Popen([sys.executable, str(ROOT/'tools/visual_fixture.py'),str(port),str(out),'--holdout'],
            cwd=ROOT, env={**os.environ,'PYTHONPATH':str(ROOT/'engine')},stdout=log,stderr=log)
        try:
            for _ in range(240):
                try: urllib.request.urlopen(url+'/playtest',timeout=1).close(); break
                except OSError:
                    if server.poll() is not None: raise
                    time.sleep(.2)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=args.chromium,headless=True,args=['--use-angle=swiftshader','--enable-unsafe-swiftshader'])
                page = browser.new_page(viewport={'width':320,'height':180}); page.set_default_timeout(120000)
                errors = []
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.on('console',lambda msg: print(msg.text[:220],flush=True) if msg.text.startswith('receipt-fixture ') else None)
                def fixture(route):
                    response = route.fetch()
                    route.fulfill(response=response,body=response.text()+'\n'+'\n'.join(
                        (ROOT/'tools'/name).read_text('utf-8') for name in ('visual_fixture.js','visual_draw_receipts.js')))
                page.route('**/anime_arena.js',fixture)
                enter(page,url,'gojo')
                page.evaluate('placeReceiptProps()')
                first = page.evaluate('ordinaryReceiptStart()')
                page.wait_for_function('s => ordinaryReceiptStart()[0]>=s+6',arg=first[0])
                last = page.evaluate('ordinaryReceiptStart()')
                print('ordinary span',first,last,flush=True)
                packet = page.evaluate('local => Promise.race([runReceiptCases(local), new Promise((_,r)=>setTimeout(()=>r(new Error("receipt suite timeout")),100000))])','quick' if args.quick else args.local)
                packet.update(ordinary_reads=last[1]-first[1],ordinary_frames=last[0]-first[0],
                              renderer=page.evaluate('practiceRenderer()'),errors=errors,browser=browser.version)
                browser.close()
        finally:
            server.terminate()
            try: server.wait(timeout=10)
            except subprocess.TimeoutExpired: server.kill(); server.wait()
    packet['mode'] = 'real-player-offscreen-readback/offline-compiler' if args.local else 'live-socket/native-canvas'
    if args.quick:
        packet['mode']='real-player-frame/renderer-submission-only'
        (out/'result.json').write_text(json.dumps(packet,ensure_ascii=False,indent=2),'utf8')
        assert packet['actual_frame_draws']==[1,1,0] and packet['ordinary_reads']==0 and not packet['errors']
        assert len(packet['cases'])==6 and len({json.dumps(r['frame'],sort_keys=True) for r in packet['cases']})==1
        for row in packet['cases']:
            q=row['rawQuick']; assert q['source_event_id'] and q['mesh_submitted']==(row['i']<2) and q['drawn_instances']==int(row['i']<2),q
        print('PASS: player-frame submissions in both orders (pixels not sampled)')
        return
    if args.local:
        sys.path.insert(0,str(ROOT/'engine'))
        from visual_evidence import compile_quick_observe, compile_targeted_evidence
        observed = {}
        for line in (out/'events.jsonl').read_text().splitlines():
            frame=json.loads(line).get('frame')
            if frame: observed[(frame['epoch'],frame['state_seq'])]=frame
        for row in packet['cases']:
            meta=row['frame']; frame=observed[(meta['epoch'],meta['state_seq'])]
            result=compile_targeted_evidence(engine_frame=frame,instance_id=row['rawMeta']['instance_id'],render_capture={**row['rawMeta'],'pixels':row['pixels']})
            quick=compile_quick_observe(engine_frame=frame,render_snapshot={**meta,'instances':[row['rawQuick']]})
            row['facts']=result['facts']; row['verdict']=result['verdict']
            row['quick']=next(o['render_state'] for o in quick['objects'] if o['id']==row['rawMeta']['instance_id'])
    for row in packet['cases']:
        px = row.pop('pixels')
        if px:
            raw = [base64.b64decode(px[f'{k}_b64'],validate=True) for k in ('on1','off','on2')]
            row['rgb_pixels_changed'] = sum(raw[0][j:j+3]!=raw[1][j:j+3] for j in range(0,len(raw[0]),4))
            row['byte_restore'] = raw[0]==raw[2]
            row['hashes'] = [hashlib.sha256(b).hexdigest() for b in raw]
            for key,b in zip(('on1','off','on2'),raw):
                (out/f"{row['i']}-{int(row['reverse'])}-{key}.rgba").write_bytes(b)
            row['size']=[px['width'],px['height']]
    (out/'result.json').write_text(json.dumps(packet,ensure_ascii=False,indent=2),'utf8')
    rows = packet['cases']
    assert packet['actual_frame_draws'] == [1,1,0], packet['actual_frame_draws']
    assert not packet['ordinary_reads'] and not packet['errors'] and len(rows)==6
    assert len({json.dumps(r['frame'],sort_keys=True) for r in rows}) == len({r['pose'] for r in rows}) == 1
    for a,b in zip(rows[:3],rows[3:]):
        assert a['i']==b['i'] and a['parts']==b['parts'][::-1] and a['source'] and a['source']==b['source']
        assert a.get('hashes')==b.get('hashes') and a['facts']==b['facts']
    for r in rows:
        i=r['i']; drawn = i<2
        assert r['quick']==('submitted_isolated' if drawn else 'not_submitted'), r
        assert r['facts']==dict(mesh_submitted=drawn,sample_valid=drawn,rgb_diff_nonzero=(i==0 if drawn else None)),r
        assert r['reads']==(3 if drawn else 0) and r['draws'][i]==(2 if drawn else 0),r
        if drawn:
            assert r['byte_restore'] and (r['rgb_pixels_changed']>0)==(i==0)
    print('PASS: exact-frame order invariant, positive, transparent zero, no draw, ordinary frames')
if __name__=='__main__': main()
