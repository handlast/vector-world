"""Real browser acceptance, isolated from the synthetic matrix."""

import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.request

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf8")


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def record(out, label, data, blocked=False):
    folder = out / label
    folder.mkdir()
    obs, row, result = data["obs"], data["row"], data["result"]
    cap = result["_raw_capture"]
    px = cap.pop("pixels")
    save(folder / "evidence.json", data)
    mask = cap.get("geometry_mask")
    if mask and result.get("geometry_truth"):
        raw = base64.b64decode(mask["mask_b64"], validate=True)
        Image.frombytes("L", (mask["width"], mask["height"]), raw).save(folder / "geometry.png")
    truth = result["engine_truth"]
    save(folder / "engine_event.json", truth)
    print(
        label,
        truth["phase"],
        truth["state_seq"],
        result["verdict"],
        result["pixel_truth"].get("diff_area_pct"),
        flush=True,
    )
    require(px, result["verdict"])
    require(row["phase"] == truth["phase"] and row["cast_id"] == truth["cast_id"], "source mismatch")
    frames = []
    for key in ("on1", "off", "on2"):
        buf = base64.b64decode(px[key + "_b64"], validate=True)
        require(len(buf) == px["width"] * px["height"] * 4, "bad readback")
        image = Image.frombytes("RGBA", (px["width"], px["height"]), buf)
        image.save(folder / (key + ".png"))
        frames.append(image)
    diff = ImageChops.difference(frames[0].convert("RGB"), frames[1].convert("RGB"))
    diff.save(folder / "diff.png")
    for filename, original in zip(("on1", "off", "on2", "diff"), [*frames, diff]):
        with Image.open(folder / (filename + ".png")) as saved:
            require(saved.size == original.size and saved.tobytes() == original.tobytes(), "corrupt PNG")
    require(frames[0].tobytes() == frames[2].tobytes(), "restore drift")
    require(
        row in obs["objects"]
        and row["id"] == cap["instance_id"] == truth["instance_id"] == result["instance_id"],
        "instance mismatch",
    )
    require(
        row["event_id"]
        and row["event_id"] == row["source_event_id"] == cap["source_event_id"] == truth["event_id"],
        "event mismatch",
    )
    require(
        cap["part_ids"]
        and len(cap["part_ids"]) == len(set(cap["part_ids"]))
        and row["render_state"] == "submitted_isolated"
        and cap["isolated_target_only"]
        and truth["effect_active"],
        "inactive or shared",
    )
    require(
        all(
            obs["frame_id"][k] == result["frame_id"][k]
            for k in ("epoch", "state_seq", "render_frame_id", "terrain_version")
        ),
        "frame mismatch",
    )
    require(
        result["verdict"] == ("ZERO_PIXEL_DIFF" if blocked else "CONFIRMED_DIFF_DETECTED")
        and bool(diff.getbbox()) != blocked,
        result["verdict"],
    )
    return truth


