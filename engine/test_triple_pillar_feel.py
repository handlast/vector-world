"""Triple-Pillar Experiential Upgrade & Procedural Noise Tests (positive + counterexample).

Covers:
1. Procedural Noise Core (3D fBm, Worley cellular cracks, fracture_radius_field determinism & bounds)
2. Titanfall 2 Parkour (8-dir wall probes, slide-hop carry window, live-solid ledge mantle + destruction cancel)
3. Apex Legends Confirmed Combat Feedback (6-tier settlement, miss/AI counterexamples, hit_sparks events)
4. THE FINALS Structural Collapse (collapse_events lifecycle with organic seeds, live QFRONT blast)
"""
from __future__ import annotations

import math
import unittest
from types import SimpleNamespace

import numpy as np

import combat_feel
import fps_street_parkour as parkour
import melee_combos
import procedural_noise as pnoise
import scene_destruction as sd
from web_bridge import ArenaBridge


class _DummyBridge:
    """Minimal authoritative harness for ledge mantle, slide-hop, & live destruction tests."""
    def __init__(self, *, ledge_top=1.8, blocked_wall=True, blocked_top=False, ceiling=20.0):
        self.ledge_top = ledge_top
        self.blocked_wall = blocked_wall
        self.blocked_top = blocked_top
        self.ceiling = ceiling
        self._walk_intent = None

        class _Vec:
            def __init__(self, outer):
                self._o = outer
            def floor_height(self, x, z):
                return self._o.ledge_top if x >= 0.4 else 0.0
            def blocked(self, x, y, z, *, radius=0.55, height=1.8):
                if y >= self._o.ledge_top - 0.05:
                    return self._o.blocked_top
                return self._o.blocked_wall and x >= 0.4

        class _Sweep:
            def __init__(self, outer):
                self._o = outer
                self.radius = 0.45
                self.feet = 0.0
                self.head = 1.8
            def vertical_limit(self, y0, y1, anchor):
                return min(y1, self._o.ceiling)

        self._sweep = _Sweep(self)
        self.game = SimpleNamespace(
            elapsed=1.0,
            domain_manager=SimpleNamespace(is_furnace_charging=lambda _id: False),
            collision=SimpleNamespace(vector_buildings=_Vec(self)),
        )

    def _player_sweep(self, actor):
        return self._sweep

    def _move_player(self, actor, dx, dz, *, slide=False):
        actor.anchor = (actor.anchor[0] + dx, actor.anchor[1] + dz)
        return False


def _dummy_actor():
    return SimpleNamespace(
        identifier="player-gojo",
        preset="gojo_satoru",
        alive=True,
        hp=1000.0,
        max_hp=1000.0,
        anchor=(0.0, 0.0),
        base_y=0.0,
        size=1.0,
        _player_controlled=True,
        _jump_vy=2.0,
        _shift_mode="sprint",
        _shift_down_at=0.0,
        _traverse_in_air=True,
        _parkour_airborne=True,
    )


