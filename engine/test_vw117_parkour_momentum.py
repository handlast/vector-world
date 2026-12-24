"""VW-117 continuous parkour momentum verification & counterexample suite.

Compares legacy ``v1`` (default OFF) against opt-in ``v2``
(``parkour_momentum``) across deterministic synthetic fixtures and real
Shibuya/QFRONT ``ArenaBridge`` routes without modifying existing expectations.
"""
from __future__ import annotations

import math
from types import SimpleNamespace
import unittest

import fps_street_parkour as parkour
import parkour_momentum as pm
import scene_destruction
from web_bridge import ArenaBridge
from world_game import BoxCollider


class _DummySweep:
    def __init__(self, *, radius=0.4, feet=0.0, head=1.8, ceiling=100.0):
        self.radius = radius
        self.feet = feet
        self.head = head
        self.ceiling = ceiling

    def vertical_limit(self, start_y, end_y, _xz):
        if end_y > start_y:
            return min(end_y, self.ceiling)
        return end_y


class _DummyBridge:
    def __init__(self, *, ledge_top=1.75, blocked_top=False, ceiling=100.0, graze_ratio=1.0):
        self.ledge_top = ledge_top
        self.blocked_top = blocked_top
        self.ceiling = ceiling
        self.graze_ratio = graze_ratio
        self.vec = SimpleNamespace(
            floor_height=lambda _x, _z: self.ledge_top,
            blocked=lambda _x, y, _z, radius=0.4, height=1.8: (
                self.blocked_top if y > 0.6 else True
            ),
        )
        self.game = SimpleNamespace(
            elapsed=1.0,
            collision=SimpleNamespace(vector_buildings=self.vec, mounted_macro_top=None),
            domain_manager=SimpleNamespace(is_furnace_charging=lambda _id: False),
        )
        self._walk_intent = None

    def _player_sweep(self, actor):
        return _DummySweep(feet=actor.base_y, head=actor.base_y + 1.8, ceiling=self.ceiling)

    def _move_player(self, actor, dx, dz, *, slide=False):
        actor.anchor = (actor.anchor[0] + dx * self.graze_ratio, actor.anchor[1] + dz * self.graze_ratio)
        return self.graze_ratio < 0.999


def _dummy_actor(*, v2=False):
    return SimpleNamespace(
        identifier="gojo_test",
        preset="gojo_satoru",
        alive=True,
        anchor=(0.0, 0.0),
        base_y=0.0,
        size=1.0,
        center_height=0.9,
        _jump_vy=0.0,
        _shift_mode="sprint",
        _shift_down_at=0.0,
        _traverse_in_air=False,
        _parkour_airborne=False,
        _parkour=None,
        _wall_time=0.0,
        _wall_kicks=0,
        _recoil_timer=0.0,
        knockback_vel=(0.0, 0.0),
        _parkour_momentum_v2=v2,
    )


