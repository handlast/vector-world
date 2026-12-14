"""Controlled BvB camera fixtures. Never used by the game or the live browser smoke."""
from __future__ import annotations

import base64
import json
from pathlib import Path
import random
import sys
from time import perf_counter
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

import boss_ai
import scene_destruction
import skill_effects
from web_bridge import ArenaBridge

CASES = {"corner": 150, "pursuit": 222, "red": 208, "tilt": 330}
DT = 1 / 60
SCENE = "shibuya_scramble"
QFRONT = "shibuya2025-layout-v1:557eda346632"


def write_packet(out, state, packet, **sample):
    """Keep VEC1 bytes untouched, including sparse updates and inactive cells."""
    # The loadout catalogue is static, unrelated to camera decisions and large.
    state.pop("loadout_catalog", None)
    out.write(json.dumps(dict(sample, state=state, vec=base64.b64encode(packet).decode()),
                         separators=(",", ":"), allow_nan=False) + "\n")


def notch(game, part):
    # Same controlled support removal as engine/test_qfront_chase_route.py.
    # Do not fake a collapse by decorating the public snapshot with a flag.
    pos = game.rasterizer.positions
    ids = np.array([i for i in range(part["start"], part["stop"])
                    if game.world.entity.glyphs[i].part == "struct-bearing"])
    y = float(np.unique(np.round(pos[ids, 1], 2))[2])
    row = ids[np.abs(pos[ids, 1] - y) < .15]
    cut = row[pos[row, 2] > np.quantile(pos[row, 2], .23)]
    curve = skill_effects.SpatialCurve(((-40., y, -45.), (10., y, -45.)), (50.,), 50.)
    scene_destruction.shred_curve(game, curve, 1., strength=2., shape_hits=cut)
    if game._last_structural_collapse["collapse_mode"] != "tilt_topple":
        raise AssertionError("QFRONT did not actually enter tilt_topple")


def launch_red(bridge, owner):
    # Isolate camera response from AI choice/chant timing. Reuse the real
    # attack profile and run the flying projectile through terrain and actor.
    power, _, mode, radius, strength = boss_ai.SKILL_DAMAGE_PROFILE["reversal_red"]
    bridge.game.combat_feel.spawn_projectile(
        owner.identifier, owner.faction, "reversal_red", (-12.6, 1.65, -22.),
        (-12.6, 1.65, -32.), power=power, dest_mode=mode, dest_radius=radius,
        strength=strength, fps_metric_height=bridge._metric_height(),
    )


def record_case(out, name, frames):
    random.seed(324)
    np.random.seed(324)
    bridge = ArenaBridge(SCENE, materials1024=True)
    try:
        game = bridge.game
        a, b = (bridge._duelist(k) for k in ("gojo_satoru", "ryomen_sukuna"))
        a.base_y = b.base_y = 0.
        part = next(p for p in bridge.public_state()["survey_battle"]["parts"] if p["part_id"] == QFRONT)
        seen = set()
        primary = None
        lane = ((-12.6, -22.), (-12.6, -33.5))
        for tick in range(frames):
            # Synthetic footpaths, real survey geometry. No controller flags
            # are cleared/re-written on public_state() to force a camera.
            stamps = []
            if name == "corner":
                dz = 16 * min(1., tick / 120)
                a.anchor, b.anchor = (3.5, -38. + dz), (3.5, -46. + dz)
            elif name == "pursuit":
                # 20 m separation burst, hold, then run back into the exchange.
                shift = min(1., max(0., (tick - 45) / 18), max(0., (147 - tick) / 36))
                a.anchor, b.anchor = (-4., 0.), (4. + 20 * shift, 0.)
                if tick == 45:
                    stamps.append("breakaway")
                if tick == 147:
                    stamps.append("pair_back")
            elif name == "tilt":
                a.anchor, b.anchor = (-17., -21.), (-9., -21.)
            elif name == "red":
                a.anchor = lane[0]
                if tick == 0:
                    b.anchor = (-12.6, -32.)
                if "lane_open" in seen and "crossed" not in seen:
                    # Move the actor out only as far as actual collision allows.
                    end = (-12.6, min(-25.4, b.anchor[1] + 20 * DT))
                    b.anchor, _ = bridge._player_sweep(b).resolve(b.anchor, end)
                    if b.anchor[1] >= -25.401:
                        stamps.append("crossed")
            before = perf_counter()
            if tick == 60 and name == "red":
                launch_red(bridge, a)
                stamps.append("red_launch")
            if tick == 60 and name == "tilt":
                notch(game, part)
                # Settled bodies leave the active-chunk list; retain the body,
                # not a transient list index, to observe actual landing.
                primary = max((block for chunk in game.debris_chunks for block in chunk.blocks
                               if block.collapse_mode == "tilt_topple"), key=lambda block: block.mass)
                stamps.append("tilt_topple")
            bridge.advance(DT)
            advanced = perf_counter()
            packet = bridge.vector_frame(include_actors=False)
            state = bridge.public_state()
            serialized = perf_counter()
            if name == "red":
                for e in state["projectile_events"]:
                    if e["kind"] in seen or e["skill"] != "reversal_red" or e["owner_id"] != a.identifier:
                        continue
                    if e["kind"] == "red_pierce" and e["target_kind"] == "terrain":
                        stamps.append("red_pierce")
                    if e["kind"] == "red_impact" and e.get("target_id") == b.identifier:
                        stamps.append("red_impact")
                fraction = bridge._player_sweep(a)._vector_limit(*lane)
                if tick == 0 and fraction == 1.:
                    raise AssertionError("Red fixture started with an open wall")
                if fraction == 1. and "lane_open" not in seen:
                    if not game._destruction_claimed[part["start"]:part["stop"]].any():
                        raise AssertionError("Lane opened without damaging the surveyed QFRONT building")
                    stamps.append("lane_open")
                if fraction < 1. and "lane_open" in seen and "rubble_cover" not in seen:
                    stamps.append("rubble_cover")
            if primary is not None and primary.settled and "settled" not in seen:
                stamps.append("settled")
            seen.update(stamps)
            write_packet(out, state, packet, case=name, t=tick * DT, dt=DT, events=stamps,
                         simMs=(advanced - before) * 1000, wireMs=(serialized - advanced) * 1000)
        if name == "red" and (not {"red_pierce", "red_impact", "lane_open", "crossed", "rubble_cover"} <= seen
                              or b.hp >= b.max_hp):
            raise AssertionError(f"No verified QFRONT breach, actor hit and passage: {seen}, hp={b.hp}")
        if name == "tilt" and "settled" not in seen:
            raise AssertionError("The tilted QFRONT section never settled")
    finally:
        bridge.close()


def record_replays(path):
    # Replace only AI decisions with the scripted paths. Normal simulation,
    # projectile contacts, structural solver, debris and VEC1 remain enabled.
    def scripted(game, dt):
        return game.combat_feel.step_projectiles(game, dt)

    with path.open("w", encoding="utf-8") as out, patch.object(boss_ai, "step_all", scripted):
        for name, frames in CASES.items():
            record_case(out, name, frames)
