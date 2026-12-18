"""The default Sukuna 3 key chooses one release path; no client fuel or targets."""
import unittest

import domain_engine as de
from test_domain_geometry import actor, world, SHRINE, VOID
from web_bridge import ArenaBridge


class ManualFurnaceTest(unittest.TestCase):
    def test_key_three_uses_real_terrain_fuel_without_an_exposed_opponent(self):
        bridge = ArenaBridge("tokyo_10km", materials1024=True)
        self.addCleanup(bridge.close)
        owner = bridge._duelist("ryomen_sukuna")
        opponent = bridge._duelist("gojo_satoru")
        opponent.ai_cooldown = 200.
        opponent.anchor = (300., 0.)  # outside: no AI ignition opportunity
        manager = bridge.game.domain_manager

        def key(k=""):
            return bridge.apply_command(dict(type="player_control", actor_id=owner.identifier,
                                             active=True, skill_key=k, view="first_person", yaw=0., pitch=0.))

        self.assertTrue(key()["ok"])
        self.assertTrue(bridge.apply_command(dict(type="cast_skill", actor_id=owner.identifier,
                                                  skill="malevolent_shrine"))["ok"])
        dom = manager.active[owner.identifier]
        self.assertEqual(dom.dust_fuel, 0.)
        for i in range(100):
            if not i % 8:
                key()
            bridge.advance(.05)
            if dom.dust_fuel == 100.:
                break
        self.assertEqual(dom.dust_fuel, 100.)
        self.assertFalse(manager.is_furnace_charging(owner.identifier))
        ack = key("3")
        self.assertTrue(ack["ok"], ack)
        self.assertEqual(ack["variant"], "shrine_furnace")
        self.assertIsNone(bridge.director.active_chant)
        self.assertEqual(manager.actor_status(owner)["furnace"]["state"], "charging")
        for k in ("3", "1", "6"):
            self.assertEqual(key(k)["reason"], "cast_busy")
        self.assertTrue(key()["ok"])
        for _ in range(17):
            bridge.advance(.05)
        self.assertEqual(dom.dust_fuel, 100.)
        self.assertFalse(manager._furnace_waves)
        bridge.advance(.05)
        self.assertEqual(manager.actor_status(owner)["furnace"]["state"], "spent")
        self.assertEqual(dom.dust_fuel, 0.)
        self.assertEqual(len(manager._furnace_waves), 1)
        snap = bridge.public_state()
        charge, release = [e for e in snap["domain_events"] if e["kind"].startswith("furnace_")]
        self.assertEqual([charge["kind"], release["kind"]], ["furnace_charge", "furnace_release"])
        self.assertAlmostEqual(release["at"]-charge["at"], .9)
        for event in charge, release:
            self.assertIsNone(event["target"])
            self.assertEqual(event["cast_id"], ack["cast_id"])
            self.assertEqual(event["point"], [round(v, 4) for v in dom.center])
            self.assertEqual((event["radius"], event["terrain_speed"], event["shockwave_distance"],
                              event["shockwave_speed"]), (200., 55., 100., 80.))
        self.assertEqual(release["fuel_used"], 100.)
        self.assertFalse(any(p["skill"] == "fuga_flame" for p in snap["projectiles"]))
        # Once spent, later key presses use the original ordinary flame.
        self.assertTrue(key("3")["ok"])
        self.assertEqual(bridge.director.active_chant.spec.skill, "fuga_flame")

    def test_manual_interruptions_preserve_fuel_and_never_switch_to_an_ai_target(self):
        for interruption in ("stun", "leaving", "control", "clash", "break"):
            with self.subTest(interruption=interruption):
                owner = actor("caster", "b", 0., skill=SHRINE.domain_id)
                owner.preset = "ryomen_sukuna"
                owner._player_controlled = True
                enemy = actor("enemy", "a", 2., skill=VOID.domain_id)
                enemy.ai_telegraph = 8.
                game, manager = world(owner, enemy), de.DomainManager()
                dom = manager.expand(game, owner, SHRINE)
                dom.dust_fuel = 99.
                self.assertIsNone(manager.request_player_furnace(game, owner))
                dom.dust_fuel = 100.
                self.assertIsNone(manager.request_player_furnace(game, enemy))
                owner._player_controlled = False
                self.assertFalse(manager.request_player_furnace(game, owner)["ok"])
                owner._player_controlled = True
                ack = manager.request_player_furnace(game, owner)
                self.assertTrue(ack["ok"])
                manager.update(game, .3)
                if interruption == "stun":
                    owner.stagger_remaining = 1.
                elif interruption == "leaving":
                    owner.anchor = (dom.spec.radius + 1., 0.)
                elif interruption == "control":
                    owner._player_controlled = False
                elif interruption == "clash":
                    manager.expand(game, enemy, VOID)
                else:
                    manager.notify_owner_damaged(game, owner.identifier, dom.max_maintain_hp)
                manager.update(game, .61)
                self.assertFalse(manager.is_furnace_charging(owner.identifier))
                self.assertEqual(dom.dust_fuel, 100.)
                self.assertFalse(dom.fuga_detonated)
                events = [e for e in manager.domain_events if e["kind"].startswith("furnace_")]
                self.assertEqual([e["kind"] for e in events], ["furnace_charge", "furnace_cancel"])
                self.assertEqual([e["cast_id"] for e in events], [ack["cast_id"]] * 2)