class ParkourMomentumUnitAndCounterexamples(unittest.TestCase):
    def test_default_is_off(self):
        self.assertFalse(pm.DEFAULT_ENABLED)
        bare = SimpleNamespace()
        self.assertFalse(pm.is_enabled(bare))
        opted_in = SimpleNamespace(_parkour_momentum_v2=True)
        self.assertTrue(pm.is_enabled(opted_in))

    def test_counterexample_reversed_landing_carry_fails_v1_and_fixed_v2(self):
        bridge = _DummyBridge()
        orig_grounded = parkour.vt.is_grounded
        try:
            parkour.vt.is_grounded = lambda _g, _a: True

            # Legacy v1 grants a boosted backward jump from scalar landing speed.
            a1 = _dummy_actor(v2=False)
            a1._parkour_land_at = bridge.game.elapsed - 0.05
            a1._parkour_land_vel = (19.5, 0.0)
            a1._parkour_land_chain = 2
            mode1, err1 = parkour.request(bridge, a1, "jump", (-1.0, 0.0))
            self.assertIsNone(err1)
            self.assertEqual(mode1, "jump")
            v1_speed = math.hypot(*a1._parkour.velocity)
            self.assertGreater(v1_speed, parkour.SPRINT + 2.0, "Expected legacy v1 scalar carry bug")

            # Candidate v2 rejects opposite-direction carry and uses base sprint speed.
            a2 = _dummy_actor(v2=True)
            a2._parkour_land_at = bridge.game.elapsed - 0.05
            a2._parkour_land_vel = (19.5, 0.0)
            a2._parkour_land_chain = 2
            mode2, err2 = parkour.request(bridge, a2, "jump", (-1.0, 0.0))
            self.assertIsNone(err2)
            self.assertEqual(mode2, "jump")
            v2_speed = math.hypot(*a2._parkour.velocity)
            self.assertAlmostEqual(v2_speed, parkour.SPRINT, places=4)
            self.assertEqual(a2._parkour.chain, 0)
        finally:
            parkour.vt.is_grounded = orig_grounded

    def test_counterexample_skill_knockback_interrupts_active_slide_only_in_v2(self):
        bridge = _DummyBridge()
        orig_grounded = parkour.vt.is_grounded
        try:
            parkour.vt.is_grounded = lambda _g, _a: True

            a1 = _dummy_actor(v2=False)
            a1._parkour = parkour.Motion("slide", (parkour.SLIDE_SPEED, 0.0), chain=1)
            a1.knockback_vel = (5.0, 0.0)
            parkour.advance(bridge, a1, (1.0, 0.0), True, 1 / 60)
            self.assertIsNotNone(a1._parkour, "Expected legacy v1 to ignore active knockback")

            a2 = _dummy_actor(v2=True)
            a2._parkour = parkour.Motion("slide", (parkour.SLIDE_SPEED, 0.0), chain=1)
            a2.knockback_vel = (5.0, 0.0)
            consumed = parkour.advance(bridge, a2, (1.0, 0.0), True, 1 / 60)
            self.assertFalse(consumed)
            self.assertIsNone(a2._parkour)
            diag = pm.diagnostics(a2)
            self.assertEqual(diag[-1]["event"], "interrupt")
            self.assertEqual(diag[-1]["reason"], "skill_knockback")
        finally:
            parkour.vt.is_grounded = orig_grounded

    def test_counterexample_perpendicular_wall_attach_rejected(self):
        ok, _ = pm.wall_attach_eligible((0.0, -1.0), (0.0, -1.0))
        self.assertFalse(ok)
        ok_diag, sign = pm.wall_attach_eligible((0.8, -0.6), (0.0, -1.0))
        self.assertTrue(ok_diag)
        self.assertEqual(sign, 1.0)

    def test_counterexample_mantle_ceiling_blocks_v2_not_v1(self):
        bridge = _DummyBridge(ledge_top=1.75, blocked_top=False, ceiling=100.0)
        orig_grounded = parkour.vt.is_grounded
        orig_touch = parkour._touch
        try:
            parkour.vt.is_grounded = lambda _g, _a: False
            parkour._touch = lambda *_a, **_kw: False

            a1 = _dummy_actor(v2=False)
            a1.base_y = 0.25
            self.assertEqual(parkour.request(bridge, a1, "jump", (1.0, 0.0))[0], "mantle")

            a2 = _dummy_actor(v2=True)
            a2.base_y = 0.25
            self.assertEqual(parkour.request(bridge, a2, "jump", (1.0, 0.0))[0], "mantle")

            # Lower ceiling mid-mantle so lifting to 1.75 would clip through.
            bridge.ceiling = 0.55
            parkour.advance(bridge, a1, (1.0, 0.0), True, 0.08)
            self.assertGreater(a1.base_y, 0.55, "Expected legacy v1 to clip above lowered ceiling")

            parkour.advance(bridge, a2, (1.0, 0.0), True, 0.08)
            self.assertEqual(a2._parkour.mode, "jump")
            self.assertLessEqual(a2.base_y, 0.55)
            self.assertEqual(pm.diagnostics(a2)[-1]["reason"], "mantle_blocked")
        finally:
            parkour.vt.is_grounded = orig_grounded
            parkour._touch = orig_touch

    def test_jump_input_buffer_consumes_on_landing(self):
        bridge = _DummyBridge(ledge_top=None)
        a = _dummy_actor(v2=True)
        orig_grounded = parkour.vt.is_grounded
        try:
            parkour.vt.is_grounded = lambda _g, _a: False
            mode, err = parkour.request(bridge, a, "jump", (1.0, 0.0))
            self.assertIsNone(mode)
            self.assertEqual(err, "airborne")
            self.assertEqual(pm.diagnostics(a)[-1]["event"], "buffer_queued")

            bridge.game.elapsed += 0.06
            parkour.vt.is_grounded = lambda _g, _a: True
            consumed = parkour.advance(bridge, a, (1.0, 0.0), True, 1 / 60)
            self.assertTrue(consumed)
            self.assertEqual(a._parkour.mode, "jump")
            self.assertEqual(pm.diagnostics(a)[-1]["event"], "buffer_consumed")
        finally:
            parkour.vt.is_grounded = orig_grounded

    def test_coyote_time_allows_brief_ledge_jump_once(self):
        bridge = _DummyBridge(ledge_top=None)
        a = _dummy_actor(v2=True)
        orig_grounded = parkour.vt.is_grounded
        try:
            parkour.vt.is_grounded = lambda _g, _a: True
            parkour.advance(bridge, a, (1.0, 0.0), True, 1 / 60)

            bridge.game.elapsed += 0.05
            parkour.vt.is_grounded = lambda _g, _a: False
            mode, err = parkour.request(bridge, a, "jump", (1.0, 0.0))
            self.assertIsNone(err)
            self.assertEqual(mode, "jump")
            self.assertEqual(pm.diagnostics(a)[-1]["reason"], "coyote")

            # Cannot coyote twice after launching airborne.
            mode2, err2 = parkour.request(bridge, a, "jump", (1.0, 0.0))
            self.assertIsNone(mode2)
            self.assertEqual(err2, "airborne")
        finally:
            parkour.vt.is_grounded = orig_grounded

    def test_slide_graze_keeps_momentum_and_framerate_independence(self):
        orig_grounded = parkour.vt.is_grounded
        try:
            parkour.vt.is_grounded = lambda _g, _a: True
            graze_bridge = _DummyBridge(graze_ratio=0.72)
            a = _dummy_actor(v2=True)
            graze_bridge._walk_intent = (a, (1.0, 0.0), True)
            self.assertEqual(parkour.request(graze_bridge, a, "slide", (1.0, 0.0))[0], "slide")
            parkour.advance(graze_bridge, a, (1.0, 0.0), True, 1 / 60)
            self.assertIsNotNone(a._parkour)
            self.assertEqual(a._parkour.mode, "slide")

            # Compare 30 Hz, 60 Hz, 120 Hz slide distance over 0.4s.
            distances = {}
            for fps in (30, 60, 120):
                b = _DummyBridge(graze_ratio=1.0)
                act = _dummy_actor(v2=True)
                b._walk_intent = (act, (1.0, 0.0), True)
                parkour.request(b, act, "slide", (1.0, 0.0))
                dt = 1.0 / fps
                for _ in range(int(round(0.4 * fps))):
                    parkour.advance(b, act, (1.0, 0.0), True, dt)
                    b.game.elapsed += dt
                distances[fps] = act.anchor[0]
            self.assertLess(abs(distances[30] - distances[120]), 0.15, f"FPS drift: {distances}")
            self.assertLess(abs(distances[60] - distances[120]), 0.08, f"FPS drift: {distances}")
        finally:
            parkour.vt.is_grounded = orig_grounded

    def test_diagnostic_ring_is_bounded(self):
        a = _dummy_actor(v2=True)
        for i in range(120):
            pm._record(a, i * 0.01, "enter", None, "jump")
        self.assertEqual(len(pm.diagnostics(a)), pm.DEFAULT_CONFIG.diagnostic_ring_size)


