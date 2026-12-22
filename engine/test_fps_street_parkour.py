"""Reproducible, command-level routes with live collision and vertical physics."""

import math
from types import SimpleNamespace
import unittest

import fps_street_parkour as parkour
import scene_destruction
from web_bridge import ArenaBridge
from world_game import BoxCollider


class FirstPersonStreetParkour(unittest.TestCase):
    def spawn(self, x=-9., z=-29.4, *, ward=False, runup=14):
        b = self.bridge = ArenaBridge("shibuya_ward_2025" if ward else "shibuya_scramble",
                                      materials1024=True)
        self.addCleanup(b.close)
        other = b._duelist("ryomen_sukuna")
        other.anchor = (45., 45.)
        other.freeze_remaining = 60.
        a = self.actor = b._duelist("gojo_satoru")
        a.anchor, a.base_y = (x, z), 0.
        self.cmd = dict(type="player_control", active=True, actor_id=a.identifier,
                        view="first_person", yaw=-math.pi/2, pitch=0., forward=1.,
                        strafe=0., continuous_walk=True, shift_held=True)
        self.shift("down")
        self.walk(runup)
        self.assertEqual(a._shift_mode, "sprint")
        return a

    def walk(self, frames):
        for i in range(frames):
            if i % 2 == 0:
                self.bridge.apply_live_command(self.cmd)
            self.bridge.advance(1/60)

    def shift(self, phase):
        return self.bridge.apply_live_command({**self.cmd, "type":"player_shift", "phase":phase})

    def action(self, action="jump"):
        return self.bridge.apply_live_command({**self.cmd, "type":"player_traverse", "action":action})

    def test_ward_qfront_south_kick_keeps_tangent_and_one_dash(self):
        # Launch before the faster approach reaches QFRONT's chamfer.
        a = self.spawn(ward=True, runup=9)
        self.assertEqual(self.action()["mode"], "jump")
        self.assertEqual(self.action()["reason"], "airborne")
        self.walk(9)
        self.assertEqual(a._parkour.wall, (0., -1.))
        self.assertEqual(a._parkour.velocity, (parkour.WALL_SPEED, 0.))
        self.assertGreater(a.base_y, .75)
        x, z = a.anchor
        self.assertEqual(self.action()["mode"], "wall_jump")
        self.assertFalse(self.action()["ok"])
        self.walk(10)
        self.assertGreater(a.anchor[0]-x, 2.)
        self.assertGreater(a.anchor[1]-z, 2.)
        self.assertEqual(self.shift("up")["triggered"], "release_hold")
        self.assertEqual(self.action("dash")["triggered"], "air_dash")
        self.assertEqual(self.action("dash")["reason"], "air_dash_spent")
        self.cmd["shift_held"] = False
        self.walk(42)
        self.assertFalse(a._air_dash_used)
        self.assertEqual(self.action("dash")["reason"], "dash_cooldown")

    def test_ward_sprint_jump_without_authored_floor_does_not_end_simulation(self):
        # The street can use analytic ground while the mantle probe has no
        # vector tile at all. Its missing sample is not a zero-height ledge.
        a = self.spawn(-28., 80., ward=True)
        game = self.bridge.game
        self.assertIsNone(game.collision.vector_buildings.floor_height(*a.anchor))
        self.assertEqual(self.action()["mode"], "jump")
        self.walk(80)
        self.assertIs(game, self.bridge.game)
        self.assertGreater(a.anchor[0], -20.)
        self.assertAlmostEqual(a.base_y, game.collision.support_height(a.anchor[0], a.base_y, a.anchor[1]), delta=.06)
        self.assertFalse(getattr(a, "_traverse_in_air", False))

    def test_absent_vector_ledge_may_still_have_a_mounted_macro(self):
        vec = SimpleNamespace(floor_height=lambda x,z: None)
        collision = SimpleNamespace(mounted_macro_top=lambda x,z,margin: None)
        g = SimpleNamespace(collision=collision)
        self.assertIsNone(parkour._ledge_top(g, vec, 0, 0, .3))
        collision.mounted_macro_top = lambda x,z,margin: 5.75
        self.assertEqual(parkour._ledge_top(g, vec, 0, 0, .3), 5.75)

    def test_split_controls_reject_old_dash_and_traversal_packets(self):
        a = self.spawn(-13., 0.)
        self.shift("up")
        before = a.anchor
        self.shift("down")
        self.assertEqual(self.shift("up")["triggered"], "release_hold")
        self.assertEqual(a.anchor, before)
        for legacy in [{"type":"player_dash"}, {"type":"player_control", "dash":True},
                       {"type":"player_traverse"}]:
            self.assertFalse(self.bridge.apply_live_command({**self.cmd, **legacy})["ok"])
            self.assertEqual(a.anchor, before)
        self.assertEqual(self.action("dash")["triggered"], "ground_dash")
        self.assertEqual(self.action("dash")["reason"], "dash_cooldown")

    def test_falling_approach_requires_a_live_wall_and_held_sprint(self):
        a = self.spawn()
        a.base_y, a._jump_vy = 2., -3.
        self.walk(1)
        self.assertEqual(a._parkour.wall, (0., -1.))
        self.assertEqual(self.shift("up")["triggered"], "release_hold")
        self.cmd["shift_held"] = False
        self.walk(3)
        self.assertIsNone(a._parkour.wall)

    def test_removed_qfront_voxels_revoke_running_and_kick(self):
        a = self.spawn()
        self.action()
        self.walk(7)
        self.assertEqual(a._parkour.mode, "wall_run")
        b = self.bridge
        b.vector_frame(force_full=True)
        self.assertGreater(scene_destruction.destroy(
            b.game, "erase", (a.anchor[0], 2., -30.6), 4., strength=2., deform_ground=False), 0)
        b.vector_frame()
        self.assertEqual(self.action()["reason"], "no_wall")
        self.walk(4)
        self.assertIsNone(a._parkour.wall)

    def alley(self, *, closed=False):
        """Known 6m alley, mounted through the normal district collider API."""
        a = self.spawn(-16., -2.28)
        walls = [BoxCollider(0., z, 24., 1., "macro-building", height=10.) for z in (-4.,4.)]
        if closed:
            walls.append(BoxCollider(-8., 0., 1., 3., "macro-building", height=10.))
        rows = [(q.x, q.z, q.half_width*2, q.half_depth*2) for q in walls]
        district = SimpleNamespace(all_by_chunk={0:rows}, collision_group=lambda *a, **kw: walls)
        self.bridge.game.collision.set_streamed_colliders(walls, district=district)
        self.assertTrue(self.action()["ok"])
        self.walk(8)
        self.assertEqual(a._parkour.wall, (0.,-1.))
        return a

    def test_chain_to_opposite_wall_no_dash_reset_and_no_permanent_hold(self):
        a = self.alley()
        a._air_dash_used = True
        self.assertEqual(self.action()["mode"], "wall_jump")
        self.walk(26)
        self.assertEqual(a._parkour.wall, (0.,1.))
        self.assertTrue(a._air_dash_used)
        self.assertLessEqual(a.anchor[1], 2.5)
        self.walk(70)
        self.assertNotEqual(getattr(a._parkour, "mode", ""), "wall_run")
        self.assertLessEqual(a._wall_time, 2*parkour.WALL_SECONDS+.017)

    def test_two_kicks_cannot_farm_height_between_tight_walls(self):
        a = self.alley()
        self.assertEqual(self.action()["mode"], "wall_jump")
        self.walk(26)
        self.assertEqual(self.action()["mode"], "wall_jump")
        self.walk(26)
        self.assertEqual(a._wall_kicks, 2)
        self.assertIsNone(a._parkour.wall)
        self.assertFalse(self.action()["ok"])

    def test_alley_dead_end_stops_instead_of_crossing_corner(self):
        a = self.alley(closed=True)
        self.walk(12)
        self.assertLess(a.anchor[0], -9.)
        self.assertIsNone(a._parkour.wall)
        self.assertFalse(self.action()["ok"])

    def test_slide_lowers_sight_keeps_body_and_carries_into_jump(self):
        a = self.spawn(-13., 0.)
        dims = self.bridge._body_dims
        eye, *body = dims(a)
        self.assertEqual(self.action("slide")["mode"], "slide")
        self.walk(10)
        self.assertLess(dims(a)[0], eye*.8)
        sight = self.bridge._fps_aim(a, self.cmd)
        self.assertAlmostEqual(sight.origin[1], a.base_y + dims(a)[0])
        self.assertAlmostEqual(sight.direction[0], 1.)
        self.assertAlmostEqual(sight.direction[1], 0.)
        self.assertEqual(list(dims(a)[1:]), body)
        self.assertFalse(self.action("slide")["ok"])
        self.assertEqual(self.action()["mode"], "jump")
        self.assertGreater(a._parkour.velocity[0], parkour.SPRINT)
        self.walk(9)
        self.assertEqual(dims(a)[0], eye)
        self.assertFalse(self.action("slide")["ok"])

    def test_releasing_lease_or_switching_owner_cannot_move_stale_player(self):
        a = self.spawn()
        self.action()
        self.walk(8)
        pos = a.anchor
        self.bridge.advance(.12)
        self.assertIsNone(a._parkour)
        self.assertEqual(pos, a.anchor)
        self.bridge.apply_live_command({**self.cmd, "active":False})
        self.assertEqual(self.action()["reason"], "not_controlled")
