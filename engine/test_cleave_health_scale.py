"""Cleave reads HP on real contact, not on the telegraph or visual frame."""
from types import SimpleNamespace
import unittest

import boss_ai
import shinjuku_duel as duel
import skill_ab
import web_bridge


class CleaveHealthScaleTest(unittest.TestCase):
    def test_scale_caps_at_one_and_uses_caster_maximum(self):
        caster = SimpleNamespace(hp=250.0, max_hp=1000.0)
        for hp, want in ((0.0, 0.0), (250.0, 0.25), (500.0, 0.5), (1000.0, 1.0), (1400.0, 1.0)):
            with self.subTest(hp=hp):
                self.assertEqual(boss_ai.cleave_health_scale(caster, SimpleNamespace(hp=hp)), want)

    def test_standard_bridge_hit_uses_live_hp_and_emits_only_one_contact_per_cast(self):
        bridge = web_bridge.ArenaBridge("shinjuku_ruins")
        self.addCleanup(bridge.close)
        g = bridge._duelist(duel.GOJO_PRESET)
        s = bridge._duelist(duel.SUKUNA_PRESET)
        g.anchor, s.anchor = (-4.0, -4.0), (4.0, -4.0)
        g.domain_burnout = 5.0  # isolate the HP scalar from Infinity
        s.max_hp, s.hp = 1000.0, 700.0
        damage = []
        for n, hp in enumerate((500.0, 1000.0, 1400.0), 1):
            g.hp = hp
            self.assertTrue(bridge.apply_command({"type": "cast_skill", "skill": "cleave"})["ok"])
            contacts = bridge.public_state()["skill_contacts"]
            self.assertEqual(len(contacts), n)
            self.assertEqual((contacts[-1]["kind"], contacts[-1]["target_id"]), ("actor_hit", g.identifier))
            self.assertAlmostEqual(contacts[-1]["damage"], hp - g.hp, places=3)
            damage.append(hp - g.hp)
        self.assertGreater(damage[0], 0.0)
        self.assertAlmostEqual(damage[0] * 2.0, damage[1])
        self.assertAlmostEqual(damage[1], damage[2])

    def test_player_key_has_windup_before_damage_and_finishes_whiffs(self):
        for scenario in ("hit", "whiff", "interrupted"):
            with self.subTest(scenario=scenario):
                bridge = web_bridge.ArenaBridge("shinjuku_ruins")
                try:
                    bridge._start_game(skill_ab.SCENE_ID, scene_path=skill_ab.SCENE_PATH)
                    g = bridge._duelist(duel.GOJO_PRESET)
                    s = bridge._duelist(duel.SUKUNA_PRESET)
                    g.domain_burnout = 5.0
                    g.time_lock_remaining = 5.0
                    g.anchor, s.anchor = (4.0, 4.0), (-1.0, 4.0)
                    g.base_y = s.base_y = 0.0
                    s.ai_cooldown = 999.0
                    cast = {"type": "player_control", "actor_id": s.identifier, "skill_key": "2"}
                    before = g.hp
                    ack = bridge.apply_command(cast)
                    self.assertTrue(ack["windup"])
                    self.assertEqual(bridge.apply_command(cast)["reason"], "cast_busy")
                    owner = lambda: next(a for a in bridge.public_state()["actors"] if a["id"] == s.identifier)
                    intent = owner()["skill_windup"]
                    self.assertEqual(intent["skill"], "cleave")
                    self.assertIsNone(owner()["skill_release"])
                    self.assertEqual(g.hp, before)
                    bridge.advance(.08)
                    self.assertFalse(bridge.public_state()["skill_contacts"])
                    if scenario == "whiff":
                        g.anchor = (-24.0, -4.0)
                    if scenario == "interrupted":
                        s.time_lock_remaining = 1.0
                    for _ in range(5):
                        bridge.advance(.08)
                    self.assertIsNone(owner()["skill_windup"])
                    if scenario == "interrupted":
                        self.assertIsNone(owner()["skill_release"])
                    else:
                        self.assertEqual(owner()["skill_release"]["id"], intent["id"])
                    contacts = bridge.public_state()["skill_contacts"]
                    if scenario == "hit":
                        self.assertEqual([e["skill"] for e in contacts], ["cleave"])
                        self.assertLess(g.hp, before)
                    else:
                        self.assertFalse(contacts)
                        self.assertEqual(g.hp, before)
                finally:
                    bridge.close()
