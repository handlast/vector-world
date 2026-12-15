"""Exercise the same vector-floor and actor snapshots as the browser."""
import unittest
from unittest.mock import patch

import boss_ai
import ten_shadows
from web_bridge import ArenaBridge


class SummonSupportTests(unittest.TestCase):
    def test_mahoraga_spawn_director_and_landing_respect_live_signed_floor(self):
        b = ArenaBridge("shibuya_scramble")
        self.addCleanup(b.close)
        g = b.game
        owner, enemy = (b._duelist(p) for p in (ten_shadows.SUKUNA, ten_shadows.GOJO))
        g.battle_phase = 3
        owner.ai_cast_count = 5
        owner.hp = owner.max_hp * .27
        ten_shadows.observe_hit(g, enemy, owner, "black_flash", 40)
        with patch.object(g.collision, "support_height", return_value=1.34):
            shadow = ten_shadows.release_shadow(g, owner, "mahoraga", enemy)
            self.assertIsNotNone(shadow)
            self.assertAlmostEqual(shadow.base_y, 1.34)
            b.director.step(b, .016)
            wire = next(a for a in b._serialize_actors() if a["id"] == shadow.identifier)
            self.assertAlmostEqual(wire["pos"][1], 1.34)
        # A support vanishes. Gravity must make progress through the real
        # director tick instead of having its velocity zeroed every frame.
        with patch.object(g.collision, "support_height", return_value=-.73):
            for _ in range(2):
                boss_ai._step_vertical_physics(g, shadow, .016)
                b.director.step(b, .016)
                self.assertLess(shadow._jump_vy, 0)
                self.assertGreater(shadow.base_y, 0)
            for _ in range(60):
                boss_ai._step_vertical_physics(g, shadow, .016)
                b.director.step(b, .016)
            self.assertAlmostEqual(shadow.base_y, -.73)
            self.assertEqual(shadow._jump_vy, 0)
