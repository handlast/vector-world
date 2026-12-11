"""Check skinned actors through the real local Three.js arena and WebSocket."""
import argparse
import base64
import json
from pathlib import Path

from playwright.sync_api import sync_playwright


def verify(base, chromium, out):
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as play:
        browser = play.chromium.launch(
            executable_path=chromium,
            args=["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
        )
        errors, requests, response_codes = [], [], []
        page = browser.new_page(viewport={"width": 920, "height": 570})
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        page.on("request", lambda request: requests.append(request.url))
        page.on("response", lambda response: response_codes.append((response.url, response.status)))
        page.goto(base + "/?scene=shinjuku_ruins&capture=1", wait_until="domcontentloaded")
        page.wait_for_function("""() => {
            const a=window.__ANIME_ARENA__;
            return a?.ready && a.diagnostics.vectorEngine.ready &&
              ['gojo_satoru','ryomen_sukuna'].every(p=>a.voxelActorState(p)?.visible);
        }""", timeout=60000)
        page.evaluate("""()=>{
            const a=window.__ANIME_ARENA__;
            a.setCameraMode('fixed');
            a.send({type:'prompt_rule',prompt:'召唤魔虚罗'});
            a.send({type:'prompt_rule',prompt:'召唤颚吐'});
        }""")
        presets = ["gojo_satoru", "ryomen_sukuna", "mahoraga", "merged_beast_agito"]
        page.wait_for_function("""ps => ps.every(p=>window.__ANIME_ARENA__.voxelActorState(p)?.visible)""",
                               arg=presets, timeout=45000)
        snapshot = page.evaluate("""ps => {
            const a=window.__ANIME_ARENA__;
            return Object.fromEntries(ps.map(p=>[p,{actor:a.state.actors.find(x=>x.preset===p),mesh:a.voxelActorState(p)}]));
        }""", presets)
        for preset, record in snapshot.items():
            actor, mesh = record["actor"], record["mesh"]
            assert "Head" in mesh["bones"] and "Torso" in mesh["bones"], preset
            assert abs(mesh["worldPosition"][1] - actor["pos"][1]) < 1.6, (preset, mesh, actor["pos"])
        assert abs(snapshot["mahoraga"]["mesh"]["profile"]["height"]-3.8) < 1e-6
        assert "TailHead" in snapshot["merged_beast_agito"]["mesh"]["bones"]
        first = page.evaluate("window.__ANIME_ARENA__.boneWorldPositions('mahoraga').Head")
        page.wait_for_function("""p=>{
            const v=window.__ANIME_ARENA__.boneWorldPositions('mahoraga').Head;
            return v && v.some((n,i)=>Math.abs(n-p[i])>.018);
        }""", arg=first, timeout=10000)
        # Deliberately choose a same-game fixed observation camera; no server fixture.
        page.evaluate("""()=>{
            const a=window.__ANIME_ARENA__, rows=a.state.actors.filter(o=>o.hp>0);
            const ctr=rows.reduce((s,o)=>s.map((v,i)=>v+o.pos[i]/rows.length),[0,0,0]);
            a.setFixedCameraPose([ctr[0]-22,ctr[1]+13,ctr[2]+24],[ctr[0],ctr[1]+4.25,ctr[2]]);
        }""")
        png=page.evaluate("()=>window.__ANIME_ARENA__.captureDataURL()")
        (out / "voxel-actors-live.png").write_bytes(base64.b64decode(png.split(",",1)[1]))
        page.keyboard.press("p")
        page.wait_for_function("""() => {
            const a=window.__ANIME_ARENA__, f=a.diagnostics.firstPerson;
            return f?.handsVisible && !!f.actorId && !a.voxelActorState(f.preset)?.visible;
        }""", timeout=15000)
        assert not any("gojo_shinjuku.vrm" in request for request in requests), requests
        roster_link = page.get_by_role("link", name="角色库")
        assert roster_link.get_attribute("href") == "/voxel_roster.html"

        lib = browser.new_page(viewport={"width": 1000, "height": 730})
        lib.on("pageerror", lambda exc: errors.append(str(exc)))
        lib.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        lib.goto(base + "/voxel_roster.html")
        library = {}
        for name in [*presets, "yuta_okkotsu", "rika"]:
            lib.locator(f'button[data-preset="{name}"]').click()
            specs = lib.evaluate("""()=>({
                preset:window.__VOXEL_SHOWROOM__.preset,bones:window.__VOXEL_SHOWROOM__.bones,
                label:document.querySelector('#status').textContent,joints:window.__VOXEL_SHOWROOM__.joints
            })""")
            assert specs["preset"] == name and specs["bones"] >= 15, specs
            if name in ["yuta_okkotsu", "rika"]:
                assert "仅预览" in specs["label"], specs
            library[name] = specs
        lib.get_by_role("button", name="演示关节动作").click()
        lib.wait_for_function("""base=>{
            const displayed=window.__VOXEL_SHOWROOM__.joints;
            return Object.keys(base).some(k=>displayed[k].some((v,i)=>Math.abs(v-base[k][i])>.02));
        }""", arg=library["rika"]["joints"])
        lib.get_by_role("button", name="转到侧面").click()
        lib.screenshot(path=str(out / "voxel-roster-rika.png"), timeout=60000)
        assert not errors, errors
        assert not [(url,code) for url,code in response_codes if code >= 400], response_codes
        browser.close()
        (out / "proof.json").write_text(json.dumps({"live": snapshot, "roster": library}, ensure_ascii=False, indent=2))
        print("PASS: 4 live roster skins, FPS body/hand separation, 6 showroom rigs and animated Rika joints")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8765")
    parser.add_argument("--chromium", default=None, help="Optional Chromium executable")
    parser.add_argument("--output", type=Path, default=Path("tmp/voxel-roster-browser-proof"))
    args = parser.parse_args()
    verify(args.url.rstrip("/"), args.chromium, args.output)
