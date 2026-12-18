"""Tests for the read-only Vector Translator (engine/vector_translator.py).

Covers:
- Schema, provenance, coordinate/time basis, and deterministic JSON -> text summary
- 4-layer separation (exists != in_frustum != visible != collision/blocks)
- Distinguishing "counter intact but out of camera frustum" vs "counter destroyed & passable"
- Positive route: street -> MAGNET west door -> blocked by intact counter -> Red destroys counter -> walk through -> south door
- Counterexamples: no cast, and Red cast aimed away from counter (must NOT claim counter destroyed or passable)
- Budget & truncation enforcement (max_objects, max_events, max_bytes)
- Zero per-frame translation overhead when diagnostics are disabled
"""
from __future__ import annotations

import math
import time
import unittest
from unittest.mock import patch

import boss_ai
import vector_translator as vt
import ward_interiors
from web_bridge import ArenaBridge

MAGNET = ward_interiors.MAGNET_ID
COUNTER_ID = MAGNET + "/interior/center-display-counter"
DT = 1.0 / 60.0


def _controlled_physics(game, dt):
    """Freeze opponent AI while keeping real player physics, gravity and projectiles."""
    game.combat_feel.step_projectiles(game, dt)
    for actor in game.roster.actors.values():
        if getattr(actor, "_player_controlled", False):
            boss_ai._step_vertical_physics(game, actor, dt)


