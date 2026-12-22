"""A body hit has no terrain contact; a real missing floor must still let you fall."""
import math
import struct
import unittest

import numpy as np

import scene_destruction
from web_bridge import ArenaBridge, VEC1_MAGIC


def full_environment(bridge):
    data = bridge.vector_frame(force_full=True, include_actors=False)
    magic, flags, n, changed, actors, _ = struct.unpack_from('<6I', data)
    assert magic == VEC1_MAGIC and flags & 1 and n == changed and actors == 0
    return (np.frombuffer(data, dtype='<f4', count=n*3, offset=24).reshape(n, 3),
            np.frombuffer(data, dtype='<u4', count=n, offset=24+12*n) >> 24)


class MeleeFloorAuthority(unittest.TestCase):
    def test_black_flash_actor_contact_preserves_street_and_upper_floor(self):
        for x, z, top in [(-7., 0., 0.), (-23., -46., 3.6)]:
            with self.subTest(y=top):
                b = ArenaBridge("shibuya_ward_2025", materials1024=True)
                try:
                    g = b.game
                    a, t = b._duelist("gojo_satoru"), b._duelist("ryomen_sukuna")
                    a.anchor, t.anchor = (x, z), (x+2., z)
                    a.base_y = t.base_y = top
                    cmd = dict(actor_id=a.identifier, view="first_person", yaw=-math.pi/2, pitch=0.)
                    self.assertTrue(b.apply_live_command(dict(cmd, type="player_control", active=True))["ok"])
                    t._player_controlled = True  # isolate opponent input, not collision or gravity
                    scene_destruction._ensure_state(g)
                    before = full_environment(b)
                    hp = t.hp
                    a._force_next_black_flash = True  # deterministic RNG, not a synthetic hit
                    hit = b.apply_live_command(dict(cmd, type="player_attack"))
                    self.assertTrue(hit.get("black_flash"), hit)
                    self.assertEqual(hit["target"], t.identifier)
                    self.assertEqual(hp-t.hp, hit["damage"])
                    self.assertGreater(hit["damage"], 26.)
                    self.assertEqual(g.combat_feel.hitstop_kind, "black_flash")
                    self.assertGreater(t._jump_vy, 0.)
                    after = full_environment(b)
                    for old, new in zip(before, after):
                        np.testing.assert_array_equal(new, old)
                    def floor(actor):
                        return g.collision.support_height(actor.anchor[0], actor.base_y, actor.anchor[1])
                    for _ in range(60):
                        b.advance(1/60)
                        self.assertGreaterEqual(a.base_y, top-0.06)
                        self.assertGreaterEqual(t.base_y, top-0.06)
                    self.assertAlmostEqual(floor(a), top, delta=.06)
                    self.assertAlmostEqual(floor(t), top, delta=.06)
                    self.assertIs(g, b.game)
                    if top > 0:
                        # Destruction authority still removes genuine floor supports.
                        scene_destruction.destroy(g, "erase", (x,top-.15,z), 4.,
                                                  strength=2., deform_ground=False)
                        for _ in range(90):
                            b.advance(1/60)
                        self.assertLess(a.base_y, top-1.)
                        self.assertAlmostEqual(a.base_y, floor(a), delta=.08)
                finally:
                    b.close()
