"""A HUD panel reports authoritative beats, never a merely attempted release."""
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

import anime_director


def fighter(identifier, preset, x):
    return NS(identifier=identifier, preset=preset, anchor=(x, 0.0), base_y=0.0,
              alive=True, roster_visible=True, freeze_remaining=0.0, time_lock_remaining=0.0,
              domain_burnout=0.0, ai_cast_count=0, ai_pending_skill="", ai_telegraph=0.0,
              ai_target_id="", _player_controlled=False)


class ChantHudTruthTest(unittest.TestCase):
    def setUp(self):
        self.actors = {
            "g": fighter("g", "gojo_satoru", -15.0),
            "s": fighter("s", "ryomen_sukuna", 15.0),
        }
        self.game = NS(elapsed=0.0, roster=NS(actors=self.actors), _set_message=Mock(), combat_feel=Mock())
        self.bridge = NS(
            game=self.game, _actor=self.actors.get, _spawn_skill=Mock(return_value=True),
            _opponent=lambda actor: self.actors["g" if actor.identifier == "s" else "s"],
            _open_domain=Mock(return_value=object()),
        )
        self.director = anime_director.AnimeBattleDirector()
        self.director._step_gojo_limitless_and_rct = Mock()
        self.director._step_limitless_orbs = Mock()

    def events(self):
        return self.director.serialize()["hud_chants"]

    def step(self, dt):
        self.game.elapsed += dt
        self.director.step(self.bridge, dt)

    def test_show_line_then_real_name_exactly_once(self):
        s = self.actors["s"]
        self.assertTrue(self.director.start_chant(self.bridge, s, "fuga_flame"))
        self.assertEqual([(e["phase"], e["text"]) for e in self.events()], [("line", "灶")])
        self.step(1.1)  # final library beat is the trigger name; hold until release
        self.assertEqual([e["phase"] for e in self.events()], ["line"])
        self.assertFalse(self.director.serialize()["chant"]["released"])
        self.step(1.1)
        self.step(0.05)
        self.bridge._spawn_skill.assert_called_once_with(s, "fuga_flame")
        (event,) = self.events()
        self.assertEqual((event["phase"], event["text"]), ("release", "灶 · 「开」"))
        self.assertEqual(event["step"], 1)
        self.assertGreater(event["remaining"], 1.0)

    def test_failed_release_is_interrupted_and_starts_no_effect(self):
        s = self.actors["s"]
        self.bridge._open_domain.return_value = None
        self.assertTrue(self.director.start_chant(self.bridge, s, "malevolent_shrine"))
        self.step(2.31)
        self.assertEqual([e["phase"] for e in self.events()], ["interrupted"])
        self.assertEqual(self.events()[0]["text"], "咏唱中断")
        self.assertFalse(self.director.serialize()["signature_beams"])
        self.assertIsNone(self.director.serialize()["chant"])

    def test_freeze_and_defeat_cancel_without_damage_and_reset_ids_increase(self):
        s = self.actors["s"]
        for injury in ("time_lock_remaining", "freeze_remaining", "defeated"):
            with self.subTest(injury=injury):
                self.assertTrue(self.director.start_chant(self.bridge, s, "fuga_flame"))
                old_id = self.events()[-1]["id"]
                if injury == "defeated":
                    s.alive = False
                else:
                    setattr(s, injury, 0.5)
                self.step(0.1)
                self.assertEqual(self.events()[-1]["phase"], "interrupted")
                self.assertGreater(self.events()[-1]["id"], old_id)
                self.assertIsNone(self.director.serialize()["chant"])
                self.bridge._spawn_skill.assert_not_called()
                s.alive = True
                s.time_lock_remaining = s.freeze_remaining = 0.0
                self.director.reset()
                self.assertFalse(self.events())

    def test_multiple_ai_hud_tracks_and_exact_dispatch_proof(self):
        g, s = self.actors["g"], self.actors["s"]
        g.ai_pending_skill, s.ai_pending_skill = "lapse_blue", "fuga_flame"
        g.ai_telegraph = s.ai_telegraph = 0.8
        self.step(0.05)
        first = self.events()
        self.assertEqual({e["actor_id"] for e in first}, {"g", "s"})
        self.assertEqual(len({e["cast_id"] for e in first}), 2)
        old_casts = {e["actor_id"]: e["cast_id"] for e in first}
        g.ai_telegraph = 0.05
        self.step(0.05)
        gojo_beats = [e["step"] for e in self.events() if e["actor_id"] == "g"]
        self.assertEqual(gojo_beats, [0, 1, 2])
        for actor in (g, s):
            actor.ai_cast_count += 1
            actor.ai_telegraph = 0
            actor.ai_pending_skill = ""
        g._chant_hud_release = ("lapse_blue", g.ai_cast_count)
        s._chant_hud_release = ("dismantle", s.ai_cast_count)  # another skill did not prove Fuga
        self.step(0.05)
        last = self.events()[-2:]
        self.assertEqual([(e["actor_id"], e["phase"], e["cast_id"]) for e in last], [
            ("g", "release", old_casts["g"]), ("s", "interrupted", old_casts["s"]),
        ])
        self.step(0.05)
        self.assertEqual(self.events()[-2:], [
            {**e, "remaining": round(e["remaining"] - 0.05, 3)} for e in last
        ])
        self.bridge._spawn_skill.assert_not_called()

    def test_takeover_closes_previous_ai_tell_before_new_first_line(self):
        g, s = self.actors["g"], self.actors["s"]
        g.ai_pending_skill, s.ai_pending_skill = "lapse_blue", "fuga_flame"
        g.ai_telegraph = s.ai_telegraph = 0.8
        self.step(0.05)
        g._player_controlled = True
        self.assertTrue(self.director.start_chant(self.bridge, g, "reversal_red"))
        self.step(0.05)
        self.assertEqual([(e["skill"], e["phase"]) for e in self.events() if e["actor_id"] == "g"],
                         [("lapse_blue", "line"), ("lapse_blue", "interrupted"), ("reversal_red", "line")])
        self.assertEqual(self.events()[-1]["text"], "位相")
        self.assertEqual([e["phase"] for e in self.events() if e["actor_id"] == "s"], ["line"])

    def test_world_slash_keeps_locked_aim_and_only_names_an_accepted_release(self):
        s, g = self.actors["s"], self.actors["g"]
        for succeeds in (True, False):
            with self.subTest(succeeds=succeeds), patch("shinjuku_duel.world_slash_ready", return_value=True):
                g.anchor = (-15.0, 0.0)
                self.bridge._spawn_skill.reset_mock()
                self.bridge._spawn_skill.return_value = succeeds
                self.assertTrue(self.director.start_chant(self.bridge, s, "world_cutting_slash"))
                g.anchor = (-15.0, 12.0)  # evasion doesn't steer the locked ray at release
                self.step(2.5)
                self.bridge._spawn_skill.assert_called_once()
                self.assertEqual(self.bridge._spawn_skill.call_args.kwargs["aim"][2], 0.0)
                self.assertEqual(self.events()[-1]["phase"], "release" if succeeds else "interrupted")
                self.assertEqual(s._duel_manual_slash_until, 0.0)
                self.assertEqual(bool(self.director.serialize()["signature_beams"]), succeeds)
                self.director.reset()
