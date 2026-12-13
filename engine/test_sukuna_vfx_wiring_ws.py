"""End-to-end /ws?vector=1 packet capture tests for Sukuna VFX backend wiring."""
import json
import math
import unittest
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient

import boss_ai
import combat_feel
import domain_engine as de
import scene_destruction as sd
import web_bridge


def _recv_ws_state(ws, *, max_reads=20):
    """Read next JSON state snapshot from /ws?vector=1, counting any VEC1 binary packets."""
    vec_packets = 0
    for _ in range(max_reads):
        msg = ws.receive()
        if msg.get("bytes") is not None:
            if len(msg["bytes"]) >= 4 and msg["bytes"][:4] == b"VEC1":
                vec_packets += 1
            continue
        text = msg.get("text")
        if not text:
            continue
        data = json.loads(text)
        if data.get("type") in ("ack", "error"):
            continue
        return data, vec_packets
    raise AssertionError("No JSON state frame received from /ws?vector=1")


def _send_and_ack(ws, payload, *, max_reads=40):
    """Send a WS command and drain messages until its ack arrives."""
    ws.send_json(payload)
    for _ in range(max_reads):
        msg = ws.receive()
        if msg.get("bytes") is not None:
            continue
        text = msg.get("text")
        if not text:
            continue
        data = json.loads(text)
        if data.get("type") == "ack":
            if not data.get("ok"):
                raise AssertionError(f"WS command rejected: {data}")
            return data
        if data.get("type") == "error":
            raise AssertionError(f"WS command error: {data}")
    raise AssertionError(f"No ack received for WS payload: {payload}")


