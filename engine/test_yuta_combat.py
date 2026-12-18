"""Live command path with a deterministic clock and stationary sparring partner."""
import math
import unittest

import actor_cues
from web_bridge import ArenaBridge
import yuta_combat as y


class PairPlaytest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge = ArenaBridge("shibuya_scramble", fighter="yuta", pilot=True)
        cls.game = cls.bridge.game
        cls.owner = cls.bridge._duelist(y.YUTA)
        cls.target = cls.bridge._duelist("ryomen_sukuna")

    @classmethod
    def tearDownClass(cls):
        cls.bridge.close()

    def setUp(self):
        p, s = self.owner, self.target
        self.game.domain_manager.reset()
        self.game.elapsed += 1
        for actor in (p, s):
            actor._player_controlled = True
            actor.domain_burnout = actor.time_lock_remaining = actor._domain_energy_spent = 0.
            actor._pair_cast = actor._rika_id = None
            actor._pair_cd = {}
            actor._pair_chain = 0.
        p.anchor, s.anchor = (-7., 0.), (-4.5, 0.)
        p.base_y = s.base_y = 0.

    def cast(self, key, yaw=-math.pi/2):
        return self.bridge.apply_live_command(
            {"type": "player_attack" if key == "LMB" else "player_control",
             "actor_id": self.owner.identifier, "active": True, "skill_key": key,
             "view": "first_person", "yaw": yaw, "pitch": 0.})

    def step(self, dt, domain=False):
        self.game.elapsed += dt
        y.advance(self.bridge)
        if domain:
            self.game.domain_manager.update(self.game, dt)

    def test_three_cuts_release_then_miss(self):
        for skill in y.SLASHES:
            hp = self.target.hp
            self.assertEqual(self.cast("LMB")["skill"], skill)
            self.assertEqual(actor_cues.sample(self.owner, self.game.elapsed)["stage"], "windup")
            self.assertFalse(self.cast("LMB")["ok"])
            self.step(.04)
            self.assertEqual(self.target.hp, hp)
            self.step(.15)
            self.assertLess(self.target.hp, hp)
            self.assertEqual(actor_cues.sample(self.owner, self.game.elapsed)["stage"], "release")
            self.step(.37)
            self.assertIsNone(actor_cues.sample(self.owner, self.game.elapsed))
        hp = self.target.hp
        self.assertTrue(self.cast("LMB", math.pi/2)["ok"])
        self.step(.25)
        self.assertEqual(self.target.hp, hp)

    def test_bond_copy_and_expiry(self):
        self.assertEqual(self.cast("2")["reason"], "need_rika")
        self.assertTrue(self.cast("1")["ok"])
        self.step(.33)
        ally = y.companion(self.game, self.owner)
        self.assertEqual(ally.faction, self.owner.faction)
        self.assertEqual(ally.hp, 840)
        self.step(.4)
        self.assertTrue(self.cast("2")["ok"])
        self.step(.24)
        self.assertGreater(self.target.time_lock_remaining, 0)
        self.step(.4)
        self.assertEqual(self.cast("2")["reason"], "cooldown")
        for key in ("3", "6"):
            hp = self.target.hp
            self.assertTrue(self.cast(key)["ok"])
            self.step(.6)
            self.assertLess(self.target.hp, hp)
            self.step(.52)
        self.step(300.)
        self.assertFalse(ally.roster_visible)
        self.assertEqual(self.cast("1")["reason"], "bond_spent")
        self.assertEqual(self.cast("3")["reason"], "need_rika")

    def test_domain_draw_cancel_and_clash(self):
        self.assertTrue(self.cast("5")["ok"])
        domain = y.field(self.game, self.owner)
        wire = next(d for d in self.bridge.public_state()["domains"] if d["owner"] == self.owner.identifier)
        self.assertEqual((wire["id"], wire["display_name"], wire["type"], wire["radius"], wire["tint_rgb"]),
                         (domain.spec.domain_id, domain.spec.display_name, domain.spec.domain_type,
                          domain.spec.radius, list(domain.spec.tint_rgb)))
        n = len(domain._copies)
        self.assertGreater(n, 8)
        self.assertEqual(self.cast("4")["reveal"], domain._held)
        self.assertEqual(len(domain._copies), n-1)
        self.step(.23, True)
        self.assertTrue(self.cast("4")["ok"])
        self.assertIsNone(domain._held)
        self.step(.31, True)
        self.assertIn(self.target.identifier, domain.last_contact_at)
        self.assertNotIn(self.owner.identifier, domain.last_contact_at)
        self.assertTrue(self.bridge._open_domain(self.target, "malevolent_shrine"))
        at = domain.last_contact_at[self.target.identifier]
        self.step(.3, True)
        self.assertEqual(domain.last_contact_at[self.target.identifier], at)
        self.step(.32, True)
        self.assertTrue(self.cast("4")["ok"])
        self.step(.24)
        self.assertTrue(self.cast("4")["ok"])
        self.game.domain_manager.reset()
        hp = self.target.hp
        self.step(.4)
        self.assertEqual(self.target.hp, hp)
        self.assertEqual(self.cast("4")["reason"], "need_domain")

    def test_stun_cancels_windup(self):
        self.assertTrue(self.cast("LMB")["ok"])
        hp = self.target.hp
        self.owner.time_lock_remaining = 1.
        self.step(.2)
        self.assertEqual(self.target.hp, hp)
        self.assertIsNone(self.owner._pair_cast)


class PlayerOwnership(unittest.TestCase):
    def test_live_punch_after_idle(self):
        bridge = ArenaBridge("shibuya_scramble")
        self.addCleanup(bridge.close)
        actor = bridge._duelist("gojo_satoru")
        cmd = {"type":"player_control", "view":"first_person", "actor_id":actor.identifier,
               "yaw":0., "pitch":0., "active":True}
        self.assertTrue(bridge.apply_live_command(cmd)["ok"])
        bridge.game.elapsed += 3
        bridge.director._step_gojo_limitless_and_rct(bridge, .02)
        punch = bridge.apply_live_command({**cmd, "type":"player_attack"})
        self.assertEqual(punch.get("motion"), "wingchun_right_punch", punch)
        self.assertTrue(punch["ok"] or punch["reason"] == "aim_miss", punch)
        self.assertTrue(bridge.apply_live_command({**cmd, "active":False})["ok"])
        self.assertFalse(actor._player_controlled)