def sample(page, out, label, phases, *, skip="", after=0, blocked=False, bloom=False, timeout=35):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        pair = page.evaluate(
            """async ({phases,skip,after,bloom,nextFrameMs}) => {
          let timer, frameWaitExpired = false;
          const missingFrame = new Promise((_, reject) => {
            timer = setTimeout(() => {
              frameWaitExpired = true;
              reject(new Error("Timed out waiting for the next rendered evidence frame"));
            }, nextFrameMs);
          });
          try {
            return await Promise.race([missingFrame, __vwDiag.withRenderedFrame(async () => {
              // Fail only if the draw callback never started. A late callback
              // drains normally without observing or taking any pixel sample.
              if (frameWaitExpired) return;
              clearTimeout(timer);
              const obs = await __vwDiag.quickObserve();
              const row = obs.objects.find(o => o.id && o.render_state === "submitted_isolated"
                && o.event_id && o.event_id === o.source_event_id && phases.includes(o.phase)
                && o.cast_id !== skip && obs.frame_id.state_seq > after);
              if (!row) return [{obs}];
              const take = async () => ({obs,row,bloom:practiceBloom(),
                result:await __vwDiag.targetedEvidence(row.id,
                  {includeRawCapture:true, preferAsync:false, sampleWidth:256, sampleHeight:144})});
              const first = await take();
              if (!bloom) return [first];
              try {
                practiceBloom(0);
                return [first, await take()];
              } finally { practiceBloom(first.bloom.strength); }
            })]);
          } finally { clearTimeout(timer); }
        }""",
            dict(phases=phases, skip=skip, after=after, bloom=bloom,
                 nextFrameMs=max(1, int(1000 * (deadline - time.monotonic())))),
        )
        data = pair[0]
        if "row" in data:
            truth = record(out, label, data, blocked)
            if bloom:
                other = record(out, "no_bloom", pair[1])
                require(
                    truth == other
                    and data["bloom"]["enabled"]
                    and data["bloom"]["strength"] > 0
                    and pair[1]["bloom"]["strength"] == 0
                    and data["result"]["render_truth"]["postprocessing_active"],
                    "bloom control unavailable",
                )
                with Image.open(out / label / "diff.png") as a, Image.open(out / "no_bloom/diff.png") as b:
                    delta = ImageChops.difference(a, b)
                    delta.save(out / "bloom_delta.png")
                    require(delta.getbbox(), "no measurable bloom change")
                    peak = max(hi for lo, hi in delta.getextrema())
                    save(
                        out / "bloom_delta.json",
                        dict(
                            max_channel_delta=peak,
                            bbox=delta.getbbox(),
                            changed_pixels=sum(
                                n
                                for n, rgb in delta.getcolors(delta.width * delta.height)
                                if rgb != (0, 0, 0)
                            ),
                        ),
                    )
            return truth
        save(out / (label + "_poll.json"), data)
        page.wait_for_timeout(30)
    raise TimeoutError(f"{label}: {data}")


def enter(page, base, fighter):
    page.goto(base + "/playtest")
    page.select_option("select[name=fighter]", fighter)
    page.select_option("select[name=play]", "1")
    page.click("button[type=submit]")
    page.wait_for_url("**/?scene=**")
    page.wait_for_function("window.__vwDiag && document.querySelector('#socket-dot.online')")
    page.wait_for_function("window.practiceReady?.()")
    print(page.evaluate("practiceRenderer()"), flush=True)
    require(f"fighter={fighter}&play=1" in page.url, page.url)
    page.evaluate("""() => {
      window.practiceKeys = [];
      addEventListener("keydown", e => practiceKeys.push({
        code:e.code, key:e.key, trusted:e.isTrusted, url:location.href, time:e.timeStamp
      }), true);
    }""")
    print(page.url, flush=True)


def press(page, out, key):
    page.keyboard.press(key)
    event = page.evaluate("practiceKeys.at(-1)")
    require(event and event["trusted"] and event["code"] == "Digit" + key, "missing browser key")
    with (out / "keys.jsonl").open("a", encoding="utf8") as f:
        print(json.dumps(event), file=f)


def drive(page, base, out):
    enter(page, base, "yuta")
    save(out / "before.json", page.evaluate("() => __vwDiag.quickObserve()"))
    press(page, out, "5")
    hit = sample(page, out, "ladder", ["new_hit", "sustained"], bloom=True)
    follow = sample(page, out, "sustained", ["sustained"], after=hit["state_seq"])
    page.evaluate("practiceWall()")
    wall = sample(page, out, "blocked", ["sustained"], blocked=True, after=follow["state_seq"])
    require(hit["event_id"] == follow["event_id"] == wall["event_id"], "different hit")
    enter(page, base, "gojo")
    page.evaluate("practiceProp()")
    sample(page, out, "unnamed", ["placed"])
    page.evaluate("retireProp()")
    last = ""
    for i in (1, 2):
        press(page, out, "2")
        shot = sample(page, out, f"flight{i}", ["flight"], skip=last)
        moved = sample(page, out, f"moving{i}", ["flight"], skip=last, after=shot["state_seq"])
        tail = sample(page, out, f"impact{i}", ["impact_tail"], skip=last)
        require(
            shot["event_id"] == moved["event_id"] and shot["position"] != moved["position"],
            "movement unproven",
        )
        require(
            shot["cast_id"] == moved["cast_id"] == tail["cast_id"] != last and tail["kind"] == "red_impact",
            "cast mismatch",
        )
        last = shot["cast_id"]
        if i == 1:
            page.wait_for_function("readyForNext()")


