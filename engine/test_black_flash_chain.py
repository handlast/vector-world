"""Probability shape plus the authoritative melee route; no player-side RNG."""
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from melee_combos import black_flash_chance, get_melee_kit, resolve_melee_contact
from web_bridge import ArenaBridge


class BlackFlashProbabilityTest(TestCase):
    def test_lower_opener_stronger_followup_and_soft_role_caps(self):
        cases = [("gojo_satoru", .12, .34, .53),
                 ("ryomen_sukuna", .14, .44, .72),
                 ("yuji_itadori", .15, .49, .77)]
        for preset, opener, followup, cap in cases:
            with self.subTest(preset=preset):
                actor = SimpleNamespace(preset=preset)
                move = get_melee_kit(preset)[0]
                self.assertAlmostEqual(black_flash_chance(actor, move, 10.), opener)
                actor._black_flash_zone_until = 22.
                actor._black_flash_streak = 1
                self.assertAlmostEqual(black_flash_chance(actor, move, 10.), followup)
                actor._black_flash_streak = 3
                self.assertGreater(black_flash_chance(actor, move, 10.), followup)
                actor._black_flash_streak = 30
                self.assertAlmostEqual(black_flash_chance(actor, move, 10.), cap)
                self.assertAlmostEqual(black_flash_chance(actor, move, 19.), (opener + cap) / 2.)
                self.assertAlmostEqual(black_flash_chance(actor, move, 22.), opener)

    def test_legal_chain_can_exceed_three_normal_hit_breaks_chain_without_ending_zone(self):
        b = ArenaBridge("shinjuku_ruins")
        self.addCleanup(b.close)
        gojo = b._duelist("gojo_satoru")
        sukuna = b._duelist("ryomen_sukuna")
        gojo.anchor, sukuna.anchor = (-2., -4.), (0., -4.)
        gojo.base_y = sukuna.base_y = 0.
        with patch("melee_combos.random.random", side_effect=[.05, .30, .30, .35, .35, .99]) as rng:
            for streak in range(1, 7):
                sukuna.anchor, sukuna.base_y = (0., -4.), 0.
                ack = b.apply_command({"type": "player_attack", "actor_id": gojo.identifier})
                self.assertTrue(ack["ok"], ack)
                self.assertEqual(ack["black_flash_streak"], streak if streak <= 5 else 0, ack)
                self.assertEqual(ack["black_flash"], streak <= 5, ack)
                self.assertTrue(ack["in_zone"])
            self.assertEqual(rng.call_count, 6)
        self.assertEqual(gojo._black_flash_count, 5)
        b.game.elapsed = gojo._black_flash_zone_until + .1
        with patch("melee_combos.random.random", return_value=.11):
            hit = resolve_melee_contact(b.game, gojo, sukuna, (0., 3., -4.))
        self.assertTrue(hit["black_flash"])
        self.assertEqual(hit["black_flash_streak"], 1)

    def test_no_real_damage_cannot_extend_zone_or_use_a_roll(self):
        b = ArenaBridge("shinjuku_ruins")
        self.addCleanup(b.close)
        g, s = b._duelist("gojo_satoru"), b._duelist("ryomen_sukuna")
        g._black_flash_zone_until = 8.
        g._black_flash_streak = 3
        with patch("melee_combos.random.random") as rng:
            self.assertFalse(resolve_melee_contact(
                b.game, g, s, (0., 2., 0.), invulnerable=True)["ok"])
            rng.assert_not_called()
        self.assertEqual((g._black_flash_zone_until, g._black_flash_streak), (8., 3))
