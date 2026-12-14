"""Gameplay collision contacts, not pristine facade meshes or decorative skyline."""
import math
import unittest
from unittest.mock import patch

import scene_destruction
import vertical_traversal as vt
from web_bridge import ArenaBridge


class LiveClimbContacts(unittest.TestCase):
    def spawn(self, scene):
        b = self.bridge = ArenaBridge(scene, materials1024=True)
        self.addCleanup(b.close)
        other = b._duelist("ryomen_sukuna")
        other.anchor = (45., 45.)
        other.freeze_remaining = 60.
        self.actor = b._duelist("gojo_satoru")
        self.game = b.game

    def climb(self, direction, height):
        a, b = self.actor, self.bridge
        cmd = dict(type="player_control", actor_id=a.identifier, active=True, view="first_person",
                   yaw=math.atan2(-direction[0], -direction[1]), pitch=0., forward=1., strafe=0.,
                   continuous_walk=True, shift_held=True)
        b.apply_command({**cmd, "type": "player_shift", "phase": "down"})
        self.game.elapsed += .20  # Already holding when pressing forward
        for tick in range(420):
            if tick * 100 % 270 < 100:
                b.apply_command(cmd)
            before = a.base_y
            b.advance(1/60)
            self.assertLessEqual(a.base_y - before, vt.CLIMB_SPEED/60 + .001)
            if abs(a.base_y - height) < .01 and a._shift_mode == "sprint":
                break
        self.assertAlmostEqual(a.base_y, height, places=3)
        up = b.apply_command({**cmd, "type": "player_shift", "phase": "up"})
        self.assertEqual(up["triggered"], "release_hold")
        for _ in range(15):
            b.advance(1/60)
        self.assertAlmostEqual(a.base_y, height, places=3)
        self.assertTrue(vt.is_grounded(self.game, a))

    def test_survey_chamfer_after_a_real_breach_in_the_same_facade(self):
        self.spawn("shibuya_scramble")
        b, a, g = self.bridge, self.actor, self.game
        a.anchor, a.base_y = (0., 0.), 0.
        direction = (-.5, -math.sqrt(.75))
        sweep = b._player_sweep(a)
        contact, blocked = sweep.resolve(a.anchor, tuple(60*d for d in direction))
        self.assertTrue(blocked)
        a.anchor = contact  # QFRONT bevel: old single-point probe overshot the corner.
        self.assertTrue(vt._wall_ahead(g, a, direction, sweep))
        b.vector_frame(force_full=True)
        impact = (-9., .6, -30.6)
        self.assertGreater(scene_destruction.destroy(
            g, "erase", impact, 4., strength=2., deform_ground=False), 0)
        b.vector_frame()
        self.assertFalse(g.collision.blocked_3d(*impact))
        a.anchor = (-9., -29.1)
        self.assertFalse(vt._wall_ahead(g, a, (0., -1.), sweep))
        a.anchor = contact
        self.assertTrue(vt._wall_ahead(g, a, direction, sweep))
        self.assertFalse(vt._wall_ahead(g, a, tuple(-d for d in direction), sweep))
        self.climb(direction, 45.9)

    def test_a_wall_claimed_by_destruction_is_not_a_handhold(self):
        self.spawn("shibuya_scramble")
        a, g = self.actor, self.game
        a.anchor, a.base_y = (-12.6, -28.), 0.
        sweep = self.bridge._player_sweep(a)
        self.assertTrue(vt._wall_ahead(g, a, (0., -1.), sweep))
        # A detached piece can remain solid/visible at its old position
        # until the next simulation tick, but it no longer supports a grip.
        g._destruction_claimed[:] = True
        self.assertFalse(vt._wall_ahead(g, a, (0., -1.), sweep))

    @patch.dict("os.environ", VECTOR_TOKYO_SURVEY="")
    def test_mounted_macro_wall_climbs_but_breached_or_retired_wall_does_not(self):
        self.spawn("tokyo_10km")
        b, a, c = self.bridge, self.actor, self.game.collision
        box = next(q for q in c.colliders if q.label == "macro-building" and q.x == 580.)
        edge = box.x - box.half_width
        a.anchor, a.base_y = (edge - 4., box.z), 0.
        b._sync_macro_streamer()
        self.climb((1., 0.), box.height)
        a.anchor, a.base_y = (edge - .6, box.z), 0.
        sweep = b._player_sweep(a)
        self.assertTrue(vt._wall_ahead(self.game, a, (1., 0.), sweep))
        c.breach_colliders_near(edge, box.z, 1.)
        self.assertFalse(vt._wall_ahead(self.game, a, (1., 0.), sweep))
        c.breached_colliders.clear()
        _, boxes = b._macro_streamer.update_focus(-3500., -3500., type(box))
        c.set_streamed_colliders(boxes, district=b._macro_streamer)
        self.assertFalse(vt._wall_ahead(self.game, a, (1., 0.), sweep))
