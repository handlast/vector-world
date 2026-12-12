"""Basic animation cycles are separate from damage, hitboxes and root motion."""
import math
from unittest import TestCase
from unittest.mock import patch

from melee_combos import BASIC_ATTACK_MOTIONS, get_melee_kit, COMBO_RESET_WINDOW
from web_bridge import ArenaBridge


class BasicAttackMotionTest(TestCase):
    def test_presentation_cycles_without_changing_hit_chain_or_attacker_position(self):
        b = ArenaBridge("shibuya_tokyo")
        self.addCleanup(b.close)
        def duel(preset, other):
            a, victim = b._duelist(preset), b._duelist(other)
            a._player_controlled = True
            victim._player_controlled = False
            a.anchor, a.base_y = (-2.,-4.), 0.
            victim.anchor, victim.base_y = (0.,-4.), 0.
            a._player_combo_at = -10.
            kit = get_melee_kit(preset)
            with patch("melee_combos._roll_passive_black_flash", return_value=False):
                for k, motion in enumerate(BASIC_ATTACK_MOTIONS[preset]):
                    victim.anchor, victim.base_y = (0.,-4.), 0.
                    hp = victim.hp
                    result = b.apply_command({"type":"player_attack","actor_id":a.identifier,
                                              "view":"first_person","yaw":-math.pi/2,"pitch":-.15})
                    self.assertTrue(result["ok"], result)
                    self.assertEqual(result["motion"], motion)
                    self.assertEqual(result["combo_step"], k % len(kit) + 1)
                    self.assertEqual(hp-victim.hp, kit[k % len(kit)].damage)
                    self.assertEqual(a.anchor, (-2.,-4.))
                    state = b.public_state()["director"]["actor_actions"][a.identifier]
                    self.assertEqual(state["motion"], motion)
                expired = b.director.actor_actions[a.identifier]
                expired.elapsed = expired.duration
                self.assertNotIn("motion", b.public_state()["director"]["actor_actions"][a.identifier])
                b.game.elapsed += COMBO_RESET_WINDOW + .1
                victim.anchor, victim.base_y = (0.,-4.), 0.
                miss = b.apply_command({"type":"player_attack","actor_id":a.identifier,
                                        "view":"first_person","yaw":math.pi/2,"pitch":-.15})
                self.assertFalse(miss["ok"])
                repeat = b.apply_command({"type":"player_attack","actor_id":a.identifier,
                                           "view":"first_person","yaw":-math.pi/2,"pitch":-.15})
                self.assertEqual(repeat["motion"], BASIC_ATTACK_MOTIONS[preset][0])
        duel("gojo_satoru", "ryomen_sukuna")
        duel("ryomen_sukuna", "gojo_satoru")
