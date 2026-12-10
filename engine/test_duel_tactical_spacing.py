"""Post-opening tactical decisions through the same game loop as the web socket."""
import math
from types import SimpleNamespace
import unittest

import boss_ai
import shinjuku_duel as duel
import web_bridge


DT = 1 / 30


class DuelTacticalSpacingTest(unittest.TestCase):
    def arena(self, controlled):
        b = web_bridge.ArenaBridge("shinjuku_ruins")
        self.addCleanup(b.close)
        g, s = b._duelist(duel.GOJO_PRESET), b._duelist(duel.SUKUNA_PRESET)
        player = g if controlled == "gojo" else s
        self.assertTrue(b.apply_command({
            "type": "player_control", "actor_id": player.identifier, "active": True,
        })["ok"])
        return b, g, s

    def test_gojo_makes_space_until_recovery_instead_of_closing_on_opponent(self):
        for burnout in (0., .8):
            with self.subTest(burnout=burnout):
                b, g, s = self.arena("sukuna")
                g.anchor, s.anchor = (-8., -4.), (8., -4.)
                g.domain_burnout, g.ai_cooldown = burnout, .18
                distances, first_cast = [], None
                for _ in range(30):
                    b.advance(DT)
                    distances.append(math.dist(g.anchor, s.anchor))
                    if g.ai_pending_skill and first_cast is None:
                        first_cast = (b.game.elapsed, g.ai_pending_skill, g.domain_burnout)
                self.assertIsNotNone(first_cast)
                self.assertEqual(first_cast[1:], ("lapse_blue", 0.0))
                self.assertEqual(s.ai_cast_count, 0)  # user-controlled opponent was not driven by AI
                resets = [e for e in b.public_state()["tactical_log"] if e["kind"] == "reset_spacing"]
                if burnout:
                    self.assertGreaterEqual(first_cast[0], burnout)
                    self.assertGreaterEqual(max(distances), 23.5)
                    self.assertEqual(len(resets), 1)
                else:
                    self.assertLess(first_cast[0], .3)
                    self.assertLess(max(distances), 17.)
                    self.assertFalse(resets)

    def test_sukuna_predicts_filter_at_release_but_pays_a_real_windup_and_hit(self):
        for burnout, expected in ((0., "domain_amplification"), (.18, "domain_amplification"), (2., "cleave")):
            with self.subTest(burnout=burnout):
                b, g, s = self.arena("gojo")
                g.anchor, s.anchor = (-4., -4.), (4., -4.)
                g.domain_burnout = burnout
                b.advance(DT)
                self.assertEqual(s.ai_pending_skill, expected)
                self.assertEqual(s.ai_cast_count, 0)
                start_hp = g.hp
                for _ in range(27):
                    b.advance(DT)
                self.assertEqual(s.ai_cast_count, 1)
                self.assertLess(g.hp, start_hp)
                if expected == "cleave":
                    hits = [e for e in b.public_state()["skill_contacts"] if e["skill"] == "cleave"]
                    self.assertEqual([(e["kind"], e["target_id"]) for e in hits], [("actor_hit", g.identifier)])
                    self.assertGreater(hits[0]["damage"], 0.)

    def test_contact_read_uses_true_range_and_occlusion_at_start(self):
        b, g, s = self.arena("gojo")
        g.anchor, s.anchor = (-5., -4.), (5., -4.)
        g.domain_burnout = 2.
        self.assertEqual(boss_ai._pick_skill(s, g, boss_ai.resolve_profile(s), game=b.game), "dismantle")
        g.anchor, s.anchor = (-4., -4.), (4., -4.)
        b.game.collision.vector_buildings = SimpleNamespace(blocked=lambda *a, **k: True)
        self.assertFalse(boss_ai.cleave_can_reach(b.game, s, g))
        self.assertEqual(boss_ai._pick_skill(s, g, boss_ai.resolve_profile(s), game=b.game), "dismantle")

    def test_real_windup_misses_if_target_leaves_touch(self):
        b, g, s = self.arena("gojo")
        g.anchor, s.anchor = (-4., -4.), (4., -4.)
        g.domain_burnout = 2.
        b.advance(DT)
        self.assertEqual(s.ai_pending_skill, "cleave")
        g.anchor = (-14., -4.)
        start_hp = g.hp
        for _ in range(25):
            b.advance(DT)
        self.assertEqual(s.ai_cast_count, 0)
        self.assertEqual(g.hp, start_hp)
        self.assertFalse(b.public_state()["skill_contacts"])
        self.assertFalse(duel.world_slash_ready(s, g))

    def test_retreat_uses_alternative_open_lane_or_fails_if_all_exits_blocked(self):
        g = SimpleNamespace(anchor=(0., 0.), speed=1., base_y=0., glyph_indexes=(), domain_burnout=1.)
        s = SimpleNamespace(anchor=(8., 0.))
        game = SimpleNamespace(rasterizer=None, collision=SimpleNamespace(blocked=lambda x,z: x < 0 and abs(z) < .05))
        self.assertTrue(boss_ai._space_while_recovering(game, g, s, duel.GOJO_AI_PROFILE, DT))
        self.assertLess(g.anchor[0], 0)
        self.assertNotEqual(g.anchor[1], 0)
        game.collision.blocked = lambda x,z: True
        before = g.anchor
        self.assertFalse(boss_ai._space_while_recovering(game, g, s, duel.GOJO_AI_PROFILE, DT))
        self.assertEqual(g.anchor, before)

    def test_committed_cast_cannot_jump_to_new_target_or_fire_after_burnout(self):
        for reason in ("target_lost", "burnout"):
            with self.subTest(reason=reason):
                b, g, s = self.arena("gojo")
                g.anchor, s.anchor = (-4., -4.), (4., -4.)
                g.domain_burnout = 3.
                b.advance(DT)
                self.assertEqual(s.ai_pending_skill, "cleave")
                start_hp = g.hp
                if reason == "target_lost":
                    # An actual second hostile enters right as the first becomes friendly.
                    b.apply_prompt("召唤魔虚罗")
                    other = next(a for a in b.game.roster.actors.values() if a.preset == "mahoraga" and a.roster_visible)
                    other.faction, other.time_lock_remaining = g.faction, 1.0
                    other.anchor = (s.anchor[0], s.anchor[1] - 6.)
                    g.faction = s.faction
                    b.advance(DT)
                    self.assertEqual(s.ai_cast_count, 0)
                    self.assertFalse(s.ai_pending_skill)
                    self.assertGreater(s.ai_cooldown, 0.)
                else:
                    s.domain_burnout = 2.
                    for _ in range(25):
                        b.advance(DT)
                    self.assertEqual(s.ai_cast_count, 0)
                    self.assertFalse(s.ai_pending_skill)
                self.assertEqual(g.hp, start_hp)
                self.assertFalse(any(e["skill"] == "cleave" for e in b.public_state()["skill_contacts"]))