class ShibuyaQFrontABRouteTests(unittest.TestCase):
    def _run_qfront_route(self, *, v2: bool, ward: bool = True, destroy_wall: bool = False):
        bridge = ArenaBridge("shibuya_ward_2025" if ward else "shibuya_scramble", materials1024=True)
        try:
            other = bridge._duelist("ryomen_sukuna")
            other.anchor = (45.0, 45.0)
            other.freeze_remaining = 60.0
            a = bridge._duelist("gojo_satoru")
            a._parkour_momentum_v2 = v2
            a.anchor, a.base_y = (-9.0, -29.4), 0.0
            cmd = dict(
                type="player_control",
                active=True,
                actor_id=a.identifier,
                view="first_person",
                yaw=-math.pi / 2,
                pitch=0.0,
                forward=1.0,
                strafe=0.0,
                continuous_walk=True,
                shift_held=True,
            )
            bridge.apply_live_command({**cmd, "type": "player_shift", "phase": "down"})

            def walk(frames):
                for i in range(frames):
                    if i % 2 == 0:
                        bridge.apply_live_command(cmd)
                    bridge.advance(1 / 60)

            walk(9)
            j_res = bridge.apply_live_command({**cmd, "type": "player_traverse", "action": "jump"})
            walk(9)
            attached_wall = a._parkour.wall if a._parkour else None
            attached_speed = math.hypot(*a._parkour.velocity) if a._parkour else 0.0
            attached_y = float(a.base_y)

            if destroy_wall:
                bridge.vector_frame(force_full=True)
                erased = scene_destruction.destroy(
                    bridge.game,
                    "erase",
                    (a.anchor[0], 2.0, -30.6),
                    4.0,
                    strength=2.0,
                    deform_ground=False,
                )
                bridge.vector_frame()
                k_res = bridge.apply_live_command({**cmd, "type": "player_traverse", "action": "jump"})
                walk(4)
                return {
                    "jump": j_res,
                    "attached_wall": attached_wall,
                    "erased": erased,
                    "kick": k_res,
                    "post_wall": a._parkour.wall if a._parkour else None,
                    "diag_count": len(pm.diagnostics(a)),
                }

            x0, z0 = a.anchor
            k_res = bridge.apply_live_command({**cmd, "type": "player_traverse", "action": "jump"})
            walk(10)
            return {
                "jump": j_res,
                "attached_wall": attached_wall,
                "attached_speed": round(attached_speed, 3),
                "attached_y": round(attached_y, 3),
                "kick": k_res,
                "dx": round(a.anchor[0] - x0, 3),
                "dz": round(a.anchor[1] - z0, 3),
                "diag_count": len(pm.diagnostics(a)),
            }
        finally:
            bridge.close()

    def test_ab_qfront_south_wall_route_matches_and_preserves_momentum(self):
        v1 = self._run_qfront_route(v2=False, ward=True)
        v2 = self._run_qfront_route(v2=True, ward=True)
        self.assertEqual(v1["attached_wall"], (0.0, -1.0))
        self.assertEqual(v2["attached_wall"], (0.0, -1.0))
        self.assertEqual(v1["kick"]["mode"], "wall_jump")
        self.assertEqual(v2["kick"]["mode"], "wall_jump")
        self.assertGreater(v2["dx"], 2.0)
        self.assertGreater(v2["dz"], 2.0)
        self.assertAlmostEqual(v1["attached_speed"], v2["attached_speed"], places=2)
        self.assertEqual(v1["diag_count"], 0)
        self.assertGreater(v2["diag_count"], 0)

    def test_v2_destroyed_qfront_wall_revokes_support(self):
        res = self._run_qfront_route(v2=True, ward=False, destroy_wall=True)
        self.assertGreater(res["erased"], 0)
        self.assertEqual(res["kick"]["reason"], "no_wall")
        self.assertIsNone(res["post_wall"])

    def test_v2_alley_opposite_wall_chain_and_kick_cap(self):
        bridge = ArenaBridge("shibuya_scramble", materials1024=True)
        try:
            other = bridge._duelist("ryomen_sukuna")
            other.anchor = (45.0, 45.0)
            other.freeze_remaining = 60.0
            a = bridge._duelist("gojo_satoru")
            a._parkour_momentum_v2 = True
            a.anchor, a.base_y = (-16.0, -2.28), 0.0
            cmd = dict(
                type="player_control",
                active=True,
                actor_id=a.identifier,
                view="first_person",
                yaw=-math.pi / 2,
                pitch=0.0,
                forward=1.0,
                strafe=0.0,
                continuous_walk=True,
                shift_held=True,
            )
            bridge.apply_live_command({**cmd, "type": "player_shift", "phase": "down"})

            def walk(frames):
                for i in range(frames):
                    if i % 2 == 0:
                        bridge.apply_live_command(cmd)
                    bridge.advance(1 / 60)

            walk(14)
            walls = [BoxCollider(0.0, z, 24.0, 1.0, "macro-building", height=10.0) for z in (-4.0, 4.0)]
            rows = [(q.x, q.z, q.half_width * 2, q.half_depth * 2) for q in walls]
            district = SimpleNamespace(all_by_chunk={0: rows}, collision_group=lambda *a, **kw: walls)
            bridge.game.collision.set_streamed_colliders(walls, district=district)

            self.assertTrue(bridge.apply_live_command({**cmd, "type": "player_traverse", "action": "jump"})["ok"])
            walk(8)
            self.assertEqual(a._parkour.wall, (0.0, -1.0))
            self.assertEqual(bridge.apply_live_command({**cmd, "type": "player_traverse", "action": "jump"})["mode"], "wall_jump")
            walk(26)
            self.assertEqual(a._parkour.wall, (0.0, 1.0))
            self.assertEqual(bridge.apply_live_command({**cmd, "type": "player_traverse", "action": "jump"})["mode"], "wall_jump")
            walk(26)
            self.assertEqual(a._wall_kicks, 2)
            self.assertIsNone(a._parkour.wall)
            self.assertFalse(bridge.apply_live_command({**cmd, "type": "player_traverse", "action": "jump"})["ok"])
        finally:
            bridge.close()


