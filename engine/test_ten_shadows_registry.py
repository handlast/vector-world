"""Engine-only ledger contracts + an authoritative arena lifecycle regression."""
import json
import unittest

from ten_shadows_registry import (ShadowRegistry, BLACK, WHITE, TOTALITY, EXTENSION, FORMS,
                                  contact_intent)


class CoreTests(unittest.TestCase):
    def test_exactly_ten_families_and_no_invented_tiger_move(self):
        self.assertEqual(len({x.family for x in FORMS.values()}), 10)
        self.assertEqual(FORMS["mourning_tiger"].effect, "")
        self.assertNotIn("agito", FORMS)
        with self.assertRaises(ValueError):
            ShadowRegistry("test", ["invented_skill"])
        with self.assertRaises(ValueError):
            ShadowRegistry("test", capacity=True)

    def test_solo_ritual_vs_outsider(self):
        r = ShadowRegistry("megumi")
        dog = r.manifest(BLACK, "own-dog")
        self.assertEqual(r.eligibility("nue"), "untamed")
        t = r.start_trial("nue", "wild-nue", 80)
        self.assertIsNotNone(t)
        self.assertIsNone(r.start_trial("toad", "wild-toad", 30))
        self.assertEqual(r.hit_trial(t, "other", "megumi", 500), "ignored")
        self.assertEqual(r.hit_trial(t, "wild-nue", "megumi", float("nan")), "ignored")
        self.assertEqual(r.hit_trial(t, "wild-nue", "another-dog", 1), "ongoing")
        self.assertEqual(r.hit_trial(t, "wild-nue", dog.entity, 80), "void_assisted")
        self.assertEqual(r.eligibility("nue"), "untamed")
        t2 = r.start_trial("nue", "wild-nue-2", 80)
        self.assertEqual(r.hit_trial(t, "wild-nue", "megumi", 100), "ignored")
        self.assertEqual(r.hit_trial(t2, "wild-nue-2", "megumi", 5), "ongoing")
        self.assertEqual(r.hit_trial(t2, "wild-nue-2", dog.entity, 80), "tamed")
        self.assertEqual(r.eligibility("nue"), "ready")
        self.assertIsNone(r.start_trial("nue", "wild-nue-3", 800))

    def test_outside_non_damage_assist_and_abandon(self):
        r = ShadowRegistry("megumi")
        t = r.start_trial("toad", "wild1", 90)
        self.assertTrue(r.assist_trial(t))
        self.assertEqual(r.hit_trial(t, "wild1", r.owner, 90), "void_assisted")
        t = r.start_trial("toad", "wild2", 90)
        self.assertTrue(r.abandon_trial(t))
        self.assertEqual(r.hit_trial(t, "wild2", r.owner, 90), "ignored")
        self.assertIsNone(r.start_trial(TOTALITY, "wild3", 10))
        self.assertIsNone(r.start_trial("agito", "wild4", 10))

    def test_recall_is_not_death_and_receipts_prevent_stale_events(self):
        r = ShadowRegistry("megumi")
        white = r.manifest(WHITE, "white")
        self.assertTrue(r.end(white))
        self.assertEqual(r.eligibility(TOTALITY), "needs_inheritance")
        new = r.manifest(WHITE, "white")
        self.assertFalse(r.end(white, defeated=True))
        self.assertTrue(r.end(new, defeated=True))
        self.assertIsNone(r.manifest(WHITE, "resurrection"))
        self.assertEqual(r.eligibility(TOTALITY), "ready")
        total = r.manifest(TOTALITY, "black")
        self.assertIsNone(r.manifest(BLACK, "black-copy"))
        self.assertTrue(r.end(total, defeated=True))
        self.assertIsNone(r.manifest(BLACK, "black-after-death"))
        self.assertIsNone(r.start_trial(WHITE, "wild-dog", 10))
        self.assertEqual(ShadowRegistry("new-game").eligibility(WHITE), "ready")

    def test_temporary_variant_does_not_consume_parents_or_create_inheritance(self):
        r = ShadowRegistry("megumi", (WHITE, BLACK, "nue", "toad"))
        for i in range(2):
            variant = r.manifest(EXTENSION, f"flying-toad-{i}")
            self.assertIsNotNone(variant)
            self.assertTrue(r.end(variant, defeated=True))
            self.assertFalse(r.destroyed)
        self.assertTrue(r.end(r.manifest("nue", "bird"), defeated=True))
        self.assertEqual(r.eligibility("nue"), "destroyed")
        self.assertEqual(r.eligibility(EXTENSION), "needs_parents")
        self.assertEqual(r.eligibility("toad"), "ready")
        self.assertIsNone(r.manifest("agito", "arbitrary-fusion"))

    def test_capacity_per_owner_and_json_contract(self):
        a, b = (ShadowRegistry(ident, (BLACK, "max_elephant")) for ident in ("a", "b"))
        large = a.manifest("max_elephant", "elephant")
        self.assertEqual(a.eligibility(BLACK), "capacity")
        self.assertEqual(b.eligibility(BLACK), "ready")
        self.assertFalse(b.end(large, defeated=True))
        self.assertTrue(a.end(large))
        self.assertEqual(a.eligibility(BLACK), "ready")
        self.assertEqual(json.loads(json.dumps(a.snapshot())), a.snapshot())

    def test_two_contact_forms_share_vector_geometry_not_scripted_auto_hits(self):
        r = ShadowRegistry("megumi", (BLACK, "toad"))
        dog, toad = r.manifest(BLACK, "dog"), r.manifest("toad", "toad")
        args = ([0, 0, 0], [2, 0, 0], [7, 0, 0], .5)
        self.assertIsNone(contact_intent(dog, r, *args))
        event = contact_intent(toad, r, *args)
        self.assertEqual(event["effect"], "tether")
        self.assertAlmostEqual(event["distance"], 6.35)
        self.assertIsNone(contact_intent(toad, r, *args, obstacle_at=4.))
        self.assertIsNotNone(contact_intent(toad, r, *args, obstacle_at=6.9))
        self.assertIsNone(contact_intent(toad, r, args[0], [0,0,0], args[2], .5))
        self.assertIsNone(contact_intent(toad, r, args[0], [-1,0,0], args[2], .5))
        self.assertIsNone(contact_intent(toad, r, args[0], [0,1,0], args[2], .5))
        self.assertIsNone(contact_intent(toad, r, args[0], args[1], [0,float("nan"),0], .5))
        r.end(toad)
        self.assertIsNone(contact_intent(toad, r, *args))


