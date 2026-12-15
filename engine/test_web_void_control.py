"""End-to-end bridge inputs obey the DomainManager's real spatial sure-hit control."""
import unittest

import blue_field
import boss_ai
import tactical_combat
import domain_engine
from web_bridge import ArenaBridge


class WebVoidControlTest(unittest.TestCase):
    def setUp(self):
        self.bridge = ArenaBridge("shibuya_crossing")
        self.addCleanup(self.bridge.close)
        self.game = self.bridge.game
        self.director = self.bridge.director
        self.gojo = self.bridge._duelist("gojo_satoru")
        self.sukuna = self.bridge._duelist("ryomen_sukuna")
        self.gojo.anchor, self.sukuna.anchor = (-4., -40.), (0., -40.)
        self.gojo.base_y = self.sukuna.base_y = 0.
        self.gojo.ai_cooldown = self.sukuna.ai_cooldown = 99.
        self.assertTrue(self.command("player_control")["ok"])

    def command(self, kind, actor=None, **extra):
        return self.bridge.apply_command({"type": kind, "actor_id": (actor or self.sukuna).identifier, **extra})

    def exposed(self):
        ack = self.command("cast_skill", self.gojo, skill="unlimited_void")
        self.assertTrue(ack["ok"], ack)
        self.bridge.advance(.04)
        self.assertTrue(domain_engine.void_controlled(self.sukuna))

    def state_of(self, actor):
        return next(a for a in self.bridge.public_state()["actors"] if a["id"] == actor.identifier)

    def test_real_exposure_rejects_all_actor_command_routes_and_clears_outside(self):
        self.assertTrue(self.command("set_loadout", slot="LMB", components=["dismantle"])["ok"])
        self.assertTrue(self.command("set_loadout", slot="1", components=["dismantle"])["ok"])
        self.exposed()
        start = self.sukuna.anchor
        traces = tuple(self.game.combat_feel.projectiles)
        # The server must check the actor, not a supplied lock, view mode or key label.
        for kind, extras in (
            ("player_control", {"forward": 1.}),
            ("player_control", {"strafe": -1.}),
            ("player_control", {"dash": True, "forward": 1.}),
            ("player_control", {"skill_key": "1"}),
            ("player_control", {"skill_key": "4", "forward": 1., "dash": True, "active": False}),
            ("player_dash", {}),
            ("player_traverse", {"forward": 1., "pitch": 1.}),
            ("player_attack", {}),
            ("player_attack", {"view": "first_person", "yaw": 0., "pitch": 0.}),
            ("cast_skill", {"skill": "summon_mahoraga"}),
            ("cast_skill", {"skill": "dismantle"}),
            ("cast_skill", {"skill": "malevolent_shrine"}),
            ("cast_loadout", {"slot": "LMB"}),
            ("rct_ct_recovery", {}),
            ("domain_clash", {"restage": True}),
            ("prompt_rule", {"prompt": "宿傩释放捌"}),
        ):
            with self.subTest(kind=kind, extras=extras):
                self.assertTrue(self.command("player_control")["ok"])  # heartbeat remains legal
                result = self.command(kind, void_controlled=False, **extras)
                self.assertFalse(result["ok"], result)
                self.assertEqual("void_control", result["reason"])
                self.assertEqual(self.sukuna.identifier, result["actor"])
        after = self.state_of(self.sukuna)
        self.assertTrue(after["void_controlled"])
        self.assertEqual("stun", after["pose"])
        self.assertEqual(start, self.sukuna.anchor)
        self.assertEqual(traces, tuple(self.game.combat_feel.projectiles))
        self.assertIsNone(self.director.active_chant)
        self.assertFalse(self.bridge._manual_cleave)
        self.assertEqual(0., self.sukuna._jump_vy)

        self.sukuna.anchor = (self.gojo.anchor[0] + 38., self.gojo.anchor[1])
        self.bridge.advance(.04)
        self.assertFalse(self.state_of(self.sukuna)["void_controlled"])
        self.assertNotIn("VOID FROZEN", self.state_of(self.sukuna)["tags"])
        self.assertTrue(self.command("player_control", forward=1.)["ok"])

    def test_neutralized_overlap_does_not_hard_control_either_fighter(self):
        self.assertTrue(self.command("domain_clash")["ok"])
        self.bridge.advance(.04)
        self.assertIsNotNone(self.game.domain_manager.clash)
        for actor in (self.gojo, self.sukuna):
            self.assertFalse(self.state_of(actor)["void_controlled"])
        before = self.sukuna.anchor
        self.assertTrue(self.command("player_control", forward=1., view="first_person", yaw=0., pitch=0.)["ok"])
        self.assertNotEqual(before, self.sukuna.anchor)

    def test_tokyo_shrine_break_ends_live_clash_and_void_interrupts_parry(self):
        b = ArenaBridge("tokyo_10km", materials1024=True)
        self.addCleanup(b.close)
        g, s = b._duelist("gojo_satoru"), b._duelist("ryomen_sukuna")
        dm = b.game.domain_manager
        self.assertTrue(b.apply_command({"type": "player_control", "actor_id": g.identifier})["ok"])
        self.assertTrue(b.apply_command({"type": "domain_clash", "restage": True})["ok"])
        b.advance(.033)
        self.assertTrue(all("CLASH" in a["tags"] for a in b.public_state()["actors"]))
        self.assertFalse(domain_engine.void_controlled(s))
        # A valid defensive read just before a field loss used to stay live
        # through the entire lock and deal counter damage while stunned.
        counter = tactical_combat.plan_tactical_counter(s, g, "melee_strike", 2.)
        self.assertEqual(counter.action, "clash_counter")
        s._active_counter, s._tactical_active_timer = counter, .9
        dm.notify_owner_damaged(b.game, s.identifier, dm.active[s.identifier].maintain_hp)
        b.advance(.033)
        self.assertIsNone(dm.clash)
        self.assertTrue(s.domain_clashed)
        self.assertTrue(all("CLASH" not in a["tags"] for a in b.public_state()["actors"]))
        self.assertFalse(domain_engine.void_controlled(s))  # no retroactive damage
        b.advance(.033)
        start, count = s.anchor, s.ai_cast_count
        for _ in range(5):
            b.advance(.033)
            state = next(a for a in b.public_state()["actors"] if a["id"] == s.identifier)
            self.assertEqual(state["void_control"], {"active": True, "sources": [g.identifier]})
            self.assertEqual(state["pose"], "stun")
            self.assertEqual((s.anchor, s.ai_cast_count), (start, count))
        self.assertIsNone(s._active_counter)
        self.assertEqual(tactical_combat.plan_tactical_counter(s, g, "melee_strike", 2.).action, "none")
        before = g.hp
        boss_ai._apply_damage_to_actor(b.game, g, s, "melee_strike", boss_ai.resolve_profile(g))
        self.assertEqual(g.hp, before)

    def test_domain_contact_cancels_queued_cleave_without_release_or_damage(self):
        ack = self.command("player_control", skill_key="2", view="first_person", yaw=1.57, pitch=0.)
        self.assertTrue(ack.get("windup"), ack)
        self.assertIsNotNone(self.state_of(self.sukuna)["skill_windup"])
        self.exposed()
        before = self.gojo.hp
        self.assertFalse(self.bridge._manual_cleave)
        self.assertIsNone(self.state_of(self.sukuna)["skill_windup"])
        for _ in range(12):
            self.bridge.advance(.04)
        self.assertFalse(self.state_of(self.sukuna)["skill_release"])
        self.assertEqual(before, self.gojo.hp)
        self.assertFalse(any(c["skill"] == "cleave" for c in self.bridge.public_state()["skill_contacts"]))

    def test_domain_contact_cancels_in_progress_chant_exactly_once(self):
        self.assertTrue(self.command("player_control", skill_key="3", view="first_person", yaw=1.57, pitch=0.)["ok"])
        chant = self.director.active_chant
        self.assertEqual("fuga_flame", chant.spec.skill)
        self.exposed()
        self.assertIsNone(self.director.active_chant)
        for _ in range(4):
            self.bridge.advance(.04)
        cues = [e for e in self.director.serialize()["hud_chants"] if e["cast_id"] == f"manual:{chant.chant_id}"]
        self.assertEqual(1, sum(e["phase"] == "interrupted" for e in cues), cues)
        self.assertFalse(any(e["phase"] == "release" for e in cues))
        self.assertFalse(chant.released)
        self.assertFalse(any(p.skill_name == "fuga_flame" for p in self.game.combat_feel.projectiles))

    def test_void_breaks_old_shift_drive_without_disabling_vertical_physics(self):
        # Stay outside passive body separation; it's external physics and should continue.
        self.gojo.anchor = (-14., -40.)
        self.sukuna.base_y = 4.
        self.sukuna._jump_vy = -3.
        self.sukuna._traverse_axis = (0., -1.)
        self.sukuna._traverse_drive = .5
        self.sukuna._traverse_in_air = True
        self.sukuna._traverse_mode = "wall_run"
        before = self.sukuna.anchor
        self.exposed()
        self.assertEqual(0., self.sukuna._traverse_drive)
        self.bridge.advance(.04)
        self.assertEqual(before, self.sukuna.anchor)
        self.assertLess(self.sukuna._jump_vy, -3.)
        self.assertLess(self.sukuna.base_y, 4.)

    def test_blue_focus_and_ride_interrupt_but_existing_field_survives(self):
        self.sukuna.anchor = (10., -40.)
        self.assertTrue(self.command("player_control", self.gojo)["ok"])
        orb = blue_field.create(self.director, self.bridge, self.gojo, (0., 3.4, -55.), placement=(-4., 3.4, -48.))
        cmd = {"field_id": orb["id"], "mode": "stronger"}
        self.assertTrue(self.command("blue_focus", self.gojo, **cmd)["ok"])
        orb["ride_left"] = .17
        # Use a second caster with the same blueprint to exercise generic rules.
        spec = domain_engine.get_actor_domain_spec(self.gojo)
        self.assertTrue(self.game.domain_manager.expand(self.game, self.sukuna, spec))
        self.bridge.advance(.04)
        self.assertTrue(domain_engine.void_controlled(self.gojo))
        self.assertIn(orb, self.director.limitless_orbs)
        self.assertEqual(1, orb["level"])
        self.assertIsNone(orb["focus"])
        self.assertEqual(0., orb["ride_left"])
        self.assertEqual((-4., -40.), self.gojo.anchor)
        denied = self.command("blue_focus", self.gojo, **cmd)
        self.assertEqual("void_control", denied["reason"])
        self.assertEqual(orb["id"], denied["field_id"])


if __name__ == "__main__":
    unittest.main()
