"""Engine-level domain adjudication independent from WebGL and platform graphics."""

import unittest
from dataclasses import replace
from types import SimpleNamespace

from domain_engine import BUILTIN_DOMAINS, DomainManager, with_barrier_form


def actor(name, team, x, y=0, z=0, skill=""):
    return SimpleNamespace(identifier=name, preset="unit", domain_id=skill, faction=team, hp=2000.0,
                           max_hp=2000.0, anchor=(x, z), base_y=y, alive=True, roster_visible=True)


def world(*actors):
    return SimpleNamespace(elapsed=0.0, roster=SimpleNamespace(actors={a.identifier: a for a in actors}),
                           active_domains=[], rasterizer=None)


VOID = replace(BUILTIN_DOMAINS["unlimited_void"], radius=10.0, duration=60.0)
SHRINE = replace(BUILTIN_DOMAINS["malevolent_shrine"], radius=8.0, duration=60.0)


class SphereDomainRulesTest(unittest.TestCase):
    def test_shell_pressure_scales_with_covered_area(self):
        for x, shrine_radius, expected_fraction in (
            (0, 8, 0),            # open field wholly inside: no exterior contact
            (18, 8, 0),           # tangent: zero area
            (30, 8, 0),           # disjoint
            (3, 8, 0.125),        # off-center cap: one eighth of shell
            (3, 18, 1),           # fully covered
        ):
            with self.subTest(x=x, shrine_radius=shrine_radius):
                a = actor("void", "a", 0, skill=VOID.domain_id)
                b = actor("shrine", "b", x, skill=SHRINE.domain_id)
                game, manager = world(a, b), DomainManager()
                va = manager.expand(game, a, VOID)
                manager.expand(game, b, replace(SHRINE, radius=shrine_radius))
                for _ in range(5):
                    manager.update(game, 0.1)
                self.assertAlmostEqual(va.barrier_hp, VOID.barrier_hp - SHRINE.shell_pressure_dps * 0.5 * expected_fraction)
                hits = [e for e in manager.domain_events if e["kind"] == "shell_hit"]
                self.assertEqual(len(hits), 2 if expected_fraction else 0)  # cap visual event rate
                if hits:
                    self.assertEqual(hits[0]["point"], [10.0, 1.5, 0.0])
                    self.assertEqual(hits[0]["target"], a.identifier)

    def test_exterior_slash_and_interior_void_are_not_global(self):
        a = actor("void", "a", 0, skill=VOID.domain_id)
        b = actor("shrine", "b", 8, skill=SHRINE.domain_id)
        overlap = actor("overlap", "a", 7)
        outer_only = actor("outer-only", "a", 18)
        void_only = actor("void-only", "b", -8)
        overhead = actor("overhead", "a", 7, y=20)
        game, manager = world(a, b, overlap, outer_only, void_only, overhead), DomainManager()
        manager.expand(game, a, VOID)
        manager.expand(game, b, replace(SHRINE, radius=14.0))
        manager.update(game, 0.2)
        self.assertEqual(a.hp, a.max_hp)
        self.assertEqual(b.hp, b.max_hp)
        self.assertEqual(overlap.hp, overlap.max_hp)
        self.assertEqual(overhead.hp, overhead.max_hp)
        self.assertAlmostEqual(outer_only.hp, outer_only.max_hp - SHRINE.sure_hit_dps * 0.2)
        self.assertAlmostEqual(void_only.hp, void_only.max_hp - VOID.sure_hit_dps * 0.2)
        self.assertEqual(void_only.vector_mode, "domain_void")

    def test_forms_trade_inner_and_outer_strength_without_renaming_skill(self):
        for form in ("standard", "inverted", "compact"):
            for side in ("inside", "outside"):
                with self.subTest(form=form, side=side):
                    actor_a = actor("void", "a", 0, skill=VOID.domain_id)
                    game, manager = world(actor_a), DomainManager()
                    dom = manager.expand(game, actor_a, VOID, form=form)
                    variant = with_barrier_form(VOID, form)
                    self.assertEqual(dom.spec.domain_id, VOID.domain_id)
                    self.assertEqual(dom.spec.form, form)
                    x = variant.radius
                    point = (x, 1.5, 0.0)
                    source = (0.0 if side == "inside" else 2.0 * x, 1.5, 0.0)
                    resistance = variant.inner_resistance if side == "inside" else variant.outer_resistance
                    self.assertEqual(manager.apply_shell_damage(actor_a.identifier, source, (x * 0.5, 1.5, 0.0), 40.0), 0.0)
                    self.assertAlmostEqual(manager.apply_shell_damage(actor_a.identifier, source, point, 40.0), 40.0 / resistance)
                    self.assertEqual(dom.maintain_hp, dom.max_maintain_hp)
        compact = with_barrier_form(VOID, "compact")
        self.assertLess(compact.radius, VOID.radius)
        self.assertLess(compact.inner_resistance, VOID.inner_resistance)
        self.assertGreater(compact.outer_resistance, VOID.outer_resistance)
        with self.assertRaises(ValueError):
            with_barrier_form(SHRINE, "compact")

    def test_simultaneous_exterior_break_and_caster_damage_both_fail(self):
        for reverse in (False, True):
            with self.subTest(reverse=reverse):
                a = actor("void", "a", 0, skill=VOID.domain_id)
                b = actor("shrine", "b", 2, skill=SHRINE.domain_id)
                game, manager = world(a, b), DomainManager()
                casts = ((a, replace(VOID, barrier_hp=1.0)), (b, replace(SHRINE, radius=18.0)))
                for owner, spell in reversed(casts) if reverse else casts:
                    manager.expand(game, owner, spell)
                self.assertEqual([e["kind"] for e in manager.domain_events], ["clash_start"])
                dom = manager.active[b.identifier]
                manager.notify_owner_damaged(game, b.identifier, dom.max_maintain_hp + 1)
                self.assertEqual(dom.barrier_hp, dom.max_barrier_hp)
                manager.update(game, 0.1)
                self.assertFalse(manager.active)
                collapse = [e for e in manager.domain_events if e["kind"] == "collapse"]
                self.assertEqual([e["owner"] for e in collapse], ["shrine", "void"])
                self.assertEqual({e["reason"] for e in collapse}, {"mutual"})
                self.assertEqual({e["owner"]: e["cause"] for e in collapse},
                                 {"shrine": "caster_broken", "void": "shell_broken"})
                self.assertEqual({e["at"] for e in collapse}, {0.1})
                self.assertEqual({e["target"] for e in collapse}, {None})
                self.assertGreater(a.domain_burnout, 0)
                self.assertGreater(b.domain_burnout, 0)

    def test_mutual_expiry_is_not_a_forced_shatter(self):
        a = actor("void", "a", 0, skill=VOID.domain_id)
        b = actor("shrine", "b", 2, skill=SHRINE.domain_id)
        game, manager = world(a, b), DomainManager()
        manager.expand(game, a, replace(VOID, duration=.05))
        manager.expand(game, b, replace(SHRINE, duration=.05))
        manager.update(game, .05)
        events = [e for e in manager.domain_events if e["kind"] == "collapse"]
        self.assertEqual([(e["reason"], e["cause"]) for e in events], [("mutual", "expired")] * 2)

    def test_blossom_clocks_run_across_active_and_empty_fields(self):
        a = actor("void", "a", 0, skill=VOID.domain_id)
        game, manager = world(a), DomainManager()
        manager.activate_falling_blossom(game, a, duration=.25)
        cd = a._fbe_cooldown
        manager.update(game, .1)
        self.assertAlmostEqual(a.falling_blossom_remaining, .15)
        manager.expand(game, a, replace(VOID, duration=.1))
        manager.update(game, .1)
        self.assertFalse(manager.active)
        self.assertAlmostEqual(a.falling_blossom_remaining, .05)
        manager.update(game, .1)
        self.assertEqual(a.falling_blossom_remaining, 0.)
        self.assertAlmostEqual(a._fbe_cooldown, cd - .3)

    def test_caster_failure_does_not_break_other_shell_and_survivor_resumes(self):
        a = actor("void", "a", 0, skill=VOID.domain_id)
        b = actor("shrine", "b", 2, skill=SHRINE.domain_id)
        game, manager = world(a, b), DomainManager()
        void = manager.expand(game, a, VOID)
        shrine = manager.expand(game, b, replace(SHRINE, radius=18.0))
        manager.notify_owner_damaged(game, b.identifier, shrine.max_maintain_hp)
        manager.update(game, 0.05)
        self.assertIn(a.identifier, manager.active)
        self.assertTrue(shrine.barrier_hp > 0)
        self.assertGreater(void.barrier_hp, 0)
        self.assertEqual(b.hp, b.max_hp)
        loss = manager.domain_events[-1]
        self.assertEqual((loss["kind"], loss["reason"], loss["target"]), ("collapse", "caster_broken", a.identifier))
        manager.update(game, 0.05)
        self.assertAlmostEqual(b.hp, b.max_hp - VOID.sure_hit_dps * 0.05)

    def test_opening_gap_follows_real_activation_order_below_one_centisecond(self):
        for actor_first in ("void", "shrine"):
            for delta in (0.0, 0.006, 0.014):
                with self.subTest(actor_first=actor_first, delta=delta):
                    a = actor("void", "a", 0, skill=VOID.domain_id)
                    b = actor("shrine", "b", 1, skill=SHRINE.domain_id)
                    game, manager = world(a, b), DomainManager()
                    first, second, spec, rival_spec = (a, b, VOID, SHRINE) if actor_first == "void" else (b, a, SHRINE, VOID)
                    game.elapsed = 1.0
                    manager.expand(game, first, spec, timing_edge=999.0)
                    game.elapsed += delta
                    manager.expand(game, second, rival_spec, timing_edge=-999.0)
                    hits = [e for e in manager.domain_events if e["kind"] == "opening_hit"]
                    if delta:
                        hit, = hits
                        self.assertEqual((hit["owner"], hit["target"], hit["at"]),
                                         (first.identifier, second.identifier, round(game.elapsed, 6)))
                    else:
                        self.assertEqual(hits, [])
                    self.assertAlmostEqual(second.hp, second.max_hp - spec.sure_hit_dps * delta)
                    self.assertEqual(first.hp, first.max_hp)
                    self.assertFalse(getattr(second, "time_lock_remaining", 0.0))

    def test_opening_gap_does_not_repeat_already_integrated_exposure(self):
        a = actor("void", "a", 0, skill=VOID.domain_id)
        b = actor("shrine", "b", 1, skill=SHRINE.domain_id)
        game, manager = world(a, b), DomainManager()
        manager.expand(game, a, VOID)
        manager.update(game, 0.006)
        game.elapsed = 0.008
        self.assertIsNone(manager.expand(game,b,SHRINE))  # already exposed, no new field
        self.assertAlmostEqual(b.max_hp-b.hp, VOID.sure_hit_dps*.006)
        manager.update(game,.002)
        self.assertAlmostEqual(b.max_hp-b.hp, VOID.sure_hit_dps*.008)

    def test_events_bound_and_remain_monotonic_after_manager_reset(self):
        manager = DomainManager()
        for i in range(80):
            manager._record("shell_hit", i, "shrine", target="void", point=(0, 0, 0), reason="test")
        self.assertEqual(len(manager.domain_events), 48)
        self.assertEqual([e["seq"] for e in manager.domain_events], list(range(33, 81)))
        manager.reset()
        self.assertFalse(manager.domain_events)
        manager._record("clash_start", 0, "a", target="b")
        self.assertEqual(manager.domain_events[0]["seq"], 81)


if __name__ == "__main__":
    unittest.main()
