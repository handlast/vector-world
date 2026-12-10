"""Capture one real training-range cast from launch through first contact."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from playwright.sync_api import sync_playwright


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8799/")
    parser.add_argument("--out-dir", type=Path, default=Path("tmp/first-punch/m4-skill-cast"))
    parser.add_argument("--skill-key", default="1")
    parser.add_argument("--yaw", type=float, default=0.0)
    parser.add_argument("--pitch", type=float, default=0.0)
    parser.add_argument("--grayscale", action="store_true")
    parser.add_argument("--actor-preset")
    parser.add_argument("--erase-point", action="append", nargs=3, type=float)
    parser.add_argument("--erase-radius", type=float, default=10.0)
    parser.add_argument("--fixed-eye", nargs=3, type=float)
    parser.add_argument("--fixed-target", nargs=3, type=float)
    parser.add_argument("--fixed-settle-ms", type=int, default=900)
    args = parser.parse_args()
    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    video_dir = out_dir / ".video-source"
    video_dir.mkdir(exist_ok=True)
    errors = []
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                channel="msedge",
                headless=False,
                args=["--disable-frame-rate-limit", "--disable-gpu-vsync", "--window-position=40,40"],
            )
            context = browser.new_context(
                viewport={"width": 1280, "height": 720},
                device_scale_factor=1,
                record_video_dir=str(video_dir),
                record_video_size={"width": 1280, "height": 720},
            )
            page = context.new_page()
            page.on("pageerror", lambda error: errors.append(f"pageerror:{error}"))
            page.goto(args.url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_function("() => window.__ANIME_ARENA__?.ready === true", timeout=30000)
            page.evaluate("() => window.__ANIME_ARENA__.send({type:'switch_scene',scene_id:'skill_test_range'})")
            page.wait_for_function(
                "() => window.__ANIME_ARENA__.state?.scene_id === 'skill_test_range'",
                timeout=30000,
            )
            page.wait_for_function(
                "() => window.__ANIME_ARENA__.diagnostics.cameraMode === 'player'",
                timeout=10000,
            )
            if args.actor_preset:
                current_preset = page.evaluate(
                    """() => {
                      const api = window.__ANIME_ARENA__;
                      return api.state.actors.find((a) => a.id === api.diagnostics.playerActorId)?.preset;
                    }"""
                )
                if current_preset != args.actor_preset:
                    page.keyboard.press("g")
                    page.wait_for_function(
                        """(preset) => {
                          const api = window.__ANIME_ARENA__;
                          return api.state.actors.find((a) => a.id === api.diagnostics.playerActorId)?.preset === preset;
                        }""",
                        arg=args.actor_preset,
                        timeout=10000,
                    )
            hole_setup = None
            if args.erase_point is not None:
                hole_setup = page.evaluate(
                    """([points,radius]) => {
                      const api = window.__ANIME_ARENA__;
                      const actor = api.state.actors.find((item) => item.id === api.diagnostics.playerActorId);
                      api.send({type:'set_replay_dummy', active:true});
                      const accepted = api.send({type:'destroy_replay_facade', points, radius});
                      if (actor) api.send({type:'player_control', actor_id:actor.id, active:true});
                      return {points, radius, accepted};
                    }""",
                    [args.erase_point, args.erase_radius],
                )
                page.wait_for_timeout(100)
            page.evaluate("() => document.body.classList.add('cinema-clean')")
            if args.grayscale:
                page.evaluate("() => { document.documentElement.style.filter = 'grayscale(1)'; }")
            page.evaluate(
                """([yaw,pitch]) => {
                  const api = window.__ANIME_ARENA__;
                  api.setPlayerView(yaw, pitch);
                  const actor = api.state.actors.find((item) => item.id === api.diagnostics.playerActorId);
                  if (actor) api.send({type:'player_control', actor_id:actor.id, yaw, pitch, active:true});
                }""",
                [args.yaw, args.pitch],
            )
            page.wait_for_timeout(250)
            before = page.evaluate(
                """() => { const a=window.__ANIME_ARENA__; return {
                  targetLock:a.state.target_lock, actor:a.state.actors.find(x=>x.preset==='gojo_satoru'),
                  camera:a.diagnostics.cameraPosition,
                  targetBuildings:(a.state.buildings ?? []).filter(x => String(x.kind).startsWith('vector_block_')) }; }"""
            )
            page.screenshot(path=str(out_dir / "skill-before.png"))
            page.keyboard.press(args.skill_key)
            page.wait_for_function(
                "() => window.__ANIME_ARENA__.state.projectiles.length > 0",
                timeout=5000,
            )
            launch = page.evaluate(
                """() => { const a=window.__ANIME_ARENA__; return {
                  projectiles:a.state.projectiles, targetLock:a.state.target_lock,
                  camera:a.diagnostics.cameraPosition }; }"""
            )
            page.screenshot(path=str(out_dir / "skill-launch.png"))
            page.wait_for_function(
                "() => window.__ANIME_ARENA__.state.projectile_events.some(e => e.kind !== 'miss')",
                timeout=10000,
            )
            impact = page.evaluate(
                """() => { const a=window.__ANIME_ARENA__; return {
                  projectiles:a.state.projectiles, events:a.state.projectile_events,
                  targetLock:a.state.target_lock }; }"""
            )
            page.screenshot(path=str(out_dir / "skill-impact.png"))
            contact = next(
                (event.get("destruction_center") or event.get("contact") for event in impact["events"] if event.get("kind") != "miss"),
                None,
            )
            if contact:
                eye = args.fixed_eye or [contact[0] + 34.0, max(18.0, contact[1] + 16.0), contact[2] + 34.0]
                fixed_target = args.fixed_target or contact
                page.evaluate("() => window.__ANIME_ARENA__.setCameraMode('fixed')")
                page.wait_for_function("() => window.__ANIME_ARENA__.diagnostics.cameraMode === 'fixed'")
                page.evaluate(
                    "([eye,target]) => window.__ANIME_ARENA__.setFixedCameraPose(eye,target)",
                    [eye, fixed_target],
                )
                page.wait_for_timeout(130)
                page.screenshot(path=str(out_dir / "skill-fixed-after.png"))
                page.wait_for_timeout(max(0, args.fixed_settle_ms))
                page.screenshot(path=str(out_dir / "skill-fixed-settled.png"))
            final = page.evaluate(
                """() => { const a=window.__ANIME_ARENA__; return {
                  diagnostics:a.diagnostics, state:{scene:a.state.scene_id, tick:a.state.tick,
                  projectiles:a.state.projectiles, events:a.state.projectile_events} }; }"""
            )
            video = page.video
            context.close()
            if video:
                video.save_as(str(out_dir / "skill-cast.webm"))
            browser.close()
    finally:
        shutil.rmtree(video_dir, ignore_errors=True)
    payload = {
        "config": {
            "skill_key": args.skill_key, "yaw": args.yaw, "pitch": args.pitch,
            "grayscale": args.grayscale, "actor_preset": args.actor_preset,
            "erase_points": args.erase_point, "erase_radius": args.erase_radius,
            "fixed_eye": args.fixed_eye, "fixed_target": args.fixed_target,
            "fixed_settle_ms": args.fixed_settle_ms,
        },
        "errors": errors,
        "holeSetup": hole_setup,
        "before": before,
        "launch": launch,
        "impact": impact,
        "final": final,
    }
    (out_dir / "skill-cast.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({
        "outDir": str(out_dir),
        "errors": errors,
        "target": before.get("targetLock"),
        "holeSetup": hole_setup,
        "projectiles": len(launch.get("projectiles", [])),
        "events": impact.get("events", []),
    }, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