class RuntimeTests(unittest.TestCase):
    def test_live_entity_and_confirmed_death_are_reflected_in_the_browser_snapshot(self):
        from web_bridge import ArenaBridge
        import ten_shadows as ts
        import boss_ai
        bridge = ArenaBridge("shinjuku_ruins")
        self.addCleanup(bridge.close)
        game = bridge.game
        s, gojo = bridge._duelist(ts.SUKUNA), bridge._duelist(ts.GOJO)
        game.battle_phase = 3
        self.assertFalse(bridge.apply_command({"type": "cast_skill", "skill": "summon_mahoraga",
                                               "actor_id": s.identifier})["ok"])
        sx, sz = s.anchor
        boss_ai._move_actor(game, gojo, sx + 6.5 - gojo.anchor[0], sz - gojo.anchor[1])
        self.assertTrue(boss_ai.cleave_can_reach(game, gojo, s))
        self.assertTrue(bridge.apply_command({"type": "cast_skill", "skill": "black_flash",
                                              "actor_id": gojo.identifier})["ok"])
        self.assertTrue(bridge.apply_command({"type": "cast_skill", "skill": "summon_mahoraga",
                                              "actor_id": s.identifier})["ok"])
        status = lambda: bridge.public_state()["ten_shadows"]["registry"]
        ledger = status()
        ident = ledger["active"]["mahoraga"]
        actor = game.roster.actors[ident]
        self.assertTrue(actor.alive and actor.roster_visible)
        self.assertEqual(ledger["capacity_used"], 1)
        self.assertEqual(ledger["destroyed"], [])
        # No recovery/respawn on defeat. Ordinary recoil and health remain in actor code.
        actor.apply_hp_damage(actor.max_hp*10.)
        bridge.advance(.033)
        self.assertEqual(status()["destroyed"], ["mahoraga"])
        self.assertFalse(status()["active"])
        self.assertFalse(bridge.apply_command({"type": "cast_skill", "skill": "summon_mahoraga",
                                               "actor_id": s.identifier})["ok"])
