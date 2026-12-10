import math
import unittest
from unittest import mock

import boss_ai
import melee_combos
import shinjuku_duel
import web_bridge


class FirstPunchTest(unittest.TestCase):
    def setUp(self):
        self.bridge = web_bridge.ArenaBridge("shinjuku_ruins")
        self.gojo = self.bridge._duelist(shinjuku_duel.GOJO_PRESET)
        self.sukuna = self.bridge._duelist(shinjuku_duel.SUKUNA_PRESET)
        self.game = self.bridge.game
        for actor in (self.gojo, self.sukuna):
            actor._player_controlled = True
            actor.ai_telegraph = 0.0
            actor.ai_pending_skill = ""
            actor.combat_controller = None
            actor._last_player_input_at = 1.0e9
            actor.knockback_vel = [0.0, 0.0]
            actor._jump_vy = 0.0
        self.gojo._player_combo_idx = 0
        self.gojo._player_combo_at = -10.0
        self.no_black_flash = mock.patch.object(
            melee_combos, "_roll_passive_black_flash", return_value=False,
        )
        self.no_black_flash.start()

    def tearDown(self):
        self.no_black_flash.stop()
        self.bridge.close()

    def place(self, actor, x, z):
        old_x, old_z = map(float, actor.anchor)
        actor.anchor = (float(x), float(z))
        actor.base_y = float(self.game.collision.ground_height(x, z))
        if self.game.rasterizer is not None and len(actor.glyph_indexes):
            idx = actor.glyph_indexes
            self.game.rasterizer.offsets[idx, 0] += float(x) - old_x
            self.game.rasterizer.offsets[idx, 2] += float(z) - old_z

    @staticmethod
    def yaw_toward(dx, dz):
        return math.atan2(-dx, -dz)

    def configure_pair(self, start, direction):
        length = math.hypot(*direction)
        ux, uz = direction[0] / length, direction[1] / length
        target = start
        player = (start[0] - ux * 2.0, start[1] - uz * 2.0)
        self.place(self.gojo, *player)
        self.place(self.sukuna, *target)
        return ux, uz, self.yaw_toward(ux, uz)

    def punch_four(self, yaw):
        results = []
        for index in range(4):
            result = self.bridge.apply_command({
                "type": "player_attack",
                "actor_id": self.gojo.identifier,
                "yaw": yaw,
            })
            results.append(result)
            self.assertTrue(result["ok"], result)
            if index < 3:
                self.bridge.advance(0.08)
        return results

    def run_until_settled(self, limit=360):
        for _ in range(limit):
            self.bridge.advance(1.0 / 60.0)
            if getattr(self.sukuna, "_knockback_landing", None) is not None:
                return
        self.fail("knockback did not settle")

    def test_fourth_punch_breaks_first_wall_at_body_contact(self):
        ux, uz, yaw = self.configure_pair((0.0, -4.0), (68.0, 22.0))
        results = self.punch_four(yaw)
        self.assertEqual(
            [result["action"] for result in results],
            ["combo_jab", "combo_hook", "combo_kick", "combo_launch"],
        )
        velocity = self.sukuna.knockback_vel
        self.assertGreater(math.hypot(*velocity), 80.0)
        self.assertIsNone(self.sukuna._first_wall_impact)

        for _ in range(180):
            self.bridge.advance(1.0 / 60.0)
            if self.sukuna._first_wall_impact is not None:
                break
        impact = self.sukuna._first_wall_impact
        self.assertIsNotNone(impact)
        self.assertTrue(impact["opened"])
        self.assertGreater(impact["destroyed_vectors"], 0)
        contact_x, _, contact_z = impact["body_contact"]
        self.assertGreater(contact_x, 56.0)
        self.assertGreater(contact_z, 7.0)
        self.assertAlmostEqual(math.hypot(ux, uz), 1.0)

        self.run_until_settled()
        telemetry = self.bridge._combat_telemetry(self.sukuna)
        self.assertGreater(telemetry["distance"], 55.0)
        self.assertTrue(telemetry["crossed_intersections"])
        self.assertEqual(self.sukuna._first_wall_impact, impact)

    def test_open_street_hit_lands_without_wall_or_damage_event(self):
        _, _, yaw = self.configure_pair((0.0, -4.0), (-1.0, 0.0))
        self.punch_four(yaw)
        self.run_until_settled()
        landing = self.sukuna._knockback_landing
        self.assertIsNone(self.sukuna._first_wall_impact)
        self.assertGreater(landing["distance"], 55.0)
        self.assertLess(landing["pos"][0], -50.0)
        self.assertTrue(
            any(item["center"] == [-18.0, -4.0]
                for item in self.bridge._combat_telemetry(self.sukuna)["crossed_intersections"])
        )

    def test_whiff_does_not_advance_combo_damage_motion_or_destruction(self):
        self.configure_pair((2.0, -4.0), (1.0, 0.0))
        hp = self.sukuna.hp
        target = tuple(self.sukuna.anchor)
        wrong_yaw = self.yaw_toward(-1.0, 0.0)
        result = self.bridge.apply_command({
            "type": "player_attack",
            "actor_id": self.gojo.identifier,
            "yaw": wrong_yaw,
        })
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason"], "miss")
        self.assertEqual(self.sukuna.hp, hp)
        self.assertEqual(tuple(self.sukuna.anchor), target)
        self.assertEqual(tuple(self.sukuna.knockback_vel), (0.0, 0.0))
        self.assertEqual(getattr(self.gojo, "_player_combo_idx", 0), 0)
        self.assertGreater(getattr(self.gojo, "_strike_timer", 0.0), 0.0)
        self.assertEqual(self.bridge._actor_pose(self.gojo), "combo_0")
        self.assertEqual(self.game.collision.breached_colliders, set())

    def test_heavy_launch_speed_is_constant_and_direction_is_yaw_not_building_bias(self):
        _, _, yaw = self.configure_pair((0.0, -4.0), (1.0, 0.0))
        result = self.punch_four(yaw)[-1]
        self.assertEqual(result["knockback_velocity"][0], melee_combos.HEAVY_LAUNCH_SPEED)
        self.assertAlmostEqual(result["knockback_velocity"][1], 0.0)
        self.assertEqual(result["attack_dir"], [1.0, 0.0])


if __name__ == "__main__":
    unittest.main()
