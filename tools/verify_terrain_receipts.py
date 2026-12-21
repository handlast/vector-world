"""Real /playtest transport choreography. Opt-in fixture drops/delays actual server messages."""
from __future__ import annotations
import argparse
import os
import socket
import struct
import subprocess
import sys
import time
import urllib.request
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def serve(port, out):
    import visual_fixture
    from visual_fixture import game, Practice, PracticeSources, Recorder
    import uvicorn

    class Controlled(Practice):
        def vector_frame(self, *args, **kwargs):
            payload = super().vector_frame(*args, **kwargs)
            # Real initial/reset snapshots unchanged. On otherwise idle ticks
            # occasionally send a legal no-op VEC1 delta (24-byte raw header).
            # This supplies an identifiable packet without physical instability.
            if not payload and self.tick % 9 == 0:
                return struct.pack("<6I", game.VEC1_MAGIC, 0, self._vector_env_count, 0, 0, 0)
            return payload

    game.visual_evidence.GameEffectSources = PracticeSources
    game.visual_evidence.EngineEvidenceTracker = Recorder
    game.ArenaBridge = Controlled
    uvicorn.run(game.app, host="127.0.0.1", port=port, log_level="info", access_log=False)


def run(browser, url, out, history):
    print('starting page; history=',history,flush=True)
    page = browser.new_page(viewport={"width": 320, "height": 180})
    page.set_default_timeout(150000)
    errors = []
    page.on("pageerror", lambda e: (errors.append(str(e)),print("page-error",str(e),flush=True)))
    page.on("requestfailed", lambda r: print("request-failed",r.url,r.failure,flush=True))

    def fixture(route):
        response = route.fetch()
        before = '    if (evidenceQueue) evidenceQueue.push(() => applyMessage(event));'
        content = response.text()
        assert content.count(before) == 1
        content = content.replace(before, '    if (window.terrainTestGate?.(event, applyMessage)) return;\n' + before)
        if history:
            content = content.replace('route.get("frame_history") === "1"', '(route.get("frame_history") === "1" || true)')
        route.fulfill(response=response, body=content + '\n' + '\n'.join(
            (ROOT/'tools'/name).read_text('utf-8') for name in ('visual_fixture.js','terrain_receipt_fixture.js')))

    page.route('**/anime_arena.js', fixture)
    print('entering /playtest',flush=True)
    page.goto(url+'/playtest',wait_until='domcontentloaded')
    page.select_option("select[name=fighter]", "gojo")
    page.select_option("select[name=play]", "1")
    page.click("button[type=submit]", no_wait_after=True)
    page.wait_for_url("**/?scene=**",wait_until="commit")
    page.wait_for_function("window.terrainTest?.ready()")
    print(page.url,page.evaluate('practiceRenderer()'),flush=True)
    page.evaluate('terrainTest.startReads()')
    reads=page.evaluate('terrainTest.reads()')
    page.wait_for_function('f => terrainTest.reads()[0] >= f+6',arg=reads[0])
    normal=page.evaluate('terrainTest.reads()')
    assert normal[1]==reads[1]
    collected={"history_enabled":history,"ordinary_frames":normal[0]-reads[0],"ordinary_reads":normal[1]-reads[1],"cases":{}}
    def take(name,status):
        v=page.evaluate('terrainTest.sample()')
        collected['cases'][name]=v
        (out/f'{"on" if history else "off"}.json').write_text(json.dumps(collected,indent=2))
        keys=['epoch','state_seq','render_frame_id','rendered_terrain_version','terrain_provenance']
        assert v['meta']['terrain_alignment']==status and v["received"], v
        assert (v["history"] is not None)==history and v['reads']==normal[1]
        for key in keys:
            assert v['meta'][key]==v['quick'][key]==v['target'][key] and (not history or v['history'][key]==v['meta'][key]), (key,v)
        print('PASS',history,name,v['meta']['terrain_provenance'],flush=True)
        return v['meta']
    take('normal','matched')
    page.evaluate('terrainTest.hold()')
    def queue(pred):
        page.wait_for_function('() => ('+pred+')(terrainTest.list())')
        return page.evaluate('terrainTest.list()')
    def deliver(match,drop=False):
        return page.evaluate('([f,drop]) => terrainTest.deliver(terrainTest.list().findIndex(eval(f)),drop)', [match,drop])
    def through(kind,seq,epoch):
        while True:
            row=page.evaluate('terrainTest.deliver(0)')
            if row['kind']==kind and row.get('seq')==seq and row.get('epoch')==epoch: return
    rows=queue('a => a.filter(x=>x.kind==="vector"&&!x.full).length>=4')
    vectors=[r for r in rows if r['kind']=='vector' and not r['full']]
    a,b,c,_=vectors[:4]
    through('state',a['seq'],a['epoch'])
    take('waiting_for_vector','unknown')
    # Hold packet A back, deliver states through B, then inject A late.
    # Leave packet B out of this leg altogether (no attempt to relabel A).
    saved=page.evaluate('terrainTest.takeNext()')
    assert saved==a
    through('state',b['seq'],b['epoch'])
    assert page.evaluate('terrainTest.releaseHeld()')==a
    wrong=take('late_a_after_b','unknown')
    assert wrong['terrain_provenance']['reason']=='wrong_vector_identity'
    assert deliver(f'r=>r.kind==="vector"&&r.seq==={b["seq"]}',True)==b
    through('vector',c['seq'],c['epoch'])
    assert take('later_exact_delta','unknown')['rendered_terrain_version'] is None
    # Real reset, actual server ACK and tagged full frame, not a synthetic timer.
    page.evaluate('terrainTest.reset()')
    rows=queue(f'a=>a.some(x=>x.kind==="vector"&&x.full&&x.epoch>{c["epoch"]})')
    full=next(r for r in rows if r['kind']=='vector' and r['full'] and r['epoch']>c['epoch'])
    through('state',full['seq'],full['epoch'])
    # Previous intact scene remains drawn during scene-stage. No receipt from prior epoch.
    pending=page.evaluate('terrainTest.sample()')
    collected['cases']['reset_before_full']=pending
    assert pending['meta']['terrain_alignment']=='unknown',pending
    assert deliver(f'r=>r.kind==="vector"&&r.seq==={full["seq"]}&&r.epoch==={full["epoch"]}')==full
    revived=take('reset_trusted_full','matched')
    assert revived['epoch']==full['epoch'] and revived['rendered_terrain_version']==full['version']==1
    assert not errors
    collected['trace']=page.evaluate('terrainTest.trace()')
    collected['errors']=errors
    (out/f'{"on" if history else "off"}.json').write_text(json.dumps(collected,indent=2))
    page.close()


