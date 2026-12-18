import math
import unittest
from dataclasses import replace
from unittest.mock import patch

from fastapi.testclient import TestClient

import domain_engine as de
import web_bridge
from shrine_vector_field import (
    AcceptedCut,
    cut_visual_sample,
    dust_visual_sample,
    segment_clear_of_excluded,
    segment_intersects_sphere,
)
from test_domain_geometry import SHRINE, VOID, actor, world
from web_bridge import ArenaBridge


class DomainFxBackendTests(unittest.TestCase):
    def test_cut_visual_sample_filters_degenerate_caps_at_12_and_keeps_reliable_metadata(self):
        cuts = [
            AcceptedCut(a=None, b=(1.0, 2.0, 3.0)),
            AcceptedCut(a=(1.0, 2.0, 3.0), b=None),
            AcceptedCut(a=(1.0, 2.0, 3.0), b=(1.0, 2.0, 3.0)),
            AcceptedCut(a=(0.0, 1.0, 0.0), b=(1.0, 2.0, 0.0), normal=(0.0, 0.0, 0.0), material=""),
        ]
        for i in range(18):
            cuts.append(
                AcceptedCut(
                    a=(float(i), 1.0, 0.0),
                    b=(float(i) + 1.5, 2.5, 0.5),
                    normal=(0.0, 2.0, 0.0),
                    material="concrete",
                )
            )
        sampled = cut_visual_sample(cuts)
        self.assertEqual(len(sampled), 12)
        self.assertNotIn("normal", sampled[0])
        self.assertNotIn("material", sampled[0])
        for seg in sampled[1:]:
            self.assertNotEqual(seg["a"], seg["b"])
            self.assertEqual(seg["normal"], [0.0, 1.0, 0.0])
            self.assertEqual(seg["material"], "concrete")
        self.assertEqual(cut_visual_sample([]), [])

    def test_segment_crossing_excluded_sphere_dropped_while_outside_kept_and_damage_unchanged(self):
        # Exact repro: excluded sphere center (0, 0, 0), radius 26;
        # segment (-27, 0, 0) -> (27, 0, 0) has valid endpoints outside r=26 but midpoint passes through center.
        excluded = [((0.0, 0.0, 0.0), 26.0 ** 2)]
        self.assertTrue(segment_intersects_sphere((-27.0, 0.0, 0.0), (27.0, 0.0, 0.0), (0.0, 0.0, 0.0), 26.0 ** 2))
        self.assertFalse(segment_clear_of_excluded((-27.0, 0.0, 0.0), (27.0, 0.0, 0.0), excluded))
        # Tangent segment at x=26 also intersects closed sphere
        self.assertFalse(segment_clear_of_excluded((26.0, -5.0, 0.0), (26.0, 5.0, 0.0), excluded))
        # Completely outside segment is clear
        self.assertTrue(segment_clear_of_excluded((30.0, 0.0, 0.0), (35.0, 2.0, 0.0), excluded))

        cuts = [
            AcceptedCut(a=(-27.0, 0.0, 0.0), b=(27.0, 0.0, 0.0), material="concrete"),
            AcceptedCut(a=(26.0, -5.0, 0.0), b=(26.0, 5.0, 0.0), material="steel"),
            AcceptedCut(a=(30.0, 0.0, 0.0), b=(35.0, 2.0, 0.0), material="concrete"),
            AcceptedCut(a=(-32.0, 1.0, 5.0), b=(-28.0, 3.0, 8.0), material="glass"),
        ]
        sampled = cut_visual_sample(cuts, excluded=excluded)
        self.assertEqual(len(sampled), 2)
        self.assertEqual(sampled[0]["a"], [30.0, 0.0, 0.0])
        self.assertEqual(sampled[0]["b"], [35.0, 2.0, 0.0])
        self.assertEqual(sampled[1]["a"], [-32.0, 1.0, 5.0])
        self.assertEqual(sampled[1]["b"], [-28.0, 3.0, 8.0])

        # Verify visual segment filtering never alters real Shrine combat damage during a clash.
        s = actor("sukuna", "b", 0.0, skill=SHRINE.domain_id)
        g_act = actor("gojo", "a", 5.0, skill=VOID.domain_id)
        bystander = actor("victim", "a", 34.0)  # outside Void (r=26), inside Shrine (r=42)
        g = world(s, g_act, bystander)
        dm = de.DomainManager()
        shrine_dom = dm.expand(g, s, replace(SHRINE, radius=42.0))
        void_dom = dm.expand(g, g_act, replace(VOID, radius=26.0))
        self.assertIsNotNone(shrine_dom)
        self.assertIsNotNone(void_dom)
        hp_before = bystander.hp
        dm.update(g, 0.65)
        self.assertLess(bystander.hp, hp_before)

    def test_shrine_segments_and_dust_samples_real_cuts_only_and_exclude_clashed_zones(self):
        bridge = ArenaBridge("shibuya_open")
        self.addCleanup(bridge.close)
        game = bridge.game
        sukuna = bridge._duelist("ryomen_sukuna")
        gojo = bridge._duelist("gojo_satoru")
        sukuna.anchor = (36.0, 0.0)
        sukuna.base_y = 0.0
        gojo.anchor = (42.0, 0.0)
        gojo.base_y = 0.0

        dom = game.domain_manager.expand(game, sukuna, de.BUILTIN_DOMAINS["malevolent_shrine"])
        self.assertIsNotNone(dom)
        game.domain_manager.update(game, 0.65)
        cut = dom.last_environment_cut
        self.assertIsNotNone(cut)
        self.assertIn("contacts", cut)
        self.assertIn("segments", cut)
        self.assertIn("dust_samples", cut)
        segs = cut["segments"]
        self.assertGreater(len(segs), 0)
        self.assertLessEqual(len(segs), 12)
        for seg in segs:
            self.assertNotEqual(seg["a"], seg["b"])
            self.assertLessEqual(math.dist(seg["a"], dom.center), dom.spec.radius + 1e-3)
            self.assertLessEqual(math.dist(seg["b"], dom.center), dom.spec.radius + 1e-3)
        dust = cut["dust_samples"]
        self.assertLessEqual(len(dust), 8)
        if cut["pulverized"] > 0:
            self.assertGreater(len(dust), 0)
            for pt in dust:
                self.assertEqual(len(pt), 3)
                self.assertLessEqual(math.dist(pt, dom.center), dom.spec.radius + 1e-3)
        else:
            self.assertEqual(dust, [])

        # Clashed zone: expand Unlimited Void overlapping Shrine; no segment may cross Void sphere.
        void_dom = game.domain_manager.expand(game, gojo, de.BUILTIN_DOMAINS["unlimited_void"])
        self.assertIsNotNone(void_dom)
        game.domain_manager.update(game, 0.65)
        clash_cut = dom.last_environment_cut
        self.assertIsNotNone(clash_cut)
        excluded = [(void_dom.center, (void_dom.spec.radius - 1e-3) ** 2)]
        for seg in clash_cut["segments"]:
            self.assertLessEqual(math.dist(seg["a"], dom.center), dom.spec.radius + 1e-3)
            self.assertLessEqual(math.dist(seg["b"], dom.center), dom.spec.radius + 1e-3)
            self.assertTrue(segment_clear_of_excluded(seg["a"], seg["b"], excluded))
        for pt in clash_cut["dust_samples"]:
            self.assertGreater(math.dist(pt, void_dom.center), void_dom.spec.radius - 1e-3)

        # No-hit Shrine far outside city geometry must report empty segments & dust_samples.
        game.domain_manager.reset()
        sukuna.anchor = (900.0, 900.0)
        sukuna.base_y = 0.0
        far_dom = game.domain_manager.expand(game, sukuna, de.BUILTIN_DOMAINS["malevolent_shrine"])
        game.domain_manager.update(game, 0.65)
        self.assertEqual(far_dom.last_environment_cut["segments"], [])
        self.assertEqual(far_dom.last_environment_cut["dust_samples"], [])
        self.assertEqual(far_dom.last_environment_cut["affected"], 0)
        self.assertEqual(far_dom.last_environment_cut["pulverized"], 0)

    def test_dust_visual_sample_caps_at_8_and_filters_excluded(self):
        excluded = [((0.0, 0.0, 0.0), 10.0 ** 2)]
        pts = [(0.0, 0.0, 0.0), (5.0, 0.0, 0.0), (float("nan"), 1.0, 2.0)]
        pts.extend((15.0 + float(i), 1.0, 0.0) for i in range(14))
        sampled = dust_visual_sample(pts, excluded=excluded)
        self.assertEqual(len(sampled), 8)
        for pt in sampled:
            self.assertGreater(math.dist(pt, (0.0, 0.0, 0.0)), 10.0)
        self.assertEqual(dust_visual_sample([]), [])

    def test_segments_and_dust_sent_once_per_pulse_per_connection_without_mutating_shared_state(self):
        bridge = ArenaBridge("shibuya_open")
        self.addCleanup(bridge.close)
        sukuna = bridge._duelist("ryomen_sukuna")
        sukuna.anchor = (36.0, 0.0)
        sukuna.base_y = 0.0
        dom = bridge.game.domain_manager.expand(bridge.game, sukuna, de.BUILTIN_DOMAINS["malevolent_shrine"])
        self.assertIsNotNone(dom)

        # Pulse 1
        bridge.game.domain_manager.update(bridge.game, 0.65)
        self.assertGreater(len(dom.last_environment_cut["segments"]), 0)
        seen_conn_a = set()
        seen_conn_b = set()

        # Connection A: first snapshot carries segments; subsequent snapshots omit them while keeping pulse/contacts/counts
        snap_a1 = bridge.public_state(seen_cut_pulses=seen_conn_a)
        env_a1 = snap_a1["domains"][0]["environment_cut"]
        self.assertEqual(env_a1["pulse"], 1)
        self.assertGreater(len(env_a1["segments"]), 0)
        self.assertIn("dust_samples", env_a1)

        snap_a2 = bridge.public_state(seen_cut_pulses=seen_conn_a)
        env_a2 = snap_a2["domains"][0]["environment_cut"]
        self.assertEqual(env_a2["pulse"], 1)
        self.assertEqual(env_a2["contacts"], env_a1["contacts"])
        self.assertEqual(env_a2["affected"], env_a1["affected"])
        self.assertEqual(env_a2["pulverized"], env_a1["pulverized"])
        self.assertNotIn("segments", env_a2)
        self.assertNotIn("dust_samples", env_a2)

        # Shared state on domain instance must NEVER be mutated in place
        self.assertGreater(len(dom.last_environment_cut["segments"]), 0)
        self.assertIn("dust_samples", dom.last_environment_cut)

        # Connection B independently receives pulse 1 once, then omits it
        snap_b1 = bridge.public_state(seen_cut_pulses=seen_conn_b)
        self.assertEqual(snap_b1["domains"][0]["environment_cut"]["segments"], env_a1["segments"])
        snap_b2 = bridge.public_state(seen_cut_pulses=seen_conn_b)
        self.assertNotIn("segments", snap_b2["domains"][0]["environment_cut"])

        # Pulse 2: Connection A receives pulse 2 segments once, then omits on next frame
        bridge.game.domain_manager.update(bridge.game, 0.65)
        snap_a3 = bridge.public_state(seen_cut_pulses=seen_conn_a)
        env_a3 = snap_a3["domains"][0]["environment_cut"]
        self.assertEqual(env_a3["pulse"], 2)
        self.assertGreater(len(env_a3["segments"]), 0)

        snap_a4 = bridge.public_state(seen_cut_pulses=seen_conn_a)
        env_a4 = snap_a4["domains"][0]["environment_cut"]
        self.assertEqual(env_a4["pulse"], 2)
        self.assertNotIn("segments", env_a4)
        self.assertNotIn("dust_samples", env_a4)

        # Scene switch clears active domains so old slashes never replay
        res = bridge.apply_command({"type": "switch_scene", "scene_id": "tokyo_10km"})
        self.assertTrue(res["ok"])
        seen_conn_a.clear()
        snap_after = bridge.public_state(seen_cut_pulses=seen_conn_a)
        self.assertEqual(snap_after["domains"], [])
        self.assertEqual(snap_after["domain_events"], [])

    def test_websocket_continuous_stream_once_per_pulse_scene_switch_and_reconnect(self):
        class DeterministicShrineBridge(ArenaBridge):
            def __init__(self, scene_id="shibuya_open", **options):
                super().__init__(scene_id, **options)
                self._started = False

            def advance(self, dt: float):
                if not self._started and self.scene_id == "shibuya_open":
                    self._started = True
                    sukuna = self._duelist("ryomen_sukuna")
                    if sukuna is not None:
                        sukuna.anchor = (36.0, 0.0)
                        sukuna.base_y = 0.0
                        self.game.domain_manager.expand(
                            self.game, sukuna, de.BUILTIN_DOMAINS["malevolent_shrine"]
                        )
                super().advance(dt)

        pulse_frames = {}
        pulse_seg_sends = {}
        client = TestClient(web_bridge.app)
        with patch.object(web_bridge, "ArenaBridge", DeterministicShrineBridge):
            # This fixture only opens its Shrine on shibuya_open; the default
            # browser map is now shibuya_crossing and cannot trigger it.
            with client.websocket_connect("/ws?vector=1&scene=shibuya_open") as ws:
                for _ in range(140):
                    msg = ws.receive()
                    if "text" not in msg or msg["text"] is None:
                        continue
                    data = web_bridge.json.loads(msg["text"]) if hasattr(web_bridge, "json") else __import__("json").loads(msg["text"])
                    if data.get("type") in ("ack", "error"):
                        continue
                    for d in data.get("domains", []):
                        ec = d.get("environment_cut")
                        if not ec:
                            continue
                        p = int(ec["pulse"])
                        pulse_frames[p] = pulse_frames.get(p, 0) + 1
                        if ec.get("segments"):
                            pulse_seg_sends[p] = pulse_seg_sends.get(p, 0) + 1
                    if pulse_frames.get(2, 0) >= 3:
                        break
                self.assertGreaterEqual(pulse_frames.get(1, 0), 2)
                self.assertGreaterEqual(pulse_frames.get(2, 0), 2)
                self.assertEqual(pulse_seg_sends.get(1, 0), 1)
                self.assertEqual(pulse_seg_sends.get(2, 0), 1)

                # Switch scene inside same connection: old domain slashes must not replay
                ws.send_json({"type": "switch_scene", "scene_id": "tokyo_10km"})
                post_switch_snaps = []
                for _ in range(20):
                    msg = ws.receive()
                    if "text" not in msg or msg["text"] is None:
                        continue
                    data = __import__("json").loads(msg["text"])
                    if data.get("type") == "ack":
                        continue
                    if data.get("scene_id") == "tokyo_10km":
                        post_switch_snaps.append(data)
                        if len(post_switch_snaps) >= 2:
                            break
                self.assertGreaterEqual(len(post_switch_snaps), 1)
                for snap in post_switch_snaps:
                    self.assertEqual(snap["domains"], [])

        # Reconnect on fresh standard ArenaBridge: no old slashes replay
        with client.websocket_connect("/ws?vector=1") as ws2:
            for _ in range(6):
                msg = ws2.receive()
                if "text" not in msg or msg["text"] is None:
                    continue
                data = __import__("json").loads(msg["text"])
                if data.get("type") in ("ack", "error"):
                    continue
                self.assertEqual(data["domains"], [])
                break

    def test_furnace_no_dust_cancel_single_release_with_cast_id_and_fuel_used(self):
        s = actor("sukuna", "b", 0.0, skill=SHRINE.domain_id)
        t = actor("gojo", "a", 4.0)
        g = world(s, t)
        dm = de.DomainManager()
        dom = dm.expand(g, s, de.BUILTIN_DOMAINS["malevolent_shrine"])

        # 1. Insufficient dust -> never charge or release
        t.ai_telegraph = 3.0
        dm.update(g, 0.2)
        dm.update(g, 1.0)
        self.assertFalse(any(e["kind"].startswith("furnace_") for e in dm.domain_events))

        # 2. Sufficient dust + opening closes mid-charge -> charge & cancel share cast_id, no release
        dom.dust_fuel = 100.0
        dm.update(g, 0.1)
        charge_ev = next(e for e in dm.domain_events if e["kind"] == "furnace_charge")
        self.assertTrue(charge_ev.get("cast_id"))
        t.ai_telegraph = 0.0
        dm.update(g, 0.90)
        cancel_ev = next(e for e in dm.domain_events if e["kind"] == "furnace_cancel")
        self.assertEqual(cancel_ev["cast_id"], charge_ev["cast_id"])
        self.assertFalse(any(e["kind"] == "furnace_release" for e in dm.domain_events))

        # 3. Retry with real opening -> new cast_id, single release, fuel_used recorded before clearing dust
        dm.update(g, 0.70)  # pass retry_at
        t.ai_telegraph = 3.0
        with patch("scene_destruction.queue_wave") as q:
            dm.update(g, 0.1)
            charge_ev2 = [e for e in dm.domain_events if e["kind"] == "furnace_charge"][-1]
            self.assertNotEqual(charge_ev2["cast_id"], charge_ev["cast_id"])
            dm.update(g, 0.90)
            dm.update(g, 0.90)  # extra tick must not release twice
        releases = [e for e in dm.domain_events if e["kind"] == "furnace_release"]
        self.assertEqual(len(releases), 1)
        rel = releases[0]
        self.assertEqual(rel["cast_id"], charge_ev2["cast_id"])
        self.assertEqual(rel["fuel_used"], 100.0)
        self.assertEqual(dom.dust_fuel, 0.0)
        self.assertEqual(rel["radius"], 72.0)
        self.assertEqual(rel["terrain_radius"], 72.0)
        self.assertEqual(rel["terrain_speed"], 30.0)
        self.assertIn("ground_y", rel)
        self.assertEqual(q.call_count, 1)

    def test_ordinary_fuga_flame_does_not_emit_domain_furnace_events(self):
        bridge = ArenaBridge("shibuya_crossing")
        self.addCleanup(bridge.close)
        sukuna = bridge._duelist("ryomen_sukuna")
        res = bridge.apply_command({"type": "cast_skill", "actor_id": sukuna.identifier, "skill": "fuga_flame"})
        self.assertTrue(res["ok"], res)
        bridge.advance(0.1)
        state = bridge.public_state()
        furnace_events = [e for e in state["domain_events"] if e["kind"].startswith("furnace_")]
        self.assertEqual(furnace_events, [])

    def test_void_control_snapshot_lock_multisource_clash_break_and_reset(self):
        bridge = ArenaBridge("shibuya_crossing")
        self.addCleanup(bridge.close)
        game = bridge.game
        gojo = bridge._duelist("gojo_satoru")
        sukuna = bridge._duelist("ryomen_sukuna")
        gojo.anchor = (0.0, 0.0)
        sukuna.anchor = (4.0, 0.0)

        def sukuna_vc():
            st = bridge.public_state()
            return next(a for a in st["actors"] if a["id"] == sukuna.identifier)["void_control"]

        # Expand without stepping sure-hit -> not locked yet
        dom = game.domain_manager.expand(game, gojo, de.BUILTIN_DOMAINS["unlimited_void"])
        self.assertIsNotNone(dom)
        self.assertEqual(sukuna_vc(), {"active": False, "sources": []})

        # Step sure-hit -> locked by gojo
        game.domain_manager.update(game, 0.05)
        self.assertEqual(sukuna_vc(), {"active": True, "sources": [gojo.identifier]})

        # Multi-source: add second active void source; removing first keeps lock active on second
        helper = actor("void_helper", gojo.faction, 0.0, skill=VOID.domain_id)
        helper.roster_visible = False
        game.roster.actors[helper.identifier] = helper
        helper_dom = game.domain_manager.expand(game, helper, VOID)
        game.domain_manager._lock_void(helper_dom, sukuna)
        self.assertEqual(
            sukuna_vc(),
            {"active": True, "sources": sorted([gojo.identifier, helper.identifier])},
        )
        # Break gojo's barrier -> gojo source disappears, helper source remains
        dom.barrier_hp = 0.0
        game.domain_manager.update(game, 0.05)
        self.assertEqual(sukuna_vc(), {"active": True, "sources": [helper.identifier]})

        # Locked victim cannot expand; rival Shrine from an uncontested ally overlaps and clears lock
        self.assertIsNone(game.domain_manager.expand(game, sukuna, SHRINE))
        shrine_ally = actor("shrine_ally", sukuna.faction, 10.0, skill=SHRINE.domain_id)
        shrine_ally.roster_visible = False
        game.roster.actors[shrine_ally.identifier] = shrine_ally
        shrine_dom = game.domain_manager.expand(game, shrine_ally, replace(SHRINE, radius=20.0))
        self.assertIsNotNone(shrine_dom)
        game.domain_manager.update(game, 0.05)
        self.assertEqual(sukuna_vc(), {"active": False, "sources": []})

        # Re-lock then switch scene / reset -> zero stale locks and empty domain_events
        game.domain_manager.reset()
        gojo.domain_burnout = 0.0
        self.assertIsNotNone(game.domain_manager.expand(game, gojo, de.BUILTIN_DOMAINS["unlimited_void"]))
        game.domain_manager.update(game, 0.05)
        self.assertTrue(sukuna_vc()["active"])
        bridge.apply_command({"type": "switch_scene", "scene_id": "tokyo_10km"})
        st_tokyo = bridge.public_state()
        for a in st_tokyo["actors"]:
            self.assertEqual(a["void_control"], {"active": False, "sources": []})
        self.assertEqual(st_tokyo["domain_events"], [])

    def test_duplicate_snapshots_do_not_create_new_events_or_pulses(self):
        bridge = ArenaBridge("shibuya_open")
        self.addCleanup(bridge.close)
        sukuna = bridge._duelist("ryomen_sukuna")
        sukuna.anchor = (36.0, 0.0)
        bridge.game.domain_manager.expand(bridge.game, sukuna, de.BUILTIN_DOMAINS["malevolent_shrine"])
        bridge.game.domain_manager.update(bridge.game, 0.65)
        snap1 = bridge.public_state()
        snap2 = bridge.public_state()
        self.assertEqual(snap1["domain_events"], snap2["domain_events"])
        self.assertEqual(snap1["domains"], snap2["domains"])


if __name__ == "__main__":
    unittest.main()
