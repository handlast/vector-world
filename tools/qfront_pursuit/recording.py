"""Capture game WebGL output from recorded authoritative packets, not live FPS."""
from __future__ import annotations

import base64
import json
import math
import subprocess

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

from bvb_director.browser import arena
from .route import HZ, STEPS, require

# Step the browser presentation clock once per recorded sample. Never use this
# mode for frame pacing: server simulation and rendering run independently.
CLOCK = """
const raf = window.requestAnimationFrame.bind(window);
let replay = false, jobs = [], now = 0;
window.requestAnimationFrame = callback => {
  if (replay) return jobs.push(callback);
  return raf(t => { if (replay) jobs.push(callback); else callback(t); });
};
window.pendingSample = () => jobs.length > 0;
window.freezePresentation = () => {
  now = performance.now(); replay = true;
  performance.now = () => now;
};
window.paintSample = dt => {
  now += dt;
  const queue = jobs; jobs = [];
  for (const callback of queue) callback(now);
  const {state:s,diagnostics:d} = window.__ANIME_ARENA__;
  return {tick:s.tick, mode:d.cameraMode, hands:d.firstPerson.handsVisible,
          player:d.firstPerson.actorId, yaw:d.firstPerson.viewAngles[0], view:d.viewCamera,
          n:d.renderedFrames, image:document.querySelector("#stage").toDataURL("image/jpeg", .93)};
};
"""


def recorder(packets, stride):
    def capture(bridge, sample):
        if sample["tick"] % stride:
            return
        vec = bridge.vector_frame(include_actors=False)
        state = bridge.public_state()
        packets.append((sample, state, vec))
    return capture


def capture_frames(browser, url, packets, folder, stride):
    page = browser.new_page(viewport={"width": 640, "height": 360}, device_scale_factor=1)
    errors, sockets = [], []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.add_init_script(CLOCK)
    page.route_web_socket("**/ws?*", lambda ws: sockets.append(ws))
    page.goto(url + "&play=1", wait_until="domcontentloaded")
    for _ in range(100):
        if sockets:
            break
        page.wait_for_timeout(100)
    require(len(sockets) == 1, f"No single game socket: {errors}")
    socket = sockets[0]
    poses = []
    for i, (sample, state, vec) in enumerate(packets):
        socket.send(json.dumps(state, separators=(",",":"), allow_nan=False))
        socket.send(vec)
        page.wait_for_function("t=>window.__ANIME_ARENA__?.state?.tick === t", arg=state["tick"],
                               polling=20, timeout=30000)
        if i == 0:
            page.wait_for_function("""() => {
              const d=__ANIME_ARENA__.diagnostics;
              return d.survey?.ready && d.cameraMode==='player' && d.firstPerson.handsVisible;
            }""", timeout=30000)
            page.mouse.move(200, 175)
            page.mouse.down()
            page.evaluate("freezePresentation()")
            # Allow the already-requested frame callback to enter the queue.
            page.wait_for_function("pendingSample", polling=20, timeout=30000)
        dx = round((sample["yaw"] - packets[0][0]["yaw"]) / -.0024)
        page.mouse.move(200 + dx, 175)
        row = page.evaluate("paintSample", 1000 * stride / HZ)
        expected = next(a for a in state["actors"] if a["player_controlled"])
        eye = expected["pos"].copy()
        eye[1] += expected["eye_height"]
        require(row["mode"] == "player" and row["hands"] and row["player"] == expected["id"]
                and math.dist(row["view"]["position"], eye) < .18
                and abs(math.remainder(row["yaw"] - sample["yaw"], math.tau)) < .016
                and (not poses or row["n"] > poses[-1]["n"]) and not errors,
                f"Not a submitted first-person frame at {sample['tick']}: {str(row)[:300]}, {errors}")
        image = base64.b64decode(row.pop("image").split(",")[1])
        (folder / f"{i:03d}.jpg").write_bytes(image)
        poses.append(row)
        if i % 12 == 0:
            print(folder.name, i, "of", len(packets), flush=True)
    (folder / "camera.json").write_text(json.dumps(poses), encoding="utf-8")
    page.close()


def record(output, recordings, chrome, software, stride):
    flags = ["--disable-dev-shm-usage"]
    if software:
        flags.extend(["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
    with arena(output) as url, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome, args=flags)
        try:
            for case, packets in recordings.items():
                folder = output / case
                folder.mkdir(exist_ok=True)
                capture_frames(browser, url, packets, folder, stride)
        finally:
            browser.close()


def compose(output, summary, stride):
    """Stack unaltered canvas captures with telemetry outside the game image."""
    import os
    from pathlib import Path
    fonts = (os.environ.get("QFRONT_FONT"), "C:/Windows/Fonts/msyh.ttc",
             "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
             "/System/Library/Fonts/PingFang.ttc")
    family = next((f for f in fonts if f and Path(f).is_file()), None)
    if not family:
        raise FileNotFoundError("Set QFRONT_FONT to a Chinese TTF/TTC/OTF font")
    title, label, small = [ImageFont.truetype(family, x) for x in (29, 24, 19)]
    width, height = 672, 980
    movie = output / "qfront-pursuit.mp4"
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{width}x{height}", "-r", str(HZ // stride), "-i", "-", "-an",
           "-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(movie)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as pipe:
        for i, tick in enumerate(range(0, STEPS, stride)):
            frame = Image.new("RGB", (width, height), "#0d1320")
            draw = ImageDraw.Draw(frame)
            draw.text((16, 6), "QFRONT     /     第一人称追击", "#f6f8ff", font=title)
            draw.text((656, 14), f"{(tick+1)/HZ:.2f} s", "#ced8ea", font=label, anchor="rt")
            draw.rectangle((16, 56, 655, 59), "#29374b")
            draw.rectangle((16, 56, 16 + round(639 * tick / (STEPS - 1)), 59), "#b0b9da")
            for key, y, color, heading in (("around", 68, "#79e7e0", "A    绕过墙角"),
                                           ("breach", 490, "#ff947c", "B    赫破墙抄近路")):
                case = summary[key]
                sample = case["samples"][tick]
                arrived = tick >= case["arrival_tick"]
                dist = case["distance_at_arrival_m"] if arrived else sample["path_m"]
                right = f"到位  {(case['arrival_tick']+1)/HZ:.2f} s" if arrived else f"{dist:.1f} m"
                draw.text((16, y), heading, color, font=label)
                draw.text((655, y + 7), f"目标 HP {sample['target_hp']:.0f}     /     {right}",
                          color if arrived else "#f3f6fa", font=small, anchor="rt")
                with Image.open(output / key / f"{i:03d}.jpg") as image:
                    frame.paste(image.resize((640, 360), Image.Resampling.LANCZOS), (16, y + 42))
            draw.text((16, 914), "到位：距目标 ≤ 2.6 m，且准星重新对准无遮挡目标", "#f3f6fa", font=small)
            draw.text((16, 945), "固定靶  ·  受控回放  ·  中段慢放  ·  非实机帧率", "#a1b0c6", font=small)
            copies = 3 if 126 <= tick < 192 else 1
            if tick + stride >= STEPS:
                copies += HZ // stride
            pipe.stdin.write(frame.tobytes() * copies)
        pipe.stdin.close()
        if pipe.wait():
            raise RuntimeError("FFmpeg failed")
    return movie
