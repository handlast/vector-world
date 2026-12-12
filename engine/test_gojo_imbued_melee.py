"""Acceptance tests for Gojo Blue/Red charge -> imbued melee punch & Blue/Red radius alignment."""
import copy
import math
import unittest

import numpy as np

import blue_field
import melee_combos as mc
import scene_destruction as sd
import skill_scene_interactions as scene_skills
import web_bridge


class GojoImbuedMeleeTests(unittest.TestCase):
    def setUp(self):
        self.bridge = web_bridge.ArenaBridge("shinjuku_ruins")
        self.addCleanup(self.bridge.close)
        self.game = self.bridge.game
        self.game.time_scale = 1.0
        self.gojo = self.bridge._duelist("gojo_satoru")
        self.sukuna = self.bridge._duelist("ryomen_sukuna")
        for a in (self.gojo, self.sukuna):
            a.ai_cooldown = 900.0
            a._player_controlled = True
            a._last_player_input_at = 10000.0
            a.hp = a.max_hp = 1000.0
        self._ground_y = self.game.collision.support_height(0.0, 20.0, 0.0)
        self.gojo.anchor, self.gojo.base_y = (0.0, 20.0), self._ground_y
        self.sukuna.anchor, self.sukuna.base_y = (0.0, 17.5), self._ground_y

    def _start_chant(self, skill: str):
        ok = self.bridge.director.start_chant(self.bridge, self.gojo, skill)
        self.assertTrue(ok, f"Failed to start chant for {skill}")
        self.assertIsNotNone(self.bridge.director.active_chant)
        self.assertEqual(self.bridge.director.active_chant.spec.skill, skill)
        # Keep Gojo at the test melee stance (start_chant repositions in duel staging)
        self.gojo.anchor = (0.0, 20.0)
        self.gojo.base_y = self._ground_y

    def _spawn_loose_debris(self, pos):
        sd._ensure_state(self.game)
        idx = np.array([0], dtype=np.intp)
        c = np.array(pos, dtype=float)
        blk = sd.RigidBlock(
            indices=idx,
            base_positions=c.reshape(1, 3).copy(),
            local_pts=np.zeros((1, 3), dtype=float),
            centroid=c.copy(),
            velocity=np.zeros(3, dtype=float),
            omega=np.zeros(3, dtype=float),
            radius_y=0.4,
            settled=False,
        )
        chunk = sd.DebrisChunk(idx, [blk], 3.0, "test_rubble", tuple(pos))
        self.game.debris_chunks.append(chunk)
        return blk

    def test_1_blue_punch_pulls_enemy_and_loose_debris_without_pulling_buildings(self):
        self._start_chant("lapse_blue")
        debris = self._spawn_loose_debris((3.0, self.gojo.base_y + 1.5, 17.5))
        # Place Sukuna at 3.2m in front of Gojo (within 3.5m reach, farther than 1.6m hold distance)
        self.sukuna.anchor = (0.0, 16.8)
        dist_before = math.dist(self.gojo.anchor, self.sukuna.anchor)

        res = self.bridge.apply_command({
            "type": "player_attack", "actor_id": self.gojo.identifier,
            "view": "first_person", "yaw": 0.0, "pitch": 0.0,
        })
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["imbued"]["skill"], "lapse_blue")
        self.assertEqual(res["imbued"]["pull_duration"], mc.BLUE_PUNCH_PULL_DURATION)
        self.assertGreaterEqual(res["imbued"]["debris_moved"], 1)
        # Debris velocity must point inward toward contact (negative X from x=3.0 -> x=0.0)
        self.assertLess(float(debris.velocity[0]), -0.5)

        # Advance through pull duration -> Sukuna pulled tightly toward fist front (~1.6m)
        for _ in range(10):
            self.bridge.advance(0.05)
        dist_after = math.dist(self.gojo.anchor, self.sukuna.anchor)
        self.assertLess(dist_after, dist_before - 0.5)
        self.assertAlmostEqual(dist_after, mc.BLUE_PUNCH_HOLD_DISTANCE, delta=0.45)

    def test_2_red_punch_knockback_and_049m_inside_vs_051m_outside(self):
        self._start_chant("reversal_red")
        self.sukuna.anchor = (0.0, 17.5)
        debris = self._spawn_loose_debris((2.0, self.gojo.base_y + 2.0, 17.5))

        # Precompute exact FPS hit_pos so we can place probes at 0.49m and 0.51m from real contact
        sight = self.bridge._fps_aim(self.gojo, {"view": "first_person", "yaw": 0.0, "pitch": 0.0})
        hit_d, opp, _ = self.bridge._fps_trace(self.gojo, sight, 3.5)
        self.assertIs(opp, self.sukuna)
        hx, hy, hz = sight.point(hit_d)

        def make_bystander(ident, dx):
            b = copy.copy(self.sukuna)
            b.identifier = ident
            b.anchor = (hx + dx, hz)
            b.hp = b.max_hp = 1000.0
            b.size = 0.05
            b.knockback_vel = [0.0, 0.0]
            self.game.roster.actors[ident] = b
            return b

        in_049 = make_bystander("bystander_049m", 0.49)
        out_051 = make_bystander("bystander_051m", 0.51)

        # Disable random Black Flash for deterministic damage verification
        self.gojo._force_next_black_flash = False
        old_chance = mc.BLACK_FLASH_BASE_CHANCE
        mc.BLACK_FLASH_BASE_CHANCE = 0.0
        try:
            res = self.bridge.apply_command({
                "type": "player_attack", "actor_id": self.gojo.identifier,
                "view": "first_person", "yaw": 0.0, "pitch": 0.0,
            })
        finally:
            mc.BLACK_FLASH_BASE_CHANCE = old_chance

        self.assertTrue(res["ok"], res)
        self.assertEqual(res["imbued"]["skill"], "reversal_red")
        self.assertEqual(res["imbued"]["shockwave_radius"], 0.50)
        # Primary target knocked back along punch direction (-Z)
        self.assertLess(self.sukuna.anchor[1], 17.0)
        self.assertLess(self.sukuna.knockback_vel[1], -5.0)
        # Primary target took base melee damage + explosion damage ONCE
        expected_primary_hp = 1000.0 - res["damage"] - mc.RED_PUNCH_EXPLOSION_DAMAGE
        self.assertAlmostEqual(self.sukuna.hp, expected_primary_hp, places=2)
        # 0.49m inside shockwave -> takes explosion damage once
        self.assertAlmostEqual(in_049.hp, 1000.0 - mc.RED_PUNCH_EXPLOSION_DAMAGE, places=2)
        # 0.51m outside shockwave -> untouched (0 damage)
        self.assertEqual(out_051.hp, 1000.0)
        # Debris pushed outward (+X from x=2.0 away from x=0.0)
        self.assertGreater(float(debris.velocity[0]), 0.5)

    def test_3_whiffed_imbued_punch_emits_no_shock_and_does_not_carry_over(self):
        self._start_chant("reversal_red")
        rings_before = len(self.game.combat_feel.shock_rings)
        # Aim straight away from Sukuna -> whiff
        res = self.bridge.apply_command({
            "type": "player_attack", "actor_id": self.gojo.identifier,
            "view": "first_person", "yaw": math.pi, "pitch": 0.0,
        })
        self.assertFalse(res["ok"])
        self.assertEqual(res["reason"], "aim_miss")
        self.assertEqual(res["imbued_consumed"], "reversal_red")
        self.assertIsNone(self.bridge.director.active_chant)
        self.assertEqual(len(self.game.combat_feel.shock_rings), rings_before)
        self.assertEqual(self.sukuna.hp, 1000.0)

        # Next punch hitting Sukuna must be a plain un-imbued punch (no carry-over)
        next_res = self.bridge.apply_command({
            "type": "player_attack", "actor_id": self.gojo.identifier,
            "view": "first_person", "yaw": 0.0, "pitch": 0.0,
        })
        self.assertTrue(next_res["ok"])
        self.assertNotIn("imbued", next_res)

    def test_4_converted_blue_or_red_never_launches_original_projectile(self):
        for skill in ("lapse_blue", "reversal_red"):
            self.game.combat_feel.projectiles.clear()
            self.gojo.anchor, self.gojo.base_y = (0.0, 20.0), self._ground_y
            self.sukuna.anchor, self.sukuna.base_y = (0.0, 17.5), self._ground_y
            self._start_chant(skill)
            res = self.bridge.apply_command({
                "type": "player_attack", "actor_id": self.gojo.identifier,
                "view": "first_person", "yaw": 0.0, "pitch": 0.0,
            })
            self.assertTrue(res["ok"])
            self.assertEqual(res["imbued"]["skill"], skill)
            self.assertIsNone(self.bridge.director.active_chant)

            # Advance well past normal chant release time (2.5s)
            for _ in range(50):
                self.bridge.advance(0.05)
                self.assertFalse(
                    any(p.skill_name == skill for p in self.game.combat_feel.projectiles),
                    f"Converted {skill} must never fire its original projectile",
                )
            self.sukuna.anchor = (0.0, 17.5)
            self.sukuna.hp = 1000.0

    def test_5_blue_tier_radii_8_13_18_and_red_no_bystander_splash(self):
        # Blue tiers must be strictly 8 / 13 / 18m
        self.assertEqual(blue_field.RADII, (0.0, 8.0, 13.0, 18.0))
        # Red terrain destruction radius = 6.8m, loose debris radius = 6.8 * 1.5 = 10.2m
        red_rule = scene_skills.rule("reversal_red")
        self.assertAlmostEqual(red_rule.radius, 6.8, places=4)
        self.assertAlmostEqual(red_rule.radius * 1.5, 10.2, places=4)

        # Tier-1 flying Blue projectile must NOT pull an actor at 8.5m, but MUST pull at 7.5m
        self.game.combat_feel.projectiles.clear()
        proj = self.game.combat_feel.spawn_projectile(
            self.gojo.identifier, self.gojo.faction, "lapse_blue",
            (0.0, self._ground_y + 3.4, 0.0), (0.0, self._ground_y + 3.4, -20.0),
            power=40.0, dest_mode="uproot", dest_radius=7.2, strength=1.2,
        )
        # Keep projectile hovering near origin during this single step
        proj.velocity = [0.0, 0.0, -0.01]
        far_actor = copy.copy(self.sukuna)
        far_actor.identifier = "blue_probe_8_5m"
        far_actor.anchor = (8.5, 0.0)
        far_actor.hp = far_actor.max_hp = 1000.0
        self.game.roster.actors[far_actor.identifier] = far_actor

        self.sukuna.anchor = (7.5, 0.0)
        self.game.combat_feel.step_projectiles(self.game, 0.05)
        self.assertEqual(far_actor.anchor, (8.5, 0.0), "Tier-1 Blue must not pull beyond 8.0m")
        self.assertLess(self.sukuna.anchor[0], 7.5, "Tier-1 Blue must pull within 8.0m")

        # Direct Red actor hit must NOT splash damage onto a bystander 3.5m away
        self.game.combat_feel.projectiles.clear()
        self.sukuna.anchor = (0.0, -6.0)
        self.sukuna.hp = 1000.0
        bystander = copy.copy(self.sukuna)
        bystander.identifier = "red_bystander"
        bystander.anchor = (4.5, -6.0)
        bystander.hp = bystander.max_hp = 1000.0
        self.game.roster.actors[bystander.identifier] = bystander

        self.game.combat_feel.spawn_projectile(
            self.gojo.identifier, self.gojo.faction, "reversal_red",
            (0.0, self._ground_y + 3.4, -1.0), (0.0, self._ground_y + 3.4, -10.0),
            power=58.0, dest_mode="blast", dest_radius=6.8, strength=1.35,
        )
        for _ in range(10):
            self.game.combat_feel.step_projectiles(self.game, 0.02)
        self.assertLess(self.sukuna.hp, 1000.0, "Primary target must take direct Red hit")
        self.assertEqual(bystander.hp, 1000.0, "Direct Red actor hit must not splash bystanders")


if __name__ == "__main__":
    unittest.main()