def audit(out):
    """Join every saved observation to the actual game log, including the initial contact."""
    with (out / "events.jsonl").open(encoding="utf8") as f:
        log = [json.loads(line) for line in f]
    with (out / "keys.jsonl").open(encoding="utf8") as f:
        keys = [json.loads(line) for line in f]
    casts = [r for r in log if "input" in r]
    require(
        [k["key"] for k in keys if k["trusted"]] == [r["input"]["skill_key"] for r in casts],
        "key/command mismatch",
    )
    require([r["input"]["skill_key"] for r in casts] == ["5", "2", "2"], "unexpected inputs")
    for cmd in casts:
        require(
            cmd["ack"]["ok"]
            and cmd["ack"]["actor"] == cmd["input"]["actor_id"]
            and cmd["input"]["view"] == "first_person",
            "reject unacknowledged input",
        )
    players = [r for r in log if "player" in r and "frame" not in r]
    yuta, gojo = players
    require(
        [r["ack"]["actor"] for r in casts] == [yuta["player"], gojo["player"], gojo["player"]], "wrong caster"
    )
    samples = {}

    def match(label, player, phase):
        data = json.loads((out / label / "evidence.json").read_text("utf8"))
        truth = data["result"]["engine_truth"]
        row, iid = data["row"], truth["instance_id"]
        frames = [
            r
            for r in log
            if r.get("player") == player
            and "frame" in r
            and r["frame"]["epoch"] == truth["epoch"]
            and r["frame"]["state_seq"] == truth["state_seq"]
        ]
        (frame,) = frames
        obj = frame["frame"]["instances"][iid]
        require(
            obj["phase"] in phase
            and obj["event_id"] == row["event_id"]
            and obj.get("cast_id") == truth["cast_id"]
            and frame["partner"] == [7, 0],
            label,
        )
        samples[label] = dict(
            frame=data["obs"]["frame_id"],
            event=row["event_id"],
            cast=row["cast_id"],
            area_pct=data["result"]["pixel_truth"]["diff_area_pct"],
        )
        return obj, frame

    (hit,) = [
        r
        for r in log
        if r.get("player") == yuta["player"]
        and "frame" in r
        and any(
            o["phase"] == "new_hit" and o["triggered_this_frame"] for o in r["frame"]["instances"].values()
        )
    ]
    (first,) = [o for o in hit["frame"]["instances"].values() if o["phase"] == "new_hit"]
    require(
        first["target_id"] == yuta["target"]
        and hit["frame"]["tick"] > casts[0]["tick"]
        and any(
            c["owner"] == yuta["player"]
            and c["domain"] == casts[0]["ack"]["skill"]
            and round(c["times"].get(yuta["target"], -1), 4) == first["contact_at_s"]
            for c in hit["contacts"]
        ),
        "no authoritative contact",
    )
    save(out / "new_hit.json", hit)
    for label in ("ladder", "no_bloom", "sustained", "blocked"):
        obj, frame = match(label, yuta["player"], ("new_hit", "sustained"))
        require(
            obj["event_id"] == first["event_id"]
            and obj["target_id"] == first["target_id"]
            and obj["cast_id"] == first["cast_id"]
            and frame["frame"]["tick"] >= hit["frame"]["tick"],
            "unrelated contact",
        )
    require(samples["ladder"]["frame"] == samples["no_bloom"]["frame"], "bloom frame mismatch")
    (placed,) = [r["placed"] for r in log if "placed" in r]
    prop, _ = match("unnamed", gojo["player"], ("placed",))
    require("skill" not in placed and placed["event_id"] == prop["event_id"], "unbound prop")
    seen = set()
    for i in (1, 2):
        for prefix in ("flight", "moving"):
            shot, state = match(f"{prefix}{i}", gojo["player"], ("flight",))
            require(
                state["frame"]["tick"] > casts[i]["tick"]
                and any(
                    p["id"] == shot["cast_id"]
                    and p["owner_id"] == gojo["player"]
                    and p["pos"] == shot["position"]
                    and p["skill"] == casts[i]["ack"]["skill"]
                    for p in state["shots"]
                ),
                "unbound flight",
            )
        tail, state = match(f"impact{i}", gojo["player"], ("impact_tail",))
        require(
            any(
                e["owner_id"] == gojo["player"]
                and e["id"] == tail["cast_id"]
                and e["kind"] == "red_impact"
                and e["point"] == tail["position"]
                and tail["instance_id"] == f"red_impact:{e['seq']}:{e['id']}"
                for e in state["projectiles"]
            ),
            "unbound impact",
        )
        seen.update([shot["event_id"], tail["event_id"]])
    require(len(seen) == 4, "crossed events")
    return samples