def main():
    if len(sys.argv)>1 and sys.argv[1]=='--serve':
        # visual_fixture logs to sys.argv[2] by convention.
        port=int(sys.argv[2]); out=sys.argv[3]; sys.argv[:]=[sys.argv[0],str(port),out,'--holdout']
        return serve(port,out)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--chromium'); p.add_argument('--out',type=Path,required=True)
    p.add_argument('--history',choices=['on','off','both'],default='both'); args=p.parse_args()
    out=args.out.resolve(); out.mkdir(parents=True,exist_ok=False)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
    url=f'http://127.0.0.1:{port}'
    with (out/'server.log').open('wb') as log:
        server=subprocess.Popen([sys.executable,__file__,'--serve',str(port),str(out)],cwd=ROOT,
            stdout=log,stderr=log,env={**os.environ,'PYTHONPATH':str(ROOT/'engine')})
        try:
            for _ in range(240):
                try: urllib.request.urlopen(url+'/playtest',timeout=1).close(); break
                except OSError:
                    if server.poll() is not None: raise
                    time.sleep(.2)
            print('test server ready',url,flush=True)
            with sync_playwright() as pw:
                b=pw.chromium.launch(executable_path=args.chromium,args=['--use-angle=swiftshader','--enable-unsafe-swiftshader'])
                for h in ([True,False] if args.history=='both' else [args.history=='on']): run(b,url,out,h)
                b.close()
        finally:
            server.terminate()
            try: server.wait(timeout=8)
            except subprocess.TimeoutExpired: server.kill(); server.wait()


if __name__=='__main__': main()
