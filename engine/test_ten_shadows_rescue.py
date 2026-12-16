"""Causal replay of two canon-inspired branches, on the playable Three.js arena server."""
import math
import unittest
from dataclasses import replace
from unittest.mock import patch

import boss_ai
import domain_engine as de
import ten_shadows as ts
import web_bridge


class TenShadowsRescueTests(unittest.TestCase):
    def setUp(self):
        self.b = web_bridge.ArenaBridge("shinjuku_ruins")
        self.addCleanup(self.b.close)
        self.g = self.b.game
        self.dm = self.g.domain_manager
        self.gojo, self.s = (self.b._duelist(key) for key in (ts.GOJO, ts.SUKUNA))
        # Hold both actors still during stored domain exposures. All domain damage,
        # cancellation, geometry, spawned entities, and the subsequent AI steps are real.
        self.gojo._player_controlled = self.s._player_controlled = True
        self.g.battle_phase = 2

    def clash(self, *, void_time=.09, shrine_time=.09):
        g, s = self.gojo, self.s
        void = self.dm.expand(self.g, g, replace(de.get_actor_domain_spec(g), duration=void_time), rehearsal=True)
        shrine = self.dm.expand(self.g, s, replace(de.get_actor_domain_spec(s), duration=shrine_time), rehearsal=True)
        self.assertIsNotNone(void)
        self.assertIsNotNone(shrine)
        for _ in range(2):
            self.b.advance(.032)
        return void

    def prepare(self, n=4):
        for i in range(n):
            self.clash()
            self.assertEqual(self.b.public_state()["ten_shadows"]["void_turns"], i+1)
            self.b.advance(.055)
        self.assertNotIn("domain_void", self.s.adaptation_immune)
        self.assertNotIn("domain_void", self.gojo.adaptation_immune)

    def expose(self):
        self.s.ai_cast_count = 5
        self.s.domain_burnout = 3.5
        self.s._player_controlled = False
        void = self.dm.expand(self.g, self.gojo, rehearsal=True)
        self.assertIsNotNone(void)
        self.b.advance(.033)
        return void

    def actor(self, who):
        return next((x for x in self.g.roster.actors.values()
            if ts._alive(x) and x.preset == who), None)

    def test_four_distinct_real_clashes_then_prepared_rescue_and_return(self):
        self.prepare()
        before = self.s.hp
        field = self.expose()
        maho = self.actor(ts.MAHO)
        self.assertIsNotNone(maho)
        self.assertIn("domain_void", maho.adaptation_immune)
        self.assertLess(self.s.hp, before)  # the owner actually got hit; proxy was not immunity
        self.assertGreater(self.s.hp / self.s.max_hp, .9)
        self.assertIn(maho.identifier, [a["id"] for a in self.b.public_state()["actors"]])
        self.assertIn(field.owner_id, self.dm.active)  # not removed merely by spawning
        for _ in range(120):
            self.b.advance(.033)
            if field.owner_id not in self.dm.active:
                break
        hits = [e for e in self.dm.domain_events if e["reason"] == "adapted_blade_contact"]
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["owner"], maho.identifier)
        self.assertAlmostEqual(math.dist(hits[0]["point"], field.center), field.spec.radius, places=3)
        self.assertNotIn(field.owner_id, self.dm.active)
        collapse = next(e for e in self.b.public_state()["domain_events"]
                        if e["kind"] == "collapse" and e["seq"] > hits[0]["seq"]
                        and e["owner"] == field.owner_id)
        self.assertEqual(collapse["reason"], "shell_broken")
        self.assertEqual(collapse["point"], hits[0]["point"])
        self.assertEqual(collapse["shell_id"], "unlimited_void")
        self.assertEqual(collapse["shell_center"], [round(float(x), 4) for x in field.center])
        self.assertEqual(collapse["shell_radius"], field.spec.radius)
        self.assertEqual(collapse["shell_opened_at"], field.opened_at)
        self.assertTrue(ts._plan(self.s).reserve)
        self.assertFalse(maho.roster_visible)
        self.assertFalse(self.b.public_state()["ten_shadows"]["agito"]["ready"])
        # A later confirmed Black Flash can bring back the SAME live shadow, not a fresh copy.
        self.s.domain_burnout = 0.
        ts.observe_hit(self.g, self.gojo, self.s, "black_flash", 0.)
        self.assertIsNone(ts.release_shadow(self.g, self.s, "mahoraga", self.gojo))
        x, z = self.s.anchor
        self.gojo.anchor, self.gojo.base_y = (x + 2.2, z), self.s.base_y
        # Stage an unguarded opening; successful counters cannot proc Black Flash.
        self.s._tactical_active_timer = 0.0
        self.gojo._force_next_black_flash = True
        contact = self.b.apply_command({"type": "player_attack", "actor_id": self.gojo.identifier})
        self.assertTrue(contact.get("black_flash"), contact)
        hp = maho.hp
        redeploy = ts.release_shadow(self.g, self.s, "mahoraga", self.gojo)
        self.assertIs(redeploy, maho)
        self.assertEqual(maho.hp, hp)
        self.assertIsNotNone(ts.release_shadow(self.g, self.s, "agito", self.gojo))
        self.assertIsNone(ts.release_shadow(self.g, self.s, "agito", self.gojo))
        self.assertEqual(len({a["id"] for a in self.b.public_state()["actors"]}), 4)

    def test_one_long_clash_is_not_four_exposures_and_freeze_is_not_a_sure_hit(self):
        self.clash(void_time=1.0, shrine_time=.4)
        for _ in range(5):
            self.b.advance(.04)
        self.assertEqual(ts._plan(self.s).void_turns, 1)
        self.assertFalse(self.b.public_state()["ten_shadows"]["emergency"])
        for _ in range(28):
            self.b.advance(.04)
        self.assertFalse(self.dm.active)
        # Merely seeing a freeze tag is not the DomainManager's last_contact_at.
        ts._plan(self.s).void_turns = 4
        self.s.vector_mode, self.s.vector_control_remaining = "domain_void", .5
        self.s._player_controlled = False
        self.b.advance(.033)
        self.assertIsNone(self.actor(ts.MAHO))

    def test_obstructed_blade_cannot_punch_out_remote_or_replacement_shell(self):
        self.prepare()
        field = self.expose()
        maho = self.actor(ts.MAHO)
        self.assertIsNotNone(maho)
        source = boss_ai._actor_pos(maho)
        # Place the actual shell boundary on its blade; a local voxel blocks that segment.
        with patch.object(self.g.collision.vector_buildings, "blocked", return_value=True):
            field.spec = replace(field.spec, radius=math.dist(source, field.center) + .25)
            old = field.barrier_hp
            ts._blade_contact(self.g, self.dm, maho, ts._plan(self.s), self.g.elapsed, .033, [])
            self.assertEqual(field.barrier_hp, old)
        # Expired/collapsed domain is not permission to strike its owner's next cast.
        self.dm.active[field.owner_id] = replace(field)
        ts.step_ten_shadows(self.g, .033, [])
        self.assertIsNone(ts._plan(self.s).shell)
        self.assertEqual(self.dm.active[field.owner_id].barrier_hp, old)

    def test_gojo_punishes_only_hittable_target_without_forcing_purple(self):
        self.gojo._player_controlled = False
        self.s.domain_burnout = 3.5
        # Move within contact but outside overlap; use the shared movement path.
        x, z = self.gojo.anchor
        boss_ai._move_actor(self.g, self.s, x+7-self.s.anchor[0], z-self.s.anchor[1])
        self.assertTrue(boss_ai.cleave_can_reach(self.g, self.gojo, self.s))
        self.gojo.ai_cooldown = 0
        field = self.dm.expand(self.g, self.gojo, rehearsal=True)
        self.assertIsNotNone(field)
        self.b.advance(.033)
        self.assertTrue(self.gojo.ai_cast_count)
        self.assertIn(self.gojo.identifier, self.s.aggro_table)
        self.assertEqual(self.gojo.ai_pending_skill, "")
        self.assertIsNone(self.actor(ts.MAHO))
        casts = self.gojo.ai_cast_count
        self.gojo.ai_cooldown = 0
        with patch.object(boss_ai, "cleave_can_reach", return_value=False):
            self.b.advance(.033)
        self.assertEqual(self.gojo.ai_cast_count, casts)

    def test_manual_release_rechecks_and_never_issues_a_victim_hit(self):
        self.assertFalse(self.b.director.start_chant(self.b, self.s, "summon_mahoraga", self.gojo))
        ts.observe_hit(self.g, self.gojo, self.s, "black_flash", 40.)
        self.assertTrue(self.b.director.start_chant(self.b, self.s, "summon_mahoraga", self.gojo))
        hp = self.gojo.hp
        before = list(self.b.director.signature_beams)
        self.b.director._release_chant(self.b, self.b.director.active_chant)
        self.assertIsNotNone(self.actor(ts.MAHO))
        self.assertEqual(self.gojo.hp, hp)
        self.assertEqual(list(self.b.director.signature_beams), before)
        self.assertNotEqual(self.b.director._state_for(self.gojo.identifier).action, "hit_heavy")
        self.assertFalse(self.b.apply_command({"type": "cast_skill", "skill": "summon_mahoraga"})["ok"])
        self.assertEqual(self.gojo.hp, hp)
        self.assertEqual(sum(a.preset == ts.MAHO and ts._alive(a) for a in self.g.roster.actors.values()), 1)

    def test_lost_or_hidden_mahoraga_never_qualifies_for_agito(self):
        self.s.domain_burnout = 0
        ts.observe_hit(self.g, self.gojo, self.s, "black_flash", 51.)
        maho = ts.release_shadow(self.g, self.s, "mahoraga", self.gojo)
        self.assertIsNotNone(maho)
        maho.dead = True
        self.assertEqual(ts.ten_shadows_status(self.s, 2, self.g)["mahoraga"]["state"], "lost")
        self.assertIsNone(ts.release_shadow(self.g, self.s, "agito", self.gojo))
        self.assertIsNone(ts.release_shadow(self.g, self.s, "mahoraga", self.gojo))