class TriplePillarFeelTest(unittest.TestCase):
    # ------------------------------------------------------------------
    # 0. Procedural Noise Core (3D fBm + Worley Cellular Fracture)
    # ------------------------------------------------------------------
    def test_procedural_noise_fbm_and_worley_fracture_are_deterministic_and_organic(self):
        pts = np.array(
            [[x * 0.9, y * 1.1, z * 0.8] for x in range(5) for y in range(4) for z in range(3)],
            dtype=np.float32,
        )
        center = np.array([2.0, 2.0, 1.0], dtype=np.float32)
        f1 = pnoise.fracture_radius_field(pts, center, fbm_amp=0.13, crack_amp=0.09)
        f2 = pnoise.fracture_radius_field(pts, center, fbm_amp=0.13, crack_amp=0.09)
        np.testing.assert_allclose(f1, f2)
        self.assertGreater(float(f1.max() - f1.min()), 0.14)
        self.assertGreaterEqual(float(f1.min()), 0.78 - 1e-4)
        self.assertLessEqual(float(f1.max()), 1.22 + 1e-4)

        cracks = pnoise.worley_crack_3d(pts, cell_size=2.2, seed=42)
        self.assertGreaterEqual(float(cracks.min()), 0.0)
        self.assertLessEqual(float(cracks.max()), 1.0)
        self.assertGreater(float(cracks.max() - cracks.min()), 0.3)

    # ------------------------------------------------------------------
    # Pillar 1: Titanfall 2 — 8-Dir Walls, Slide-Hop Carry & Ledge Mantle
    # ------------------------------------------------------------------
    def test_pillar1_8dir_probes_slide_hop_carry_and_mantle(self):
        self.assertEqual(len(parkour.SIDES), 8, "Must probe 8 directions for rotated buildings")
        bridge = _DummyBridge(ledge_top=1.75, blocked_wall=True, blocked_top=False)
        actor = _dummy_actor()
        # Simulate landing at high speed (19.5 m/s) then jumping within SLIDE_HOP_WINDOW
        actor._parkour_land_at = bridge.game.elapsed - 0.08
        actor._parkour_land_vel = (19.5, 0.0)
        actor._parkour_land_chain = 2
        orig_is_grounded = parkour.vt.is_grounded
        try:
            parkour.vt.is_grounded = lambda _g, _a: True
            mode, err = parkour.request(bridge, actor, "jump", (1.0, 0.0))
        finally:
            parkour.vt.is_grounded = orig_is_grounded
        self.assertIsNone(err)
        self.assertEqual(mode, "jump")
        # Speed is preserved above sprint instead of zeroed!
        self.assertGreater(math.hypot(*actor._parkour.velocity), parkour.SPRINT + 2.0)
        self.assertEqual(actor._parkour.chain, 3)

        # Airborne near a 1.75m solid ledge triggers mantle
        actor.base_y = 0.25
        try:
            parkour.vt.is_grounded = lambda _g, _a: False
            mode, err = parkour.request(bridge, actor, "jump", (1.0, 0.0))
        finally:
            parkour.vt.is_grounded = orig_is_grounded
        self.assertIsNone(err)
        self.assertEqual(mode, "mantle")
        for _ in range(10):
            parkour.advance(bridge, actor, (1.0, 0.0), True, 0.04)
        self.assertAlmostEqual(actor.base_y, 1.75, places=2)
        self.assertIsNone(actor._parkour)
        self.assertEqual(actor._parkour_event["kind"], "land")

    def test_pillar1_counterexample_mantle_cancels_if_ledge_destroyed_or_blocked(self):
        blocked_bridge = _DummyBridge(ledge_top=1.75, blocked_wall=True, blocked_top=True)
        actor = _dummy_actor()
        actor.base_y = 0.25
        orig_is_grounded = parkour.vt.is_grounded
        try:
            parkour.vt.is_grounded = lambda _g, _a: False
            mode, err = parkour.request(blocked_bridge, actor, "jump", (1.0, 0.0))
        finally:
            parkour.vt.is_grounded = orig_is_grounded
        self.assertIsNone(mode)
        self.assertEqual(err, "airborne")

        live_bridge = _DummyBridge(ledge_top=1.75, blocked_wall=True, blocked_top=False)
        try:
            parkour.vt.is_grounded = lambda _g, _a: False
            mode, err = parkour.request(live_bridge, actor, "jump", (1.0, 0.0))
        finally:
            parkour.vt.is_grounded = orig_is_grounded
        self.assertEqual(mode, "mantle")
        live_bridge.ledge_top = 0.0
        parkour.advance(live_bridge, actor, (1.0, 0.0), True, 0.04)
        self.assertEqual(actor._parkour.mode, "jump")

    # ------------------------------------------------------------------
    # Pillar 2: Apex Legends — 6-Tier Settlement + World Hit Sparks
    # ------------------------------------------------------------------
    def test_pillar2_hit_tiers_and_world_hit_sparks(self):
        attacker = _dummy_actor()
        victim = SimpleNamespace(identifier="boss-sukuna", alive=True, hp=500.0, anchor=(4.0, -2.0), base_y=0.0)
        game = SimpleNamespace(elapsed=3.0)

        # Counterexample: miss NEVER emits hitmarker or sparks
        combat_feel.confirm_player_hit(attacker, victim, 0.0, game=game)
        self.assertFalse(hasattr(attacker, "_fps_hit"))
        self.assertFalse(hasattr(game, "_hit_spark_events"))

        combat_feel.confirm_player_hit(attacker, victim, 0.0, guarded=True, game=game)
        self.assertEqual(attacker._fps_hit, {"seq": 1, "tier": "guarded"})
        combat_feel.confirm_player_hit(attacker, victim, 32.0, guarded=True, guard_broken=True, game=game)
        self.assertEqual(attacker._fps_hit, {"seq": 2, "tier": "guard_break"})
        combat_feel.confirm_player_hit(attacker, victim, 18.0, game=game)
        self.assertEqual(attacker._fps_hit, {"seq": 3, "tier": "light"})
        combat_feel.confirm_player_hit(attacker, victim, 45.0, game=game)
        self.assertEqual(attacker._fps_hit, {"seq": 4, "tier": "heavy"})
        combat_feel.confirm_player_hit(attacker, victim, 90.0, critical=True, game=game)
        self.assertEqual(attacker._fps_hit, {"seq": 5, "tier": "crit"})
        victim.alive = False
        combat_feel.confirm_player_hit(attacker, victim, 120.0, game=game)
        self.assertEqual(attacker._fps_hit, {"seq": 6, "tier": "kill"})

        sparks = list(game._hit_spark_events)
        self.assertEqual([s["tier"] for s in sparks], ["guarded", "guard_break", "light", "heavy", "crit", "kill"])
        self.assertTrue(all(0.0 <= s["seed"] <= 1.0 for s in sparks))

        # Melee guarded contact emits guarded confirmation
        melee_attacker = _dummy_actor()
        opponent = SimpleNamespace(
            identifier="boss-sukuna",
            alive=True,
            hp=800.0,
            _active_counter=SimpleNamespace(damage_mult=0.0, punish_window=0.8, counter_damage=0.0),
            _tactical_active_timer=0.5,
        )
        res = melee_combos.resolve_melee_contact(
            SimpleNamespace(elapsed=2.0), melee_attacker, opponent, (1.0, 1.5, 0.0)
        )
        self.assertEqual(res["reason"], "guarded")
        self.assertEqual(melee_attacker._fps_hit, {"seq": 1, "tier": "guarded"})

    # ------------------------------------------------------------------
    # Pillar 3: THE FINALS + Live Bridge Telemetry Serialization
    # ------------------------------------------------------------------
    def test_pillar3_bridge_serializes_parkour_collapse_events_and_hit_sparks(self):
        bridge = ArenaBridge("shibuya_scramble")
        try:
            gojo = next(a for a in bridge.game.roster.actors.values() if a.preset == "gojo_satoru")
            sukuna = next(a for a in bridge.game.roster.actors.values() if a.preset == "ryomen_sukuna")
            gojo._player_controlled = True
            gojo._parkour = parkour.Motion("wall_run", (0.0, -19.2), wall=(1.0, 0.0), chain=2)
            parkour._emit_event(gojo, "wall_run", speed=19.2, chain=2)

            snap0 = bridge.public_state()
            self.assertEqual(snap0["collapse_events"], [])
            self.assertEqual(snap0["hit_sparks"], [])
            actor_snap = next(a for a in snap0["actors"] if a["id"] == gojo.identifier)
            self.assertEqual(actor_snap["locomotion_mode"], "wall_run")
            self.assertEqual(actor_snap["parkour_wall"], [1.0, 0.0])
            self.assertAlmostEqual(actor_snap["parkour_speed"], 19.2, places=1)
            self.assertEqual(actor_snap["parkour_chain"], 2)

            combat_feel.confirm_player_hit(gojo, sukuna, 40.0, guard_broken=True, game=bridge.game)
            sd.record_collapse_event(bridge.game, "tilt_start", (12.0, 4.0, -8.0), mass=120.0, voxels=48, mode="tilt_topple")
            sd.record_collapse_event(bridge.game, "shear_snap", (12.0, 4.0, -8.0), mass=120.0, voxels=48, mode="tilt_topple")
            sd.record_collapse_event(bridge.game, "heavy_impact", (15.5, 0.5, -8.0), mass=120.0, voxels=48, mode="tilt_topple")
            snap1 = bridge.public_state()
            self.assertEqual([e["kind"] for e in snap1["collapse_events"]], ["tilt_start", "shear_snap", "heavy_impact"])
            self.assertEqual(len({e["seed"] for e in snap1["collapse_events"]}), 3)
            self.assertEqual(snap1["hit_sparks"][-1]["tier"], "guard_break")
        finally:
            bridge.close()


if __name__ == "__main__":
    unittest.main()