class VectorTranslatorTest(unittest.TestCase):
    def setUp(self):
        physics = patch.object(boss_ai, "step_all", _controlled_physics)
        physics.start()
        self.addCleanup(physics.stop)
        self.bridge = ArenaBridge("shibuya_ward_2025", materials1024=True, diag=True)
        self.addCleanup(self.bridge.close)
        self.player = self.bridge._duelist("gojo_satoru")
        self.command(yaw=0.0, pitch=0.0)
        self.bridge.advance(DT)

    def command(self, **fields):
        ack = self.bridge.apply_live_command({
            "type": "player_control",
            "actor_id": self.player.identifier,
            "active": True,
            "view": "first_person",
            **fields,
        })
        self.assertTrue(ack.get("ok"), ack)
        return ack

    def tick_walk(self, yaw):
        self.command(yaw=yaw, pitch=0.0, forward=1, continuous_walk=True, shift_held=False)
        self.bridge._fresh_walk_received = True
        self.bridge.advance(DT)

    def go(self, x, z, tol=0.55, max_ticks=720):
        for _ in range(max_ticks):
            dx, dz = x - self.player.anchor[0], z - self.player.anchor[1]
            if math.hypot(dx, dz) <= tol:
                return
            self.tick_walk(math.atan2(-dx, -dz))
        self.fail(f"Can't reach {(x, z)} from {self.player.anchor}")

    def stop(self):
        self.bridge.apply_live_command({"type": "walk_stop", "actor_id": self.player.identifier})

    def _find_obj(self, payload, oid):
        return next((o for o in payload["objects"] if o["id"] == oid), None)

    def test_01_layered_visibility_vs_collision_and_positive_magnet_route(self):
        # Walk from street through MAGNET west entrance to just west of center-display-counter
        self.go(18.0, -27.0, tol=0.8)
        self.go(28.2, -26.8, tol=0.5)

        # Attempt to walk straight east (+X) into the intact counter -> must be blocked
        for _ in range(55):
            self.tick_walk(-math.pi * 0.5)
        self.stop()
        self.assertLess(self.player.anchor[0], 32.0)

        # Facing east (-pi/2) toward intact counter
        self.command(yaw=-math.pi * 0.5, pitch=-0.08)
        res_intact = self.bridge.apply_live_command({"type": "vector_translate"})
        self.assertTrue(res_intact["ok"])
        p_intact = res_intact["payload"]
        self.assertEqual(p_intact["schema_version"], vt.SCHEMA_VERSION)
        self.assertEqual(res_intact["summary_text"], vt.render_summary_text(p_intact))
        self.assertEqual(p_intact["scene"]["player_zone"]["building_id"], MAGNET)

        counter = self._find_obj(p_intact, COUNTER_ID)
        self.assertIsNotNone(counter, "center-display-counter must be in nearby objects")
        self.assertEqual(counter["state"], "intact")
        self.assertEqual(counter["semantic_type"], "furniture:counter")
        self.assertTrue(counter["layers"]["exists_in_world"]["present"])
        self.assertIs(counter["layers"]["in_camera_frustum"], True)
        self.assertEqual(counter["layers"]["visibility"]["status"], "voxel_line_of_sight_clear")
        self.assertTrue(counter["layers"]["collision"]["blocks_original_footprint"])
        self.assertIs(counter["layers"]["collision"]["original_footprint_passable"], False)
        # Collision blocked event must cite the counter
        blocked_evs = [
            e for e in p_intact["recent_events"]
            if e["type"] == "collision_blocked" and COUNTER_ID in (e.get("blocking_object_ids") or ())
        ]
        self.assertTrue(blocked_evs, "Intact counter must appear in collision_blocked events")
        self.assertEqual(p_intact["causal_chains"], [])

        # Turn camera 180 degrees away (facing west, +pi/2): counter is NOT in frustum,
        # yet STILL exists and STILL blocks the original footprint!
        self.command(yaw=math.pi * 0.5, pitch=0.0)
        res_away = self.bridge.apply_live_command({"type": "vector_translate"})
        c_away = self._find_obj(res_away["payload"], COUNTER_ID)
        self.assertIsNotNone(c_away)
        self.assertIs(c_away["layers"]["in_camera_frustum"], False)
        self.assertEqual(c_away["layers"]["visibility"]["status"], "not_in_frustum")
        self.assertTrue(c_away["layers"]["exists_in_world"]["present"])
        self.assertTrue(c_away["layers"]["collision"]["blocks_original_footprint"])
        self.assertEqual(c_away["state"], "intact")

        # Turn back east and cast Red (key "2") at the counter
        self.command(yaw=-math.pi * 0.5, pitch=-0.22, skill_key="2")
        for _ in range(180):
            self.bridge.advance(DT)

        # Walk straight through the former counter footprint and out MAGNET south door
        for _ in range(110):
            self.tick_walk(-math.pi * 0.5)
        self.assertGreater(self.player.anchor[0], 33.5)
        self.go(33.6, -15.0, tol=0.65)
        self.go(33.6, -7.0, tol=0.65)
        self.stop()

        res_after = self.bridge.apply_live_command({"type": "vector_translate", "options": {"event_window_s": 25.0}})
        p_after = res_after["payload"]
        self.assertEqual(p_after["scene"]["player_zone"]["kind"], "street")
        c_after = self._find_obj(p_after, COUNTER_ID)
        self.assertIsNotNone(c_after)
        self.assertEqual(c_after["state"], "destroyed")
        self.assertFalse(c_after["layers"]["collision"]["blocks_original_footprint"])
        self.assertIs(c_after["layers"]["collision"]["original_footprint_passable"], True)

        # Verified causal chain must connect gojo_satoru + reversal_red -> counter destroyed -> traversed
        chains = [c for c in p_after["causal_chains"] if c["object_id"] == COUNTER_ID]
        self.assertTrue(chains, f"Expected verified causal chain for counter, got events={p_after['recent_events']}")
        self.assertEqual(chains[0]["skill"], "reversal_red")
        self.assertIs(chains[0]["blocks_original_footprint_after"], False)
        self.assertTrue(chains[0]["original_footprint_traversed"])
        self.assertIn("已验证因果链:", res_after["summary_text"])

    def test_02_counterexample_red_missed_does_not_claim_counter_destroyed(self):
        # Enter MAGNET and stand in front of counter
        self.go(18.0, -27.0, tol=0.8)
        self.go(28.2, -26.8, tol=0.5)
        self.stop()

        # Fire Red aimed WEST (away from counter, out the west door / north-west)
        self.command(yaw=math.pi * 0.5, pitch=0.18, skill_key="2")
        for _ in range(180):
            self.bridge.advance(DT)

        # Turn back to face counter
        self.command(yaw=-math.pi * 0.5, pitch=-0.08)
        res = self.bridge.apply_live_command({"type": "vector_translate"})
        payload = res["payload"]
        counter = self._find_obj(payload, COUNTER_ID)
        self.assertIsNotNone(counter)
        self.assertEqual(counter["state"], "intact")
        self.assertTrue(counter["layers"]["collision"]["blocks_original_footprint"])
        self.assertIs(counter["layers"]["collision"]["original_footprint_passable"], False)
        # Must have skill_cast for reversal_red, but ZERO causal chain targeting counter
        casts = [e for e in payload["recent_events"] if e["type"] == "skill_cast" and e["skill"] == "reversal_red"]
        self.assertTrue(casts)
        counter_chains = [c for c in payload["causal_chains"] if c["object_id"] == COUNTER_ID]
        self.assertEqual(counter_chains, [], "Missed Red must NOT produce a causal chain for counter")

    def test_03_budgets_truncation_and_zero_overhead_when_disabled(self):
        # Test tight budgets
        res = self.bridge.apply_live_command({
            "type": "vector_translate",
            "options": {"max_objects": 3, "max_events": 2, "max_bytes": 4096},
        })
        self.assertTrue(res["ok"])
        b = res["payload"]["budgets"]
        self.assertLessEqual(b["objects_returned"], 3)
        self.assertLessEqual(b["events_returned"], 2)
        self.assertLessEqual(b["json_bytes"], 4096)
        self.assertGreaterEqual(b["objects_truncated"], 1)

        # Disable diag: hooks must be detached and no new events recorded
        self.bridge.apply_live_command({"type": "diag_toggle", "enabled": False, "clear": True})
        self.assertFalse(self.bridge.vector_translator.enabled)
        self.assertIsNone(self.bridge.game._on_destruction_event)

        t0 = time.perf_counter()
        for _ in range(30):
            self.bridge.advance(DT)
        disabled_ms = (time.perf_counter() - t0) * 1000.0
        self.assertEqual(len(self.bridge.vector_translator.events), 0)
        self.assertGreater(disabled_ms, 0.0)


    def test_04_no_cast_cross_wiring_between_two_reds(self):
        # 1) Bound cast_event_id: 1st Red impacts AFTER 2nd Red is cast -> must attribute ONLY to 1st Red.
        events_bound = [
            {"event_id": "ev-1", "seq": 1, "sim_t": 1.0, "type": "skill_cast",
             "actor_id": "gojo_satoru", "skill": "reversal_red", "ok": True},
            {"event_id": "ev-2", "seq": 2, "sim_t": 2.0, "type": "skill_cast",
             "actor_id": "gojo_satoru", "skill": "reversal_red", "ok": True},
            {"event_id": "ev-3", "seq": 3, "sim_t": 2.3, "type": "object_destroyed",
             "object_id": COUNTER_ID, "object_label": "MAGNET / 中岛柜",
             "blocks_original_footprint_after": False,
             "cause": {"actor_id": "gojo_satoru", "skill": "reversal_red", "cast_event_id": "ev-1"}},
        ]
        chains = vt._build_causal_chains(events_bound, None)
        self.assertEqual(len(chains), 1)
        self.assertEqual(chains[0]["cast_event_id"], "ev-1")
        self.assertEqual(chains[0]["evidence_event_ids"], ["ev-1", "ev-3"])

        # 2) Unbound cast_event_id with 2 ambiguous casts in window -> must NOT guess!
        events_ambiguous = [
            {"event_id": "ev-1", "seq": 1, "sim_t": 1.0, "type": "skill_cast",
             "actor_id": "gojo_satoru", "skill": "reversal_red", "ok": True},
            {"event_id": "ev-2", "seq": 2, "sim_t": 2.0, "type": "skill_cast",
             "actor_id": "gojo_satoru", "skill": "reversal_red", "ok": True},
            {"event_id": "ev-3", "seq": 3, "sim_t": 2.3, "type": "object_destroyed",
             "object_id": COUNTER_ID, "object_label": "MAGNET / 中岛柜",
             "blocks_original_footprint_after": False,
             "cause": {"actor_id": "gojo_satoru", "skill": "reversal_red"}},
        ]
        self.assertEqual(vt._build_causal_chains(events_ambiguous, None), [])

    def test_05_no_cross_actor_traversal_and_no_upstairs_traversal(self):
        # 1) Another actor walking through Gojo's destroyed counter must NOT stitch into Gojo's causal chain.
        events_cross = [
            {"event_id": "ev-1", "seq": 1, "sim_t": 1.0, "type": "skill_cast",
             "actor_id": "gojo_satoru", "skill": "reversal_red", "ok": True},
            {"event_id": "ev-2", "seq": 2, "sim_t": 2.0, "type": "object_destroyed",
             "object_id": COUNTER_ID, "object_label": "MAGNET / 中岛柜",
             "blocks_original_footprint_after": False,
             "cause": {"actor_id": "gojo_satoru", "skill": "reversal_red", "cast_event_id": "ev-1"}},
            {"event_id": "ev-3", "seq": 3, "sim_t": 2.5, "type": "footprint_traversed",
             "actor_id": "sukuna_other", "object_id": COUNTER_ID},
        ]
        chains = vt._build_causal_chains(events_cross, None)
        self.assertEqual(len(chains), 1)
        self.assertIsNone(chains[0]["traversal_event_id"])
        self.assertFalse(chains[0]["original_footprint_traversed"])
        self.assertNotIn("ev-3", chains[0]["evidence_event_ids"])

        # 2) Actor walking upstairs (base_y=4.2m) above ground-floor counter (y in [0, 1.2m])
        #    must NOT trigger footprint_traversed!
        rec = self.bridge.vector_translator
        rec._destroyed_footprints[COUNTER_ID] = {
            "object_id": COUNTER_ID,
            "label": "MAGNET / 中岛柜 (center-display-counter)",
            "cx": 32.4,
            "cz": -26.8,
            "half_w": 0.4,
            "half_d": 1.6,
            "y_min": 0.0,
            "y_max": 1.2,
            "destroyed_at_sim_t": 0.0,
        }
        self.player.anchor = (32.4, -26.8)
        self.player.base_y = 4.2
        rec._last_actor_pos.pop(self.player.identifier, None)
        rec.note_actor_motion(self.bridge, self.player)
        upstairs_travs = [e for e in rec.events if e.get("type") == "footprint_traversed" and e.get("object_id") == COUNTER_ID]
        self.assertEqual(upstairs_travs, [], "Upstairs actor must not trigger ground-floor traversal")

        # Ground-level actor actually moving from outside (31.5) into counter (32.4) DOES trigger traversal.
        self.player.base_y = 0.0
        rec._last_actor_pos[self.player.identifier] = (31.5, -26.8)
        self.player.anchor = (32.4, -26.8)
        rec.note_actor_motion(self.bridge, self.player)
        ground_travs = [e for e in rec.events if e.get("type") == "footprint_traversed" and e.get("object_id") == COUNTER_ID]
        self.assertEqual(len(ground_travs), 1)

    def test_06_hard_byte_budget_2048_and_no_orphaned_causal_chains(self):
        # Generate a real route with causal chains first
        self.go(18.0, -27.0, tol=0.8)
        self.go(28.2, -26.8, tol=0.5)
        for _ in range(55):
            self.tick_walk(-math.pi * 0.5)
        self.stop()
        self.command(yaw=-math.pi * 0.5, pitch=-0.22, skill_key="2")
        for _ in range(180):
            self.bridge.advance(DT)
        for _ in range(90):
            self.tick_walk(-math.pi * 0.5)
        self.stop()

        # Request strict max_bytes=2048 -> JSON MUST be <= 2048 bytes AND no orphaned causal chains!
        res = self.bridge.apply_live_command({
            "type": "vector_translate",
            "options": {"max_objects": 16, "max_events": 32, "max_bytes": 2048, "event_window_s": 25.0},
        })
        self.assertTrue(res["ok"])
        p = res["payload"]
        import json
        actual_bytes = len(json.dumps(p, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        self.assertLessEqual(actual_bytes, 2048, f"JSON exceeded 2048B budget: {actual_bytes}B")
        self.assertLessEqual(res["metrics"]["json_bytes"], 2048)
        self.assertTrue(p["budgets"]["byte_budget_enforced"])

        # Every evidence_event_id cited in causal_chains MUST exist in surviving recent_events
        kept_ids = {e["event_id"] for e in p["recent_events"]}
        for ch in p["causal_chains"]:
            for eid in ch["evidence_event_ids"]:
                self.assertIn(eid, kept_ids, f"Orphaned causal chain cites truncated event {eid}")
        if not p["causal_chains"]:
            self.assertIn("已验证因果链: 无", res["summary_text"])

    def test_07_spectator_mode_without_camera_never_impersonates_ai_actor(self):
        # Clear _player_controlled on all actors (spectator mode with AI actors present)
        for act in self.bridge.game.roster.actors.values():
            act._player_controlled = False
        res = self.bridge.apply_live_command({"type": "vector_translate"})
        self.assertTrue(res["ok"])
        p = res["payload"]
        self.assertEqual(p["scene"]["control_mode"], "spectator")
        self.assertIsNone(p["scene"]["player_actor_id"])
        self.assertEqual(p["camera"]["source"], "unavailable")
        self.assertIsNone(p["camera"]["position"])
        self.assertIsNone(p["camera"]["forward"])
        for obj in p["objects"]:
            self.assertEqual(obj["layers"]["in_camera_frustum"], "unknown")
            self.assertEqual(obj["layers"]["visibility"]["status"], "unknown")
        self.assertIn("无手操角色 (观战模式)", res["summary_text"])
        self.assertIn("镜头: 不可用", res["summary_text"])

    def test_08_unfired_aborted_cast_never_steals_next_cast_projectile(self):
        # 1) Start 1st Red chant, then abort/interrupt it BEFORE it fires.
        self.go(18.0, -27.0, tol=0.8)
        self.go(28.2, -26.8, tol=0.5)
        self.stop()
        self.command(yaw=-math.pi * 0.5, pitch=-0.22, skill_key="2")
        chant1 = self.bridge.director.active_chant
        self.assertIsNotNone(chant1)
        cast1_id = getattr(chant1, "_vt_cast_event_id", None)
        self.assertIsNotNone(cast1_id)
        # Abort chant1 before release (simulating stun/interruption)
        self.bridge.director._interrupt_chant(chant1, self.player)
        self.assertIsNone(self.bridge.director.active_chant)
        # Wait out real technique cooldown before 2nd cast
        for _ in range(450):
            self.bridge.advance(DT)

        # 2) Start 2nd Red chant and let it actually release & destroy the counter.
        self.command(yaw=-math.pi * 0.5, pitch=-0.22, skill_key="2")
        chant2 = self.bridge.director.active_chant
        self.assertIsNotNone(chant2)
        cast2_id = getattr(chant2, "_vt_cast_event_id", None)
        self.assertIsNotNone(cast2_id)
        self.assertNotEqual(cast1_id, cast2_id)
        for _ in range(180):
            self.bridge.advance(DT)

        res = self.bridge.apply_live_command({"type": "vector_translate", "options": {"event_window_s": 25.0}})
        chains = [c for c in res["payload"]["causal_chains"] if c["object_id"] == COUNTER_ID]
        self.assertTrue(chains, "2nd Red should produce a verified causal chain for counter")
        self.assertEqual(chains[0]["cast_event_id"], cast2_id, "Must attribute to 2nd cast, NEVER aborted 1st cast")
        self.assertNotIn(cast1_id, chains[0]["evidence_event_ids"])

    def test_09_standing_outside_counter_never_triggers_footprint_traversed(self):
        rec = self.bridge.vector_translator
        rec._destroyed_footprints[COUNTER_ID] = {
            "object_id": COUNTER_ID,
            "label": "MAGNET / 中岛柜 (center-display-counter)",
            "cx": 32.4,
            "cz": -26.8,
            "half_w": 0.4,
            "half_d": 1.6,
            "y_min": 0.0,
            "y_max": 1.2,
            "destroyed_at_sim_t": 0.0,
        }
        self.player.base_y = 0.0
        # Standing outside west face (x=31.65 < 32.0) and nudging to 31.90 (still outside 32.0)
        rec._last_actor_pos[self.player.identifier] = (31.65, -26.8)
        self.player.anchor = (31.90, -26.8)
        rec.note_actor_motion(self.bridge, self.player)
        travs = [e for e in rec.events if e.get("type") == "footprint_traversed" and e.get("object_id") == COUNTER_ID]
        self.assertEqual(travs, [], "Standing/nudging outside counter footprint must NOT record traversal")

        # Moving strictly across from 31.90 -> 32.95 (crossing [32.0, 32.8]) DOES record traversal.
        self.player.anchor = (32.95, -26.8)
        rec.note_actor_motion(self.bridge, self.player)
        travs = [e for e in rec.events if e.get("type") == "footprint_traversed" and e.get("object_id") == COUNTER_ID]
        self.assertEqual(len(travs), 1)

    def test_10_hard_byte_budget_1024_strictly_enforced(self):
        import json
        res = self.bridge.apply_live_command({
            "type": "vector_translate",
            "options": {"max_objects": 16, "max_events": 32, "max_bytes": 1024},
        })
        self.assertTrue(res["ok"])
        p = res["payload"]
        actual_bytes = len(json.dumps(p, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        self.assertLessEqual(actual_bytes, 1024, f"JSON exceeded 1024B budget: {actual_bytes}B")
        self.assertLessEqual(res["metrics"]["json_bytes"], 1024)
        self.assertTrue(p["budgets"]["byte_budget_enforced"])

    def test_11_spectator_mode_intact_counter_keeps_collision_and_marks_passability_unknown(self):
        for act in self.bridge.game.roster.actors.values():
            act._player_controlled = False
        # Spectator camera inside MAGNET looking east at intact counter
        res = self.bridge.apply_live_command({
            "type": "vector_translate",
            "camera": {
                "position": [30.0, 1.74, -26.8],
                "forward": [1.0, 0.0, 0.0],
                "fov_deg": 60.0,
                "aspect": 1.7778,
                "near_m": 0.1,
                "far_m": 420.0,
                "mode": "spectator",
            },
        })
        self.assertTrue(res["ok"])
        p = res["payload"]
        self.assertEqual(p["scene"]["control_mode"], "spectator")
        counter = self._find_obj(p, COUNTER_ID)
        self.assertIsNotNone(counter)
        col = counter["layers"]["collision"]
        self.assertTrue(col["has_collision"])
        self.assertEqual(col["solid_in_original_footprint"], 48)
        self.assertTrue(col["blocks_original_footprint"])
        self.assertEqual(col["original_footprint_passable"], "unknown")
        self.assertIn("原位挡路=是, 原位通路=未知", res["summary_text"])


    def test_12_v2_stream_keyframe_and_causal_delta_on_magnet_route(self):
        # 1) Walk into MAGNET facing east at intact counter -> v2 Keyframe
        self.go(18.0, -27.0, tol=0.8)
        self.go(28.2, -26.8, tol=0.5)
        for _ in range(45):
            self.tick_walk(-math.pi * 0.5)
        self.stop()
        self.command(yaw=-math.pi * 0.5, pitch=-0.08)

        kf = self.bridge.apply_live_command({
            "type": "vector_translate",
            "options": {"format": "v2", "mode": "auto", "session_id": "t12"},
        })
        self.assertTrue(kf["ok"])
        kp = kf["payload"]
        self.assertEqual(kp["v"], "vt/v2")
        self.assertEqual(kp["k"], "kf")
        self.assertEqual(kp["seq"], 1)
        counter_entry = next((o for o in kp["obj"] if o["id"] == COUNTER_ID), None)
        self.assertIsNotNone(counter_entry)
        ca = counter_entry["a"]
        self.assertEqual(counter_entry["st"], "intact")
        self.assertEqual(counter_entry["fr"], 1)
        self.assertEqual(counter_entry["col"], [1, 1, 0])
        self.assertLess(kf["metrics"]["json_bytes"], 2600, f"v2 keyframe too large: {kf['metrics']['json_bytes']}B")

        # 2) Turn camera away (facing west) -> v2 Delta should be tiny and ONLY flip frustum/vis, NOT collision
        self.command(yaw=math.pi * 0.5, pitch=0.0)
        d_away = self.bridge.apply_live_command({
            "type": "vector_translate",
            "options": {"format": "v2", "mode": "auto", "session_id": "t12"},
        })
        dp_away = d_away["payload"]
        self.assertEqual(dp_away["k"], "d")
        self.assertEqual(dp_away["base"], 1)
        self.assertIn("cam", dp_away)
        chg_c = next((o for o in dp_away.get("o_chg", []) if o["a"] == ca), None)
        self.assertIsNotNone(chg_c)
        self.assertEqual(chg_c.get("fr"), 0)
        self.assertEqual(chg_c.get("vis"), "out_frustum")
        self.assertNotIn("col", chg_c, "Turning camera away must NOT change collision layer")
        self.assertLess(d_away["metrics"]["json_bytes"], 900, f"v2 camera-away delta too large: {d_away['metrics']['json_bytes']}B")

        # 3) Face counter, cast Red, destroy counter, walk through original footprint -> v2 Causal Delta
        self.command(yaw=-math.pi * 0.5, pitch=-0.22, skill_key="2")
        for _ in range(180):
            self.bridge.advance(DT)
        self.go(33.4, -26.8, tol=0.55)
        self.stop()
        d_dest = self.bridge.apply_live_command({
            "type": "vector_translate",
            "options": {"format": "v2", "mode": "auto", "session_id": "t12"},
        })
        dp_dest = d_dest["payload"]
        self.assertEqual(dp_dest["k"], "d")
        chg_c2 = next((o for o in dp_dest.get("o_chg", []) if o["a"] == ca), None)
        self.assertIsNotNone(chg_c2)
        self.assertEqual(chg_c2.get("st"), "destroyed")
        self.assertEqual(chg_c2.get("col")[1:], [0, 1], "Original footprint must be unblocked & passable even if scattered debris remains solid")
        chains = [c for c in dp_dest.get("ch", []) if c["o"] == ca]
        self.assertEqual(len(chains), 1)
        self.assertEqual(chains[0]["blk"], 0)
        self.assertEqual(chains[0]["trav"], 1)
        self.assertLess(d_dest["metrics"]["json_bytes"], 2000, f"v2 causal delta too large: {d_dest['metrics']['json_bytes']}B")

        # 4) Idle follow-up with no change -> minimal heartbeat delta (< 200 B)
        d_idle = self.bridge.apply_live_command({
            "type": "vector_translate",
            "options": {"format": "v2", "mode": "auto", "session_id": "t12"},
        })
        self.assertEqual(d_idle["payload"]["k"], "d")
        self.assertLess(d_idle["metrics"]["json_bytes"], 200)
        self.assertNotIn("o_chg", d_idle["payload"])
        self.assertNotIn("ev", d_idle["payload"])

    def test_13_v2_counterexample_red_missed_emits_no_counter_chain(self):
        self.go(18.0, -27.0, tol=0.8)
        self.go(29.8, -26.8, tol=0.5)
        self.stop()
        self.command(yaw=-math.pi * 0.5, pitch=-0.08)
        kf = self.bridge.apply_live_command({
            "type": "vector_translate",
            "options": {"format": "v2", "mode": "auto", "session_id": "t13"},
        })
        ca = next(o["a"] for o in kf["payload"]["obj"] if o["id"] == COUNTER_ID)

        # Aim straight up and cast Red -> misses counter
        self.command(yaw=-math.pi * 0.5, pitch=1.15, skill_key="2")
        for _ in range(180):
            self.bridge.advance(DT)

        d = self.bridge.apply_live_command({
            "type": "vector_translate",
            "options": {"format": "v2", "mode": "auto", "session_id": "t13"},
        })
        dp = d["payload"]
        self.assertEqual(dp["k"], "d")
        chains = [c for c in dp.get("ch", []) if c["o"] == ca]
        self.assertEqual(chains, [])
        chg_c = next((o for o in dp.get("o_chg", []) if o["a"] == ca), None)
        if chg_c is not None:
            self.assertNotEqual(chg_c.get("st"), "destroyed")
            self.assertNotIn("col", chg_c)

    def test_14_v2_spectator_preserves_unknown_passability(self):
        for act in self.bridge.game.roster.actors.values():
            act._player_controlled = False
        res = self.bridge.apply_live_command({
            "type": "vector_translate",
            "camera": {
                "position": [30.0, 1.74, -26.8],
                "forward": [1.0, 0.0, 0.0],
                "fov_deg": 60.0,
                "aspect": 1.7778,
                "near_m": 0.1,
                "far_m": 420.0,
                "mode": "spectator",
            },
            "options": {"format": "v2", "mode": "auto", "session_id": "t14"},
        })
        p = res["payload"]
        self.assertEqual(p["ctrl"], "spectator")
        c = next(o for o in p["obj"] if o["id"] == COUNTER_ID)
        self.assertEqual(c["col"], [1, 1, "?"])
        self.assertIn("碰撞=是/挡路=是/可通=未知", res["summary_text"])

    def test_15_v2_hard_byte_cap_512_and_no_orphan_chains(self):
        import json
        self.go(18.0, -27.0, tol=0.8)
        self.go(29.8, -26.8, tol=0.5)
        self.stop()
        self.command(yaw=-math.pi * 0.5, pitch=-0.22, skill_key="2")
        for _ in range(180):
            self.bridge.advance(DT)

        res = self.bridge.apply_live_command({
            "type": "vector_translate",
            "options": {"format": "v2", "mode": "keyframe", "max_bytes": 512, "session_id": "t15"},
        })
        p = res["payload"]
        actual = len(json.dumps(p, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        self.assertLessEqual(actual, 512, f"v2 exceeded 512B cap: {actual}B")
        self.assertLessEqual(res["metrics"]["json_bytes"], 512)
        ev_ids = {e["id"] for e in p.get("ev", [])}
        for ch in p.get("ch", []):
            for eid in ch["ev"]:
                self.assertIn(eid, ev_ids, "v2 must never emit orphan causal chain after byte cap")

    def test_16_v2_inspect_drilldown_by_alias(self):
        self.go(18.0, -27.0, tol=0.8)
        self.go(29.8, -26.8, tol=0.5)
        self.stop()
        self.command(yaw=-math.pi * 0.5, pitch=-0.08)
        kf = self.bridge.apply_live_command({
            "type": "vector_translate",
            "options": {"format": "v2", "mode": "keyframe", "session_id": "t16"},
        })
        ca = next(o["a"] for o in kf["payload"]["obj"] if o["id"] == COUNTER_ID)

        ins = self.bridge.apply_live_command({
            "type": "vector_translate",
            "options": {"format": "v2", "mode": "inspect", "target": ca, "session_id": "t16"},
        })
        ip = ins["payload"]
        self.assertEqual(ip["k"], "ins")
        self.assertEqual(ip["found"], 1)
        self.assertEqual(ip["a"], ca)
        self.assertEqual(ip["obj"]["id"], COUNTER_ID)
        self.assertIn("bounds_aabb", ip["obj"])
        self.assertIn("materials", ip["obj"])


if __name__ == "__main__":
    unittest.main()