class SukunaVfxWiringWsTests(unittest.TestCase):
    def test_1_dismantle_miss_wall_and_actor_hit_ws(self):
        """解/蓄力解：打空无血痕、打墙仅墙面切痕、命中角色带部位/表面坐标/法线。"""
        bridge_holder = {}
        class FixedStepBridge(web_bridge.ArenaBridge):
            def advance(self, dt):
                # Keep the segment endpoints reproducible. The collision probe
                # has a radius, while the cut geometry uses a center ray.
                return super().advance(1.0 / 60.0)

        def make_bridge(*args, **kwargs):
            b = FixedStepBridge("shinjuku_ruins")
            b.game.time_scale = 1.0
            for a in b.game.roster.actors.values():
                a.ai_cooldown = 900.0
                a._player_controlled = True
                a._last_player_input_at = 10000.0
            bridge_holder["b"] = b
            return b

        client = TestClient(web_bridge.app)
        with patch.object(web_bridge, "ArenaBridge", side_effect=make_bridge):
            with client.websocket_connect("/ws?vector=1") as ws:
                _recv_ws_state(ws)
                b = bridge_holder["b"]
                with b._state_lock:
                    sukuna = b._duelist("ryomen_sukuna")
                    gojo = b._duelist("gojo_satoru")
                    gojo.anchor = (80.0, 80.0)
                    gojo.base_y = 0.0

                    # 1a. 打空 (aim straight up into open sky)
                    sukuna.anchor = (0.0, 0.0)
                    sukuna.base_y = 0.0
                cmd = {
                    "type": "slash_charge", "actor_id": sukuna.identifier,
                    "skill": "dismantle", "view": "first_person", "yaw": 0.0, "pitch": 1.2,
                }
                _send_and_ack(ws, dict(cmd, phase="start"))
                _send_and_ack(ws, dict(cmd, phase="release"))
                miss_ev = None
                for _ in range(45):
                    snap, _ = _recv_ws_state(ws)
                    misses = [e for e in snap["projectile_events"] if e["skill"] == "dismantle" and e["kind"] == "miss"]
                    if misses:
                        miss_ev = misses[-1]
                        break
                self.assertIsNotNone(miss_ev, "Expected dismantle miss receipt on /ws?vector=1")
                self.assertEqual([e for e in snap["skill_contacts"] if e["kind"] == "actor_hit"], [])
                self.assertEqual(snap["surface_cuts"], [])

                with b._state_lock:
                    b.game.elapsed += 5.0
                    # 1b. 打墙 (aim at Shinjuku building wall at (-68, 18))
                    roof, _ = next((c, ids) for c, ids in b._building_geometry if (c.x, c.z) == (-68.0, 18.0))
                    sukuna.anchor = (roof.x + roof.half_width + 8.0, roof.z)
                    sukuna.base_y = 0.0
                wall_cmd = {
                    "type": "slash_charge", "actor_id": sukuna.identifier,
                    "skill": "dismantle", "view": "first_person", "yaw": math.pi / 2, "pitch": 0.0,
                }
                _send_and_ack(ws, dict(wall_cmd, phase="start"))
                with b._state_lock:
                    b.game.elapsed += 0.65  # charged dismantle
                release = _send_and_ack(ws, dict(wall_cmd, phase="release"))
                wall_pe = None
                wall_cut = None
                for _ in range(45):
                    snap, _ = _recv_ws_state(ws)
                    # Different lanes can hit solid cover before a drawable face.
                    marks = {mark["id"]: mark for mark in snap["surface_cuts"]}
                    for event in snap["projectile_events"]:
                        if (event["id"] in release["projectile_ids"] and event["skill"] == "dismantle"
                                and event["kind"] == "surface_cut"):
                            wall_pe = event
                            wall_cut = marks.get(event["seq"])
                            if wall_cut:
                                break
                    if wall_cut:
                        break
                self.assertIsNotNone(wall_pe, "Expected dismantle wall surface_cut receipt")
                self.assertIsNotNone(wall_cut, "Expected wall surface_cut geometry")
                self.assertEqual([e for e in snap["skill_contacts"] if e["kind"] == "actor_hit"], [])

                with b._state_lock:
                    b.game.elapsed += 5.0
                    # 1c. 命中角色 (clear line of sight to Gojo)
                    sukuna.anchor = (0.0, 0.0)
                    sukuna.base_y = 0.0
                    gojo.anchor = (0.0, -12.0)
                    gojo.base_y = 0.0
                    gojo.infinity_active = False
                actor_cmd = {
                    "type": "slash_charge", "actor_id": sukuna.identifier,
                    "skill": "dismantle", "view": "first_person", "yaw": 0.0, "pitch": 0.0,
                }
                _send_and_ack(ws, dict(actor_cmd, phase="start"))
                _send_and_ack(ws, dict(actor_cmd, phase="release"))
                actor_contact = None
                actor_pe = None
                for _ in range(45):
                    snap, _ = _recv_ws_state(ws)
                    hits = [e for e in snap["skill_contacts"] if e["skill"] == "dismantle" and e["kind"] == "actor_hit"]
                    if hits:
                        actor_contact = hits[-1]
                        pes = [e for e in snap["projectile_events"] if e["skill"] == "dismantle" and e["kind"] == "actor"]
                        actor_pe = pes[-1] if pes else None
                        break
                self.assertIsNotNone(actor_contact, "Expected dismantle actor_hit receipt")
                self.assertIsNotNone(actor_pe, "Expected dismantle projectile_events actor receipt")
                self.assertIn("body_part", actor_contact)
                self.assertIn("body_uv", actor_contact)
                self.assertIn("body_normal", actor_contact)
                self.assertIn("point", actor_contact)

    def test_2_rooftop_spiderweb_two_beats_and_no_false_debris_ws(self):
        """屋顶蜘蛛之丝：0.30 秒前仅切线，0.30 秒后爆发回执共享 cast_id，真实屋顶高度，无断开不发飞散碎块。"""
        bridge_holder = {}
        orig_cls = web_bridge.ArenaBridge

        def make_bridge(*args, **kwargs):
            b = orig_cls("shinjuku_ruins")
            b.game.time_scale = 1.0
            for a in b.game.roster.actors.values():
                a.ai_cooldown = 900.0
                a._player_controlled = True
                a._last_player_input_at = 10000.0
            bridge_holder["b"] = b
            return b

        client = TestClient(web_bridge.app)
        with patch.object(web_bridge, "ArenaBridge", side_effect=make_bridge):
            with client.websocket_connect("/ws?vector=1") as ws:
                _recv_ws_state(ws)
                b = bridge_holder["b"]
                with b._state_lock:
                    sukuna = b._duelist("ryomen_sukuna")
                    gojo = b._duelist("gojo_satoru")
                    gojo.anchor = (62.0, 56.0)

                    roof, _ = next((c, ids) for c, ids in b._building_geometry if (c.x, c.z) == (-68.0, 18.0))
                    sukuna.anchor = (roof.x - 1.8, roof.z)
                    sukuna.base_y = b.game.collision.support_height(roof.x - 1.8, roof.height + 4.0, roof.z)

                cmd = {
                    "type": "slash_charge", "actor_id": sukuna.identifier,
                    "skill": "cleave", "view": "first_person", "yaw": -math.pi / 2, "pitch": -0.94,
                }
                _send_and_ack(ws, dict(cmd, phase="start"))
                with b._state_lock:
                    b.game.elapsed += 1.2
                _send_and_ack(ws, dict(cmd, phase="release"))

                # Beat 1 (< 0.30s): spiderweb imprint only, no burst yet
                snap1, _ = _recv_ws_state(ws)
                webs = [e for e in snap1["skill_contacts"] if e["kind"] == "spiderweb"]
                bursts_early = [e for e in snap1["skill_contacts"] if e["kind"] == "spiderweb_burst"]
                self.assertEqual(len(webs), 1)
                self.assertEqual(len(bursts_early), 0)
                web = webs[0]
                self.assertTrue(web.get("cast_id"))
                self.assertEqual(web["burst_delay"], 0.3)
                self.assertGreater(web["point"][1], roof.height)
                with b._state_lock:
                    self.assertFalse(b.game.debris_chunks)

                # Advance >= 0.30s through WS stream until Beat 2 arrives
                burst = None
                vec_total = 0
                for _ in range(120):
                    snap, vp = _recv_ws_state(ws)
                    vec_total += vp
                    bs = [e for e in snap["skill_contacts"] if e["kind"] == "spiderweb_burst"]
                    if bs:
                        burst = bs[-1]
                        break
                self.assertIsNotNone(burst, "Expected spiderweb_burst after 0.30s")
                self.assertEqual(burst["cast_id"], web["cast_id"])
                self.assertEqual(burst["web_seq"], web["seq"])
                self.assertGreaterEqual(burst["at"], burst["scheduled_at"])
                self.assertGreater(burst["fractured_cells"], 0)
                self.assertEqual(burst["detached_count"], burst["fractured_cells"])
                self.assertTrue(burst["debris_burst"])
                with b._state_lock:
                    self.assertTrue(b.game.debris_chunks)

                # Contrast on flat ground: shallow trench only, zero detached blocks -> debris_burst=False, no debris_chunks
                with b._state_lock:
                    b.game.debris_chunks.clear()
                    b.game.elapsed += 5.0
                    sukuna.anchor = (0.0, 0.0)
                    sukuna.base_y = 0.0
                g_cmd = {
                    "type": "slash_charge", "actor_id": sukuna.identifier,
                    "skill": "cleave", "view": "first_person", "yaw": -math.pi / 2, "pitch": 0.0,
                }
                _send_and_ack(ws, dict(g_cmd, phase="start"))
                with b._state_lock:
                    b.game.elapsed += 1.2
                _send_and_ack(ws, dict(g_cmd, phase="release"))
                g_burst = None
                for _ in range(120):
                    snap, _ = _recv_ws_state(ws)
                    bs = [e for e in snap["skill_contacts"] if e["kind"] == "spiderweb_burst"]
                    if len(bs) >= 2:
                        g_burst = bs[-1]
                        break
                self.assertIsNotNone(g_burst)
                self.assertEqual(g_burst["fractured_cells"], 0)
                self.assertEqual(g_burst["detached_count"], 0)
                self.assertFalse(g_burst["debris_burst"])
                self.assertGreater(g_burst["deformed_cells"], 0)
                with b._state_lock:
                    self.assertFalse(b.game.debris_chunks)

    def test_3_world_slash_cover_and_shrine_clash_reconnect_ws(self):
        """空间斩真实掩体切痕 + 伏魔御厨子相抵区排除/每脉冲每连接发一次/切图与重连不重播。"""
        bridge_holder = {}
        orig_cls = web_bridge.ArenaBridge

        def make_bridge(*args, **kwargs):
            b = orig_cls("shinjuku_ruins")
            b.game.time_scale = 1.0
            for a in b.game.roster.actors.values():
                a.ai_cooldown = 900.0
                a._player_controlled = True
                a._last_player_input_at = 10000.0
            bridge_holder["b"] = b
            return b

        client = TestClient(web_bridge.app)
        with patch.object(web_bridge, "ArenaBridge", side_effect=make_bridge):
            with client.websocket_connect("/ws?vector=1") as ws:
                _recv_ws_state(ws)
                b = bridge_holder["b"]
                sukuna = b._duelist("ryomen_sukuna")
                gojo = b._duelist("gojo_satoru")

                # 3a. 空间斩实撞建筑掩体
                roof, _ = next((c, ids) for c, ids in b._building_geometry if (c.x, c.z) == (-68.0, 18.0))
                origin = (roof.x + roof.half_width + 10.0, 4.0, roof.z)
                aim = (roof.x - roof.half_width - 10.0, 4.0, roof.z)
                with b._state_lock:
                    shot = b.game.combat_feel.spawn_projectile(
                        sukuna.identifier, sukuna.faction, "world_cutting_slash",
                        origin, aim, power=145.0, dest_mode="erase", dest_radius=12.0, strength=1.85,
                    )
                    b.game.combat_feel.observe_world_slash(
                        b.game, "cast", owner=sukuna.identifier, shot=shot.identifier,
                        origin=origin, aim=aim,
                    )
                ws_cover = None
                for _ in range(30):
                    snap, _ = _recv_ws_state(ws)
                    cuts = [e for e in snap["projectile_events"]
                            if e["skill"] == "world_cutting_slash" and e["kind"] == "surface_cut"]
                    if cuts:
                        ws_cover = cuts[-1]
                        break
                self.assertIsNotNone(ws_cover, "Expected world_cutting_slash real cover surface_cut receipt")
                self.assertTrue(any(e["kind"] == "cast" for e in snap["world_slash_events"]))

                # 3b. 伏魔御厨子 + 无量空处相抵：相抵区不出采样，预算<=12/<=8，同脉冲每连接只发一次
                with b._state_lock:
                    sukuna.anchor, sukuna.base_y = (-4.0, 0.0), 0.0
                    gojo.anchor, gojo.base_y = (14.0, 0.0), 0.0
                    b.game.domain_manager.expand(b.game, sukuna, de.BUILTIN_DOMAINS["malevolent_shrine"])
                    void_dom = b.game.domain_manager.expand(b.game, gojo, de.BUILTIN_DOMAINS["unlimited_void"])
                pulse_frames = {}
                pulse_seg_sends = {}
                for _ in range(60):
                    snap, _ = _recv_ws_state(ws)
                    for d in snap["domains"]:
                        if d["id"] != "malevolent_shrine":
                            continue
                        ec = d.get("environment_cut")
                        if not ec:
                            continue
                        p = int(ec["pulse"])
                        pulse_frames[p] = pulse_frames.get(p, 0) + 1
                        segs = ec.get("segments") or []
                        dusts = ec.get("dust_samples") or []
                        self.assertLessEqual(len(segs), 12)
                        self.assertLessEqual(len(dusts), 8)
                        for pt in dusts:
                            self.assertGreater(math.dist(pt, void_dom.center), void_dom.spec.radius - 1e-3)
                        if segs or dusts:
                            pulse_seg_sends[p] = pulse_seg_sends.get(p, 0) + 1
                    if pulse_frames.get(1, 0) >= 3:
                        break
                self.assertGreaterEqual(pulse_frames.get(1, 0), 2)
                self.assertLessEqual(pulse_seg_sends.get(1, 0), 1)

                # 3c. 切图不重播旧斩击
                _send_and_ack(ws, {"type": "switch_scene", "scene_id": "tokyo_10km"})
                post_switch = None
                for _ in range(25):
                    snap, _ = _recv_ws_state(ws)
                    if snap.get("scene_id") == "tokyo_10km":
                        post_switch = snap
                        break
                self.assertIsNotNone(post_switch)
                self.assertEqual(post_switch["domains"], [])

        # 3d. 重连不重播旧斩击
        with client.websocket_connect("/ws?vector=1") as ws2:
            snap2, _ = _recv_ws_state(ws2)
            self.assertEqual(snap2["domains"], [])

    def test_4_ordinary_fuga_vs_domain_furnace_and_3point_ws(self):
        """普通灶·开与联动灶·开严格分离 + 东京10km 199m/250m/301m 三点验证（角色伤害与楼体破坏分开核验）。"""
        bridge_holder = {}
        orig_cls = web_bridge.ArenaBridge

        def make_bridge(*args, **kwargs):
            b = orig_cls("tokyo_10km")
            b.game.time_scale = 1.0
            bridge_holder["b"] = b
            return b

        client = TestClient(web_bridge.app)
        with patch.object(web_bridge, "ArenaBridge", side_effect=make_bridge):
            with client.websocket_connect("/ws?vector=1") as ws:
                _recv_ws_state(ws)
                b = bridge_holder["b"]
                g = b.game
                with b._state_lock:
                    sd._ensure_state(g)
                    sukuna = b._duelist("ryomen_sukuna")
                    gojo = b._duelist("gojo_satoru")
                    for a in (sukuna, gojo):
                        a.ai_cooldown = 900.0
                        a._player_controlled = True
                        a._last_player_input_at = 10000.0

                    # 4a. 普通灶·开（无御厨子联动）：仅 projectile_events.fuga_impact，零 domain_events.furnace_*
                    sukuna.anchor, sukuna.base_y = (0.0, -4.0), 0.0
                    gojo.anchor, gojo.base_y = (18.0, -4.0), 0.0
                    gojo.infinity_active = False
                    gojo.hp = gojo.max_hp = 1000.0
                    g.combat_feel.spawn_projectile(
                        sukuna.identifier, sukuna.faction, "fuga_flame",
                        (0.0, 2.0, -4.0), (18.0, 2.0, -4.0),
                        power=82.0, dest_mode="blast", dest_radius=8.2, strength=1.55,
                    )
                fuga_ev = None
                for _ in range(35):
                    snap, _ = _recv_ws_state(ws)
                    fugas = [e for e in snap["projectile_events"] if e["skill"] == "fuga_flame" and e["kind"] == "fuga_impact"]
                    if fugas:
                        fuga_ev = fugas[-1]
                        break
                self.assertIsNotNone(fuga_ev, "Expected ordinary fuga_flame fuga_impact receipt")
                self.assertEqual(fuga_ev["radius"], 8.2)
                self.assertEqual(fuga_ev["target_kind"], "actor")
                self.assertEqual([e for e in snap["domain_events"] if e["kind"].startswith("furnace_")], [])

                # 4b. 御厨子联动灶·开 + 199m / 250m / 301m 三点验证
                # Add 3 stationary hostile probes at 199m, 250m, 301m from (0, -4)
                import copy
                def make_probe(ident, x):
                    pr = copy.copy(gojo)
                    pr.identifier = ident
                    pr.preset = "probe_target"
                    pr.anchor = (x, -4.0)
                    pr.base_y = 0.0
                    pr.hp = pr.max_hp = 1000.0
                    pr.ai_telegraph = 0.0
                    pr.ai_cooldown = 900.0
                    pr._player_controlled = True
                    pr.knockback_vel = [0.0, 0.0]
                    return pr

                with b._state_lock:
                    # Keep the caster stationary until the server binds the field
                    # center. An AI step before the WS command moves the origin.
                    sukuna._player_controlled = True
                    sukuna.anchor = (0.0, -4.0)
                    sukuna.knockback_vel = [0.0, 0.0]
                    sukuna.ai_cooldown = 0.0
                    gojo.anchor, gojo.base_y = (15.0, -4.0), 0.0
                    gojo.hp = gojo.max_hp = 1000.0
                    gojo.ai_telegraph = 5.0

                    p199 = make_probe("probe_199m", 199.0)
                    p250 = make_probe("probe_250m", 250.0)
                    p301 = make_probe("probe_301m", 301.0)
                    for p in (p199, p250, p301):
                        g.roster.actors[p.identifier] = p

                _send_and_ack(ws, {"type": "cast_skill", "skill": "malevolent_shrine"})
                for _ in range(10):
                    snap, _ = _recv_ws_state(ws)
                    if any(d["id"] == "malevolent_shrine" for d in snap["domains"]):
                        break
                with b._state_lock:
                    dom = g.domain_manager.active[sukuna.identifier]
                    for probe, expected in ((p199, 199.), (p250, 250.), (p301, 301.)):
                        self.assertAlmostEqual(math.dist(probe.anchor, dom.center[::2]), expected)
                    dom.dust_fuel = 100.0
                    sukuna._player_controlled = False
                    sukuna.ai_cooldown = 0.0
                    gojo.ai_telegraph = 5.0

                # Wait for furnace_charge and furnace_release via /ws?vector=1
                charge_ev = None
                release_ev = None
                for _ in range(160):
                    snap, _ = _recv_ws_state(ws)
                    for e in snap["domain_events"]:
                        if e["kind"] == "furnace_charge":
                            charge_ev = e
                        elif e["kind"] == "furnace_release":
                            release_ev = e
                    if release_ev is not None:
                        break
                self.assertIsNotNone(charge_ev, "Expected furnace_charge on /ws?vector=1")
                self.assertIsNotNone(release_ev, "Expected furnace_release on /ws?vector=1")
                self.assertEqual(charge_ev["cast_id"], release_ev["cast_id"])
                for key in ("radius", "terrain_radius", "terrain_shape", "terrain_speed",
                            "shockwave_distance", "shockwave_speed", "ground_y"):
                    self.assertEqual(charge_ev[key], release_ev[key], f"Mismatch on {key}")
                self.assertEqual(release_ev["radius"], 200.0)
                self.assertEqual(release_ev["terrain_radius"], 200.0)
                self.assertEqual(release_ev["terrain_shape"], "cylinder")
                self.assertEqual(release_ev["terrain_speed"], 55.0)
                self.assertEqual(release_ev["shockwave_distance"], 100.0)
                self.assertEqual(release_ev["shockwave_speed"], 80.0)
                self.assertGreater(release_ev["fuel_used"], 0.0)

                # Hold bridge state lock so the background WS loop cannot race with
                # deterministic Numba/NumPy ticks during 3-point shockwave verification.
                with b._state_lock:
                    # Immediately at release, 250m & 301m actors are untouched
                    self.assertEqual(p250.hp, 1000.0)
                    self.assertEqual(p301.hp, 1000.0)

                    # Step simulation via deterministic ticks to 3.8s (before 250m arrival at 4.261s)
                    for _ in range(38):
                        g.elapsed += 0.1
                        g.domain_manager.update(g, 0.1)
                        sd.update(g, 0.1)
                    self.assertLess(p199.hp, 1000.0, "199m actor must be hit by core wave")
                    self.assertEqual(p250.hp, 1000.0, "250m actor must wait for shockwave arrival")
                    self.assertEqual(p301.hp, 1000.0)

                    # Advance to 4.5s (past 250m arrival) then to 6.0s (past 300m end)
                    for _ in range(7):
                        g.elapsed += 0.1
                        g.domain_manager.update(g, 0.1)
                        sd.update(g, 0.1)
                    hp250_after = p250.hp
                    self.assertLess(hp250_after, 1000.0, "250m actor must take shockwave damage")
                    for _ in range(15):
                        g.elapsed += 0.1
                        g.domain_manager.update(g, 0.1)
                        sd.update(g, 0.1)
                    self.assertEqual(p250.hp, hp250_after, "250m actor must take damage only once")
                    self.assertEqual(p301.hp, 1000.0, "301m actor must remain untouched")

                    # Building destruction check separated from actor damage
                    n = b._vector_env_count
                    pos = g.rasterizer.positions[:n]
                    cx, _, cz = dom.center
                    horiz = np.hypot(pos[:, 0] - cx, pos[:, 2] - cz)
                    claimed = g._destruction_claimed[:n]
                    destr = g._destructible_env_mask[:n]
                    near_199 = (horiz >= 185.0) & (horiz <= 200.0) & destr
                    band_250 = (horiz >= 235.0) & (horiz <= 265.0) & destr
                    band_301 = (horiz >= 300.5) & (horiz <= 330.0) & destr
                    self.assertGreater(int((claimed & near_199).sum()), 0, "199m building band must be hit")
                    self.assertEqual(int((claimed & band_250).sum()), 0, "250m outer band must NOT be demolished")
                    self.assertEqual(int((claimed & band_301).sum()), 0, "301m outside band must NOT be demolished")


if __name__ == "__main__":
    unittest.main()
