"""Real local Playwright browser route. Passive opponent and deterministic
spawn for reproducibility; no native-GPU performance claim."""
import argparse, hashlib, json, os, socket, struct, subprocess, sys, time
from pathlib import Path
from urllib.request import urlopen
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"engine"))


def serve(port):
    import boss_ai, test_magnet_shop_interior as m, uvicorn, web_bridge as b
    ctor=b.ArenaBridge.__init__
    def spawn(arena,*args,**kw):
        ctor(arena,*args,**kw)
        if arena.scene_id=="shibuya_ward_2025":
            for who,pos in [("gojo_satoru",(18.,-27.)),("ryomen_sukuna",(18.,-80.))]:
                a=arena._duelist(who);a.anchor=pos;a.base_y=0.
            st=arena._ward_streamer
            print("PACK",json.dumps({"mode":st.pack.shell_spatial_index_enabled(),"requested":arena.shell_index,
                  "oriented":bool(arena.ward_oriented),"pack":id(st.pack)}),flush=True)
    b.ArenaBridge.__init__=spawn
    boss_ai.step_all=m._controlled_physics
    b.sound_fx.DEFAULT_SOUND_BANK=b.sound_fx.ProceduralSoundBank(enabled=False)
    uvicorn.run(b.app,host="127.0.0.1",port=port,access_log=False,ws_ping_interval=None)


def run(out,chromium,modes,steps):
    from playwright.sync_api import sync_playwright
    out.mkdir(parents=True,exist_ok=True)
    with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
    base=f"http://127.0.0.1:{port}"
    results={}
    with (out/"server.log").open("w")as log:
        server=subprocess.Popen([sys.executable,__file__,"--serve",str(port)],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
        try:
            for _ in range(300):
                if server.poll()is not None:raise RuntimeError("server stopped")
                try:
                    with urlopen(base+"/playtest",timeout=1):break
                except OSError:time.sleep(.2)
            else:raise TimeoutError("server start")
            with sync_playwright()as pw:
                browser=pw.chromium.launch(executable_path=chromium,args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
                for mode in modes:
                    page=browser.new_page(viewport={"width":288,"height":162})
                    state={}; sockets=[]; errors=[]; frames=[]; updates=[]; live_rooms=set()
                    with (out/(mode+".jsonl")).open("w",buffering=1)as trace:
                        def received(frame):
                            if trace.closed:return
                            if isinstance(frame,bytes):
                                if len(frame)>=24 and len(frames)<10:
                                    header=struct.unpack_from("<6I",frame)
                                    if header[1]&1:
                                        frames.append({"bytes":len(frame),"header":header,"sha256":hashlib.sha256(frame).hexdigest()})
                                return
                            v=json.loads(frame)
                            if "actors" not in v:return
                            state.update(v)
                            ward=v.get("shibuya_ward") or v.get("shibuya_ward_delta")
                            if ward:updates.append(ward)
                            if ward and ward.get("battle_ownership"):
                                live_rooms.clear()
                                live_rooms.update(p["bldg_id"] for p in ward["battle_ownership"]["parts"] if p.get("live_apertures"))
                            actor=next((a for a in v["actors"]if a.get("player_controlled")),v["actors"][0])
                            trace.write(json.dumps({"tick":v.get("tick"),"pos":actor["pos"],"shell":v.get("room_shell_index"),
                                "live_rooms":sorted(live_rooms)})+"\n")
                        def on_ws(ws):
                            if "/ws?" in ws.url:sockets.append(ws.url);ws.on("framereceived",received)
                        page.on("websocket",on_ws);page.on("pageerror",lambda e:errors.append(str(e)))
                        page.goto(base+"/playtest?diag=1"+(""if mode=="default"else "&shellIndex="+mode),wait_until="domcontentloaded")
                        page.locator("#match select[name=fighter]").select_option("gojo")
                        page.locator("#match button").click(no_wait_after=True)
                        page.wait_for_function("window.__ANIME_ARENA__?.ready && __ANIME_ARENA__.state.actors.some(a=>a.player_controlled)",timeout=120000)
                        assert sockets and ("shellIndex="+mode in sockets[-1] if mode!="default"else "shellIndex=" not in sockets[-1])
                        assert bool(state.get("room_shell_index",{}).get("enabled"))==(mode=="1")
                        results[mode]={"url":page.url,"socket":sockets[-1],"initial":frames[0],"telemetry":state.get("room_shell_index"),"live_rooms":sorted(live_rooms),"steps":[]}
                        def pos():return next((a for a in state["actors"]if a.get("player_controlled")),state["actors"][0])["pos"]
                        def walk(key,goal,label,limit=45,sprint=False):
                            trace.write(json.dumps({"down":key,"label":label})+"\n");page.keyboard.down(key)
                            if sprint:page.keyboard.down("Shift")
                            start=pos()
                            try:
                                end=time.monotonic()+limit
                                while time.monotonic()<end:
                                    page.wait_for_timeout(50)
                                    if goal(*pos()):break
                                else:raise AssertionError(f"{mode} {label} stuck at {pos()}, started {start}")
                            finally:
                                page.keyboard.up(key)
                                if sprint:page.keyboard.up("Shift")
                            page.wait_for_timeout(350)
                            results[mode]["steps"].append({"label":label,"pos":pos(),"shell":state.get("room_shell_index"),"live_rooms":sorted(live_rooms)})
                        if steps and mode in ("0","1"):
                            walk("d",lambda x,y,z:x>=28,"MAGNET entry")
                            walk("a",lambda x,y,z:x<=18.5,"exit")
                            walk("w",lambda x,y,z:z<=-90,"north street")
                            walk("d",lambda x,y,z:x>=20,"north lane")
                            walk("w",lambda x,y,z:z<=-160,"cross-district unload",120,sprint=True)
                            assert not ({"shibuya2025-layout-v1:557eda346632","shibuya2025-layout-v1:7f2b5a232aed"} & live_rooms), live_rooms
                            walk("s",lambda x,y,z:z>=-90,"return street",120,sprint=True)
                            walk("a",lambda x,y,z:x<=18.5,"west lane")
                            walk("s",lambda x,y,z:z>=-27.5,"return south")
                            walk("d",lambda x,y,z:x>=28,"MAGNET revisit")
                            assert "shibuya2025-layout-v1:7f2b5a232aed" in live_rooms
                        results[mode]["full_frames"]=frames
                        results[mode]["last_ward_keys"]=list(updates[-1]) if updates else []
                        results[mode]["last_shell"]=state.get("room_shell_index")
                        results[mode]["errors"]=errors
                        (out/"result.json").write_text(json.dumps(results,indent=2))
                        assert not errors, errors
                        page.close()
                if len(results)>1:
                    first=next(iter(results.values()))["initial"]
                    assert all(v["initial"]==first for v in results.values()),"initial VEC1 mismatch by requested mode"
                browser.close()
        finally:
            (out/"result.json").write_text(json.dumps(results,indent=2))
            server.terminate()
            try:server.wait(timeout=10)
            except subprocess.TimeoutExpired:server.kill();server.wait()


if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--serve",type=int);a.add_argument("--out",type=Path);a.add_argument("--chromium",default=os.environ.get("VW_CHROMIUM"))
    a.add_argument("--modes",default="default,0,1");a.add_argument("--steps",action="store_true")
    o=a.parse_args()
    if o.serve:serve(o.serve)
    else:run(o.out,o.chromium,o.modes.split(","),o.steps)
