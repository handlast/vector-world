"""Local payoff checks and genuine ArenaBridge decision-path regressions."""
from itertools import product
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import boss_ai
import duel_policy
import shinjuku_duel as duel
import web_bridge


class ZeroSumTests(unittest.TestCase):
    def test_mixed_saddle_and_degenerate_games_have_no_profitable_deviation(self):
        self.assertEqual(duel_policy.solve(1, -1, -1, 1), duel_policy.DuelMix(.5, .5, 0))
        for a, b, c, d in product((-5, -1, 0, 3, 9), repeat=4):
            mix = duel_policy.solve(a, b, c, d)
            p, q = mix.repel, mix.close
            self.assertTrue(0 <= p <= 1 and 0 <= q <= 1)
            self.assertAlmostEqual(mix.value, min(a*p+c*(1-p), b*p+d*(1-p)))
            self.assertAlmostEqual(mix.value, max(a*q+b*(1-q), c*q+d*(1-q)))

    def test_unavailable_actions_are_not_free_zero_payoffs(self):
        for a, b, c, d in product((True, False), repeat=4):
            mix = duel_policy.exchange(1, 2, 20, 50, can_repel=a, can_pull=b, can_close=c, can_poke=d)
            if not (a or b) or not (c or d):
                self.assertIsNone(mix)
                continue
            if not (a and b):
                self.assertEqual(mix.repel, float(a))
            if not (c and d):
                self.assertEqual(mix.close, float(c))

    def test_sample_stable_during_same_exchange(self):
        actor = SimpleNamespace(identifier="one", ai_cast_count=0)
        target = SimpleNamespace(identifier="two")
        draws = set()
        for i in range(20):
            actor.ai_cast_count = i
            picks = {duel_policy.sample(actor, target, .5) for _ in range(30)}
            self.assertEqual(len(picks), 1)
            draws.update(picks)
        self.assertEqual(draws, {False, True})


class DuelPolicyTests(unittest.TestCase):
    def arena(self, side=1):
        b = web_bridge.ArenaBridge("shinjuku_ruins")
        self.addCleanup(b.close)
        g, s = b._duelist(duel.GOJO_PRESET), b._duelist(duel.SUKUNA_PRESET)
        g.anchor, s.anchor = (-6.*side, -4.), (6.*side, -4.)
        g.ai_cast_count = s.ai_cast_count = 6
        return b, g, s

    def test_close_uses_motion_then_contact_windup_not_an_instant_hit(self):
        for side, reverse in product((-1, 1), (False, True)):
            with self.subTest(side=side, reverse=reverse):
                b, g, s = self.arena(side)
                if reverse:
                    b.game.roster.actors = dict(reversed(b.game.roster.actors.items()))
                g.hp, g.ai_cooldown = 120., .1
                g._tactical_counter_cd = s._tactical_counter_cd = 2.
                self.assertFalse(boss_ai.cleave_can_reach(b.game, s, g))
                b.advance(1/30)
                self.assertFalse(s.ai_pending_skill)
                self.assertEqual(s._close_read[0], g.identifier)
                for _ in range(18):
                    b.advance(1/30)
                    if s.ai_pending_skill:
                        break
                self.assertTrue(boss_ai.cleave_can_reach(b.game, s, g))
                self.assertEqual(s.ai_pending_skill, "domain_amplification")
                self.assertEqual(s.ai_cast_count, 6)
                self.assertGreater(s.ai_telegraph, .7)

    def test_unproductive_closing_has_hard_deadline_and_no_phantom_poke_history(self):
        b, g, s = self.arena()
        g.hp = 120.
        def pick(at):
            b.game.elapsed = at
            return boss_ai._pick_skill(s, g, duel.SUKUNA_AI_PROFILE, game=b.game)
        self.assertEqual(pick(10.), "")
        self.assertNotIn("dismantle", getattr(s, "_duel_last_intent", {}))
        self.assertEqual(pick(10.17), "dismantle")
        s.ai_cast_count += 1
        self.assertEqual(pick(11.), "")
        g.ai_telegraph = .5
        self.assertEqual(pick(11.22), "")
        self.assertEqual(pick(11.56), "dismantle")

    def test_guard_and_hp_change_policy_not_health_or_cooldowns(self):
        b, g, s = self.arena()
        def probability():
            with patch.object(duel_policy, "sample", return_value=False) as sample:
                self.assertEqual(duel._exchange_intent(b.game, g, s, "reversal_red", 12.), "lapse_blue")
                return sample.call_args.args[-1]
        ready = probability()
        self.assertTrue(0 < ready < 1)
        g._tactical_counter_cd = s._tactical_counter_cd = 2.
        self.assertNotAlmostEqual(ready, probability())
        g.hp = 120.
        self.assertEqual(probability(), 1.)
        self.assertEqual((g.hp, s.hp, g._tactical_counter_cd), (120., s.max_hp, 2.))
        g._duel_last_intent = {"reversal_red": 10.}
        self.assertEqual(probability(), 0.)

    def test_player_control_setup_burnout_obstruction_and_ultimates_keep_priority(self):
        b, g, s = self.arena()
        def untouched(skill="reversal_red"):
            with patch.object(duel_policy, "exchange", side_effect=AssertionError):
                self.assertEqual(duel._exchange_intent(b.game, g, s, skill, 12.), skill)
        untouched("unlimited_purple")
        g._player_controlled = True
        untouched()
        g._player_controlled = False
        g.domain_burnout = .2
        untouched()
        g.domain_burnout = 0.
        g._duel_blue_hit = (s.identifier, 10.)
        untouched()
        g._duel_blue_hit = ("", 0.)
        b.game.collision.vector_buildings = SimpleNamespace(blocked=lambda *a, **kw: True)
        untouched()
