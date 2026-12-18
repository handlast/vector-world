"""The domain reserve/recovery gate is the same for AI and manual callers."""

import json
import unittest
from dataclasses import replace
from types import SimpleNamespace

from domain_engine import BUILTIN_DOMAINS, DomainManager


def fighter(preset, *, faction="a", x=0.0, hp=1400.0):
    return SimpleNamespace(identifier=preset, preset=preset, faction=faction, alive=True,
                           anchor=(x, 0.0), base_y=0.0, hp=hp, max_hp=1600.0,
                           domain_burnout=0.0, roster_visible=True)


def world(*actors):
    return SimpleNamespace(elapsed=0.0, roster=SimpleNamespace(actors={a.identifier: a for a in actors}),
                           active_domains=[], rasterizer=None)


class DomainResourceTest(unittest.TestCase):
    def test_full_health_opens_and_repeated_active_cast_is_not_charged(self):
        sukuna = fighter("ryomen_sukuna", hp=1600.0)
        game, manager = world(sukuna), DomainManager()
        self.assertEqual(manager.actor_status(sukuna)["state"], "ready")
        self.assertTrue(manager.can_expand(sukuna))
        self.assertIsNotNone(manager.expand(game, sukuna))
        active = manager.actor_status(sukuna)
        self.assertEqual(active["state"], "active")
        self.assertEqual(active["energy"]["current"], 790.0)
        self.assertFalse(manager.can_expand(sukuna))
        self.assertIsNone(manager.expand(game, sukuna))
        self.assertEqual(manager.actor_status(sukuna), active)

    def test_infinite_reserve_does_not_skip_burnout_or_strain(self):
        gojo = fighter("gojo_satoru")
        game, manager = world(gojo), DomainManager()
        gojo.domain_burnout = 8.0
        self.assertEqual(manager.actor_status(gojo)["expand_reason"], "ct_burnout")
        self.assertIsNone(manager.expand(game, gojo))
        self.assertIn('"current": null', json.dumps(manager.actor_status(gojo), allow_nan=False))
        for n, cost in enumerate((55.0, 90.0, 125.0), 1):
            old_hp = gojo.hp
            result = manager.force_recover(game, gojo)
            self.assertEqual((result["ok"], result["recovery_strain"]), (True, n))
            self.assertAlmostEqual(gojo.hp, old_hp - cost)
            self.assertTrue(manager.can_expand(gojo))
            self.assertEqual(manager.force_recover(game, gojo)["reason"], "no_burnout")
            gojo.domain_burnout = 8.0
        self.assertEqual(manager.force_recover(game, gojo)["reason"], "recovery_strain_limit")
        self.assertIsNone(manager.expand(game, gojo))
        manager.update(game, 8.0)
        self.assertEqual(manager.actor_status(gojo)["recovery_strain"], 3)
        self.assertTrue(manager.can_expand(gojo))

    def test_finite_reserve_pays_for_consecutive_casts_and_recovery(self):
        sukuna = fighter("ryomen_sukuna")
        game, manager = world(sukuna), DomainManager()
        shrine = replace(BUILTIN_DOMAINS["malevolent_shrine"], duration=0.1)
        for available in (790.0, 500.0, 210.0):
            self.assertIsNotNone(manager.expand(game, sukuna, shrine))
            self.assertEqual(manager.actor_status(sukuna)["energy"]["current"], available)
            manager.update(game, 0.1)
            if available > 210:
                self.assertTrue(manager.force_recover(game, sukuna)["ok"])
            else:
                self.assertFalse(manager.can_expand(sukuna))
                manager.update(game, shrine.burnout_seconds)
        self.assertIsNotNone(manager.expand(game, sukuna, shrine))
        manager.update(game, 0.1)
        self.assertEqual(manager.force_recover(game, sukuna)["reason"], "insufficient_energy")
        manager.update(game, shrine.burnout_seconds)
        status = manager.actor_status(sukuna)
        self.assertEqual((status["expand_reason"], status["energy"]["current"]), ("insufficient_energy", 0.0))
        self.assertIsNone(manager.expand(game, sukuna, shrine))
        manager.reset()
        self.assertIsNone(manager.expand(game, sukuna, shrine))  # reset visual/state, not wallet

    def test_failed_tier_attempt_costs_once_but_invalid_input_does_not(self):
        sukuna = fighter("ryomen_sukuna")
        rival = fighter("mirror_phantom", faction="b")
        game, manager = world(sukuna, rival), DomainManager()
        with self.assertRaises(ValueError):
            manager.expand(game, sukuna, form="invalid")
        self.assertEqual(manager.actor_status(sukuna)["energy"]["current"], 1000.0)
        manager.expand(game, rival, replace(BUILTIN_DOMAINS["ghost_domain_crimson"], tier=6))
        self.assertIsNone(manager.expand(game, sukuna))
        self.assertEqual(manager.actor_status(sukuna)["energy"]["current"], 790.0)
        self.assertIsNone(manager.expand(game, sukuna))
        self.assertEqual(manager.actor_status(sukuna)["energy"]["current"], 790.0)

    def test_rehearsal_bypasses_reserve_and_burnout_without_spending(self):
        sukuna = fighter("ryomen_sukuna")
        game, manager = world(sukuna), DomainManager()
        sukuna._domain_energy_spent = 1000.0
        sukuna.domain_burnout = 4.0
        self.assertFalse(manager.can_expand(sukuna))
        self.assertIsNotNone(manager.expand(game, sukuna, rehearsal=True))
        self.assertIsNone(manager.expand(game, sukuna, rehearsal=True))  # never duplicate an active
        self.assertEqual(sukuna.domain_burnout, 4.0)
        self.assertEqual(manager.actor_status(sukuna)["energy"]["current"], 0.0)

    def test_recovery_cannot_take_last_hp_or_charge_on_denial(self):
        sukuna = fighter("ryomen_sukuna", hp=55.0)
        game, manager = world(sukuna), DomainManager()
        sukuna.domain_burnout = 1.0
        self.assertEqual(manager.force_recover(game, sukuna)["reason"], "insufficient_hp")
        self.assertEqual(sukuna.hp, 55.0)
        self.assertEqual(manager.actor_status(sukuna)["energy"]["current"], 1000.0)

    def test_finite_energy_resumes_after_burnout_and_stops_at_maximum(self):
        actor = fighter("ryomen_sukuna")
        game, dm = world(actor), DomainManager()
        actor._domain_energy_spent = 1000.
        actor.domain_burnout = .5
        actor._domain_recovery_strain = 2
        energy = lambda: dm.actor_status(actor)["energy"]
        self.assertEqual(energy()["regen_per_second"], 0)
        dm.update(game, .75)
        self.assertEqual(energy()["current"], 3.)
        self.assertEqual(energy()["regen_per_second"], 12.)
        self.assertFalse(dm.can_expand(actor))
        dm.update(game, 17.25)
        self.assertTrue(dm.can_expand(actor))
        self.assertEqual(energy()["current"], 210.)
        dm.expand(game, actor)
        self.assertEqual(energy()["regen_per_second"], 0.)
        dm.update(game, .1)
        self.assertEqual(energy()["current"], 0.)
        dm.reset()
        actor.alive = False
        dm.update(game, 1.)
        self.assertEqual(energy()["current"], 0.)
        actor.alive = True
        dm.update(game, 90.)
        self.assertEqual(energy()["current"], 1000.)
        self.assertEqual(energy()["regen_per_second"], 0.)
        self.assertEqual(actor._domain_recovery_strain, 2)