def run(root, port, timeout, *, holdout=None):
    root.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix="browser-", dir=root))
    print(out, flush=True)
    base = f"http://127.0.0.1:{port}"
    report = dict(status="UNVERIFIED", artifacts_dir=str(out), errors=[])
    report["revision"] = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    report["worktree"] = subprocess.check_output(["git", "status", "--short"], cwd=ROOT, text=True).strip()
    with (out / "server.log").open("wb") as log:
        server = subprocess.Popen(
            [sys.executable, "-X", "utf8", str(HERE / "visual_fixture.py"), str(port), str(out)]
            + (["--holdout"] if holdout else []),
            env={**os.environ, "PYTHONPATH": str(ROOT / "engine")},
            cwd=ROOT,
            stdout=log,
            stderr=log,
        )
        try:
            deadline = time.monotonic() + timeout
            while True:
                try:
                    with urllib.request.urlopen(base + "/playtest", timeout=1) as r:
                        (out / "playtest.html").write_bytes(r.read())
                    break
                except OSError:
                    if server.poll() is not None or time.monotonic() > deadline:
                        raise
                    time.sleep(0.2)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(
                    channel="msedge" if sys.platform == "win32" else "chromium",
                    headless=True,
                    args=["--use-angle=swiftshader"],
                )
                report.update(browser=browser.version, platform=sys.platform, headless=True)

                page = browser.new_page(viewport={"width": 480, "height": 270})
                page.set_default_timeout(timeout * 1000)
                page.on("pageerror", lambda e: report["errors"].append(str(e)))
                page.on(
                    "console",
                    lambda msg: report["errors"].append(msg.text[:400]) if msg.type == "error" else None,
                )

                def fixture(route):
                    response = route.fetch()
                    route.fulfill(
                        response=response,
                        body=response.text()
                        + "\n"
                        + (HERE / "visual_fixture.js").read_text("utf8")
                        + ("\n" + (HERE / "visual_holdout.js").read_text("utf8") if holdout else ""),
                    )

                page.route("**/anime_arena.js", fixture)
                try:
                    report["user_agent"] = page.evaluate("navigator.userAgent")
                    if holdout:
                        report["samples"] = holdout(page, base, out)
                    else:
                        drive(page, base, out)
                        report["samples"] = audit(out)
                    report["renderer"] = page.evaluate("practiceRenderer()")
                    require(not report["errors"], "browser errors")
                    report["status"] = "CAPTURED" if holdout else "PASS"
                except Exception:
                    print(report["errors"][:4], flush=True)
                    try:
                        page.screenshot(path=out / "failure.png", timeout=5000)
                    except Exception as exc:
                        report["errors"].append(str(exc))
                    raise
                finally:
                    browser.close()
        except Exception:
            report["status"] = "UNVERIFIED"
            report["reason"] = traceback.format_exc()
        finally:
            server.terminate()
            server.wait(timeout=10)
    report["server_log_bytes"] = (out / "server.log").stat().st_size
    save(out / "report.json", report)
    save(
        out / "sha256.json",
        {
            p.relative_to(out).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in out.rglob("*")
            if p.is_file()
        },
    )
    return report


if __name__ == "__main__":
    import verify_visual_evidence as suite

    result = run(suite.ARTIFACT_DIR, suite._free_port(), 65)
    print(result.get("reason", result["status"]))
    sys.exit(int(result["status"] != "PASS"))