class AuthoritativeParkourInputs(unittest.TestCase):
    """No scripted poses/support or fabricated contact. Press keys from stock spawn."""
    def _spawn(self):
        b = ArenaBridge("shibuya_scramble", materials1024=True)
        self.addCleanup(b.close)
        a = b._duelist("gojo_satoru")
        a._parkour_momentum_v2 = True
        b._duelist("ryomen_sukuna").freeze_remaining = 60.
        command = dict(type="player_control", active=True, actor_id=a.identifier,
                       view="first_person", yaw=-math.pi/2, pitch=0., forward=0.,
                       strafe=0., continuous_walk=True, shift_held=False)
        def send(**changes):
            return b.apply_live_command({**command, **changes})
        return b, a, command, send

    def test_spawn_fall_buffer_requires_authority_even_without_motion(self):
        for hz, case in ((30,"allowed"), (60,"allowed"), (120,"allowed"),
                         (60,"blur"), (60,"cast")):
            with self.subTest(hz=hz, case=case):
                b, a, _, send = self._spawn()
                dt = 1/hz
                # The stock spawn descends from above the road. Don't synthesize a Motion.
                for _ in range(2*hz):
                    send()
                    if getattr(a, "_jump_vy", 0.) < -1 and .15 < a.base_y < .85:
                        break
                    b.advance(dt)
                else:
                    self.fail("spawn never entered airborne window")
                self.assertIsNone(getattr(a, "_parkour", None))
                self.assertEqual(send(type="player_traverse", action="jump")["reason"], "airborne")
                self.assertEqual(pm.diagnostics(a)[-1]["event"], "buffer_queued")
                if case == "blur":
                    self.assertTrue(send(type="player_shift", phase="cancel")["ok"])
                if case == "cast":
                    skill = send(skill_key="2")
                    self.assertTrue(skill["ok"])
                    self.assertEqual(skill["skill"], "reversal_red")
                    self.assertEqual(b.director.active_chant.caster_id, a.identifier)
                heights = []
                for _ in range(round(.35*hz)):
                    send()
                    b.advance(dt)
                    heights.append(float(a.base_y))
                consumed = [e for e in pm.diagnostics(a) if e["event"] == "buffer_consumed"]
                self.assertEqual(len(consumed), int(case == "allowed"))
                if case == "allowed":
                    self.assertGreater(max(heights), 1.0)
                else:
                    self.assertLess(abs(heights[-1]), .10)
                if case == "cast":
                    self.assertTrue(any(e["reason"]=="committed" for e in pm.diagnostics(a)))
                b.close()  # release each large scene before the next subtest

    def test_live_headroom_checks_real_vector_not_an_actor_pose(self):
        from test_vertical_traversal import VerticalTraversalTest
        b, a, _, send = self._spawn()
        for _ in range(55):
            send()
            b.advance(1/60)
        self.assertTrue(parkour.vt.is_grounded(b.game, a))
        head = b._player_sweep(a).head
        # Existing real VEC1 geometry fixture; move one ceiling vector, never the player.
        with VerticalTraversalTest.ceiling(SimpleNamespace(bridge=b,game=b.game), a, head+.35) as i:
            self.assertEqual(send(type="player_traverse", action="jump")["reason"], "low_ceiling")
            active = b.game.rasterizer.active
            was = bool(active[i])
            try:
                active[i] = False
                self.assertEqual(send(type="player_traverse", action="jump")["mode"], "jump")
                b.advance(1/60)
                self.assertGreater(a._jump_vy, 0.)
            finally:
                active[i] = was

    def test_real_landing_and_same_direction_relaunch_keep_chain(self):
        b, a, p, send = self._spawn()
        def steps(n,dt=1/60):
            for _ in range(n):
                send()
                b.advance(dt)
        steps(50)  # settle naturally; never assign actor position or velocity
        p.update(forward=1., shift_held=True)
        self.assertTrue(send(type="player_shift", phase="down")["ok"])
        steps(14)
        self.assertEqual(send(type="player_traverse", action="slide")["mode"], "slide")
        steps(4)
        self.assertEqual(send(type="player_traverse", action="jump")["mode"], "jump")
        original_chain = a._parkour.chain
        for _ in range(90):
            steps(1)
            if any(e["to_mode"]=="land" for e in pm.diagnostics(a)):
                break
        self.assertTrue(parkour.vt.is_grounded(b.game, a))
        self.assertEqual(a._parkour_land_chain, original_chain)
        self.assertGreater(math.hypot(*a._parkour_land_vel), parkour.SPRINT)
        self.assertEqual(send(type="player_traverse", action="jump")["mode"], "jump")
        self.assertEqual(a._parkour.chain, original_chain + 1)
        self.assertGreater(a._jump_vy, 0.)


if __name__ == "__main__":
    unittest.main()
