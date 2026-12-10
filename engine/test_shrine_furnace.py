"""Shrine: discriminate by CE for cutting, choose a real opponent for ignition."""

from dataclasses import replace
import unittest
from unittest.mock import patch

from domain_engine import DomainManager, furnace_radius
from test_domain_geometry import actor, world, SHRINE, VOID


class ShrineFurnaceTest(unittest.TestCase):
    def arena(self):
        self.s = actor("shrine", "b", 0, skill=SHRINE.domain_id)
        self.t = actor("hostile", "a", 3)
        self.ally = actor("ally", "b", 2)
        self.g = world(self.s, self.t, self.ally)
        self.dm = DomainManager()
        self.dom = self.dm.expand(self.g, self.s, SHRINE)

    def tick(self, seconds=0.05):
        self.dm.update(self.g, seconds)

    def kinds(self):
        return [e["kind"] for e in self.dm.domain_events if e["kind"].startswith("furnace_")]

    def test_cut_targets_and_adaptation_are_pointwise_not_faction_filtered(self):
        self.arena()
        inside, outside = self.ally, actor("outside", "a", 3, y=12)
        no_ce = actor("no CE", "b", 4)
        adapted = actor("adapted", "a", -2)
        hidden = actor("hidden", "b", 2)
        hidden.roster_visible = False
        for fighter in (no_ce, adapted, outside, hidden):
            self.g.roster.actors[fighter.identifier] = fighter
        no_ce.has_cursed_energy = False
        for fighter in (no_ce, adapted):
            fighter.adaptation_immune, fighter.adaptation_stacks = {"adaptive_cut"}, {}
        self.tick(0.2)
        damage = 0.2 * self.dom.spec.sure_hit_dps
        for hit in (inside, self.t, no_ce):
            self.assertAlmostEqual(hit.max_hp - hit.hp, damage)
        for unharmed in (self.s, outside, adapted, hidden):
            self.assertEqual(unharmed.hp, unharmed.max_hp)
        no_ce.adaptation_immune = {"slash"}
        self.tick(0.2)
        self.assertAlmostEqual(no_ce.max_hp - no_ce.hp, damage)

    def test_void_remains_faction_filtered(self):
        v = actor("void", "a", 0, skill=VOID.domain_id)
        ally, foe = actor("ally", "a", 2), actor("foe", "b", 1)
        dm, game = DomainManager(), world(v, ally, foe)
        dm.expand(game, v, VOID)
        dm.update(game, .1)
        self.assertEqual(ally.hp, ally.max_hp)
        self.assertEqual(v.hp, v.max_hp)
        self.assertLess(foe.hp, foe.max_hp)

    def test_disturbed_ground_and_unpulverized_blocks_do_not_produce_fuel(self):
        self.arena()
        self.g.rasterizer, self.g.erased_env_indexes = object(), {1, 2}
        self.t.stagger_remaining = 4.0
        with patch("scene_destruction.destroy", return_value=237) as ground:
            for _ in range(20):
                self.tick(.65)
        self.assertEqual(ground.call_count, 20)
        self.assertEqual(self.dom.dust_fuel, 0)
        self.assertFalse(self.kinds())

    def test_full_dust_with_no_opening_busy_owner_or_player_takeover_waits(self):
        self.arena()
        self.dom.dust_fuel = 100
        self.ally.stagger_remaining = 2.0  # vulnerability on own side is not an opportunity
        self.tick()
        self.t.ai_telegraph = 0.8
        self.s.ai_telegraph = .2
        self.tick()
        self.s.ai_telegraph = 0
        self.s.ai_cooldown = .4
        self.tick()
        self.s.ai_cooldown = 0
        self.s._player_controlled = True
        self.tick()
        self.assertFalse(self.kinds())
        self.assertEqual(self.dm.actor_status(self.s)["furnace"]["state"], "ready")

    def test_release_rechecks_chosen_hostile_clash_life_and_caster(self):
        for reason in ("leave", "dead", "friendly", "opening_closed", "clash", "expired", "broken", "takeover", "stun"):
            with self.subTest(reason=reason):
                self.arena()
                self.dom.dust_fuel = 100
                self.t.stagger_remaining = 2.0
                self.tick()
                self.assertTrue(self.dm.is_furnace_charging(self.s.identifier))
                self.tick(.35)
                wire = self.dm.actor_status(self.s)["furnace"]
                self.assertEqual(wire["target"], self.t.identifier)
                self.assertAlmostEqual(wire["remaining"], wire["duration"] - .35)
                if reason == "leave":
                    self.t.base_y = 20
                elif reason == "dead":
                    self.t.alive = False
                elif reason == "friendly":
                    self.t.faction = self.s.faction
                elif reason == "opening_closed":
                    self.t.stagger_remaining = 0
                elif reason == "clash":
                    self.t.domain_id = VOID.domain_id
                    self.dm.expand(self.g, self.t, replace(VOID, duration=.1))
                    self.assertFalse(self.dm.is_furnace_charging(self.s.identifier))
                    self.t.stagger_remaining = 0
                elif reason == "expired":
                    self.dom.remaining = .1
                elif reason == "broken":
                    self.dm.notify_owner_damaged(self.g, self.s.identifier, self.dom.max_maintain_hp)
                elif reason == "takeover":
                    self.s._player_controlled = True
                else:
                    self.s.freeze_remaining = .5
                with patch("scene_destruction.queue_wave") as wave:
                    self.tick(.6)
                self.assertFalse(self.dm.is_furnace_charging(self.s.identifier))
                self.assertEqual(self.kinds(), ["furnace_charge", "furnace_cancel"])
                self.assertFalse(self.dom.fuga_detonated)
                self.assertEqual(self.dom.dust_fuel, 100)
                wave.assert_not_called()

    def test_fully_covered_shrine_does_not_shred_or_ignite(self):
        self.arena()
        self.dom.dust_fuel = 100
        self.t.domain_id = VOID.domain_id
        self.t.ai_telegraph = 2
        self.t.anchor = self.s.anchor
        self.dm.expand(self.g, self.t, VOID)
        self.g.rasterizer = object()
        with patch("scene_destruction.destroy") as shred:
            self.tick(1.3)
        self.assertFalse(self.kinds())
        self.assertTrue(self.dom.clashing)
        shred.assert_not_called()

    def test_web_arena_ai_chooses_furnace_after_real_collapse_and_destructible_fuel(self):
        from domain_engine import BUILTIN_DOMAINS
        from shinjuku_duel import GOJO_PRESET, SUKUNA_PRESET
        from web_bridge import ArenaBridge

        bridge = ArenaBridge("shibuya_crossing")
        self.addCleanup(bridge.close)
        dm, game = bridge.game.domain_manager, bridge.game
        g, s = bridge._duelist(GOJO_PRESET), bridge._duelist(SUKUNA_PRESET)
        s.anchor, g.anchor = (5., -4.), (-4., -4.)
        # Stage two nearby fields and a short-lived Void, not HP, fuel, or AI
        # decisions. The regular arena loop creates vulnerability and actual dust.
        dm.expand(game, g, replace(BUILTIN_DOMAINS["unlimited_void"], duration=.65))
        dm.expand(game, s)
        states = {}
        for frame in range(240):
            if frame % 10 == 0:
                bridge.apply_command({"type": "player_control", "actor_id": g.identifier, "active": True})
            bridge.advance(1/30)
            phase = dm.actor_status(s)["furnace"]["state"]
            if phase not in states:
                packet = next(a for a in bridge.public_state()["actors"] if a["id"] == s.identifier)
                self.assertEqual(packet["domain_status"]["furnace"]["state"], phase)
                states[phase] = game.elapsed
            if phase == "charging":
                self.assertLessEqual(s.ai_telegraph, 0)
                self.assertEqual(dm.actor_status(s)["furnace"]["target"], g.identifier)
            if phase == "spent":
                break
        self.assertEqual(list(states), ["collecting", "ready", "charging", "spent"])
        self.assertAlmostEqual(states["spent"] - states["charging"], .9, places=5)
        charge, release = [e for e in bridge.public_state()["domain_events"]
                           if e["kind"].startswith("furnace_")]
        self.assertEqual([charge["kind"], release["kind"]], ["furnace_charge", "furnace_release"])
        self.assertEqual(charge["radius"], release["radius"])
        self.assertEqual(release["radius"],72.)
        self.assertEqual(BUILTIN_DOMAINS["malevolent_shrine"].radius,42.)
        self.assertEqual(release["terrain_radius"], release["radius"])
        self.assertIsInstance(release["ground_y"], (float, int))
        self.assertEqual(release["terrain_speed"], 30.0)

    def test_ignition_hits_existing_hostiles_only_once_and_spends_loaded_dust(self):
        self.arena()
        self.dom.dust_fuel = 100
        self.t.ai_telegraph = 2.0
        before = (self.s.hp, self.ally.hp, self.t.hp)
        with patch("scene_destruction.queue_wave") as wave:
            self.tick()
            self.tick(.4)
            self.assertFalse(self.dom.fuga_detonated)
            self.tick(.5)
            self.tick(1)
        self.assertTrue(self.dom.fuga_detonated)
        self.assertFalse(self.dm.is_furnace_charging(self.s.identifier))
        self.assertEqual(self.kinds(), ["furnace_charge", "furnace_release"])
        self.assertEqual(self.dm.actor_status(self.s)["furnace"]["state"], "spent")
        self.assertAlmostEqual(self.s.hp, before[0])
        # Identical Shrine exposure for an ally and hostile; only existing
        # Furnace behavior adds the 175 burst to the latter.
        self.assertAlmostEqual((before[2] - self.t.hp) - (before[1] - self.ally.hp), 175)
        self.assertEqual(self.dom.dust_fuel, 0)
        wave.assert_called_once()
        self.assertEqual(wave.call_args.args[1], "blast")
        self.assertEqual(wave.call_args.args[3], furnace_radius(self.dom))
        self.assertLess(wave.call_args.kwargs["edge_strength"], wave.call_args.kwargs["strength"])


if __name__ == "__main__":
    unittest.main()
