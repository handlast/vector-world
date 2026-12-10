"""Tests for the bounded native projectile loadout compiler and cast budget."""

import math
import unittest

import numpy as np

from universal_combat_rules import get_attack_spec
from vector_loadout import Loadout, SLOTS, catalog, compile_slot
from vector_rules_100 import ATTR_IDX, attribute_dominance, skill_attr_vector


class VectorLoadoutTest(unittest.TestCase):
    def test_fire_dismantle_preserves_carrier_identity_and_adds_thermal(self):
        plain = compile_slot(["dismantle"])
        combo = compile_slot(["merlin_fire_infusion", "dismantle"])
        self.assertEqual(combo, compile_slot(["dismantle", "merlin_fire_infusion"]))
        self.assertEqual(combo.carrier_id, plain.carrier_id)
        self.assertEqual(get_attack_spec(combo.carrier_id), get_attack_spec("dismantle"))
        self.assertNotEqual(get_attack_spec(combo.carrier_id).phenomenon, get_attack_spec("cleave").phenomenon)
        self.assertEqual(combo.payloads[0].phenomenon, "fire")
        self.assertEqual(combo.payloads[0].attribute, "thermal")
        self.assertAlmostEqual(combo.carrier_share + combo.payloads[0].share, 1.0)
        self.assertEqual(plain.aim_points((1, 2, 3), (7, 8, 9)), combo.aim_points((1, 2, 3), (7, 8, 9)))
        self.assertGreater(combo.attributes[ATTR_IDX["thermal"]], plain.attributes[ATTR_IDX["thermal"]])
        self.assertAlmostEqual(sum(combo.attributes), 1.0)
        self.assertNotAlmostEqual(
            attribute_dominance(np.array(combo.attributes), skill_attr_vector("fuga_flame")),
            attribute_dominance(np.array(plain.attributes), skill_attr_vector("fuga_flame")),
        )

    def test_each_element_can_compose_with_another_carrier(self):
        both = compile_slot(["electric_infusion", "lapse_blue", "merlin_fire_infusion"])
        self.assertEqual(both.carrier_id, "lapse_blue")
        self.assertEqual({part.phenomenon for part in both.payloads}, {"fire", "lightning"})
        self.assertEqual({part.attribute for part in both.payloads}, {"thermal", "electric"})
        self.assertGreater(both.attributes[ATTR_IDX["electric"]], 0)
        self.assertGreater(both.attributes[ATTR_IDX["thermal"]], 0)
        self.assertGreaterEqual(both.carrier_share, 0.5)
        self.assertEqual(both.wire()["carrier_id"], "lapse_blue")

    def test_spread_changes_geometry_but_conserves_total_projectile_power(self):
        spread = compile_slot(["reversal_red", "multicast_split", "electric_infusion"])
        origin, target = (2, 4, 5), (2, 7, 35)
        points = spread.aim_points(origin, target)
        self.assertEqual(len(points), 3)
        self.assertLess(points[0][0], origin[0])
        self.assertEqual(points[1], target)
        self.assertGreater(points[2][0], origin[0])
        for point in points:
            self.assertEqual(point[1], target[1])
            self.assertAlmostEqual(math.dist(origin, point), math.dist(origin, target))
        self.assertAlmostEqual(sum(spread.per_projectile_power(91.0) for _ in points), 91.0)
        with self.assertRaises(ValueError):
            spread.per_projectile_power(float("nan"))

    def test_bad_cast_data_cannot_add_permissions_or_multiply_modifiers(self):
        for invalid in (
            "dismantle", [], ["electric_infusion"], ["dismantle", "lapse_blue"],
            ["dismantle", "electric_infusion", "electric_infusion"],
            ["dismantle", "world_cutting_slash"],
            ["dismantle", {"attribute": "pierce", "power": 1000}],
            ["cleave", "merlin_fire_infusion"],
            ["dismantle"] * 6,
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                compile_slot(invalid)

    def test_all_seven_slots_can_be_reconfigured_invalid_update_is_atomic(self):
        lo = Loadout()
        self.assertEqual(list(lo.wire()), list(SLOTS))
        self.assertEqual(catalog()["slots"], list(SLOTS))
        for slot in SLOTS:
            self.assertEqual(lo.set_slot(slot, ["dismantle"]).carrier_id, "dismantle")
        first = lo.get("LMB")
        self.assertIs(lo.find_carrier("dismantle"), first)
        with self.assertRaises(ValueError):
            lo.set_slot("LMB", ["dismantle", "bogus"])
        self.assertIs(lo.get("LMB"), first)
        lo.set_slot("LMB", [])
        self.assertIsNone(lo.get("LMB"))
        self.assertIs(lo.find_carrier("dismantle"), lo.get("RMB"))
        with self.assertRaises(ValueError):
            lo.set_slot("6", ["dismantle"])

    def test_player_and_ai_share_slot_budget_and_global_recovery(self):
        lo = Loadout()
        p = lo.set_slot("LMB", ["reversal_red", "merlin_fire_infusion", "electric_infusion", "multicast_split"])
        q = lo.set_slot("RMB", ["dismantle"])
        self.assertIs(p, lo.find_carrier("reversal_red"))
        self.assertFalse(lo.reserve(compile_slot(list(p.components)), 0.0))
        self.assertTrue(lo.reserve(p, 0.0))
        self.assertAlmostEqual(lo.available_mana(0.0), 100.0 - p.mana_cost)
        self.assertFalse(lo.reserve(q, 0.1))
        self.assertAlmostEqual(lo.available_mana(0.1), 100.0 - p.mana_cost + 1.2)
        self.assertTrue(lo.reserve(lo.find_carrier("reversal_red"), lo.ready_at))
        self.assertTrue(lo.reserve(p, lo.ready_at))
        ready = lo.ready_at
        reserve = lo.available_mana(ready)
        self.assertLess(reserve, p.mana_cost)
        self.assertFalse(lo.reserve(p, ready))
        self.assertEqual(lo.ready_at, ready)
        self.assertEqual(lo.available_mana(ready), reserve)
        self.assertTrue(lo.reserve(p, ready + 10.0))


class VectorLoadoutArenaTest(unittest.TestCase):
    def setUp(self):
        # Same command/snapshot objects used by the actual /ws handler.
        import web_bridge
        self.bridge = web_bridge.ArenaBridge("shinjuku_ruins")
        self.addCleanup(self.bridge.close)
        self.gojo = self.bridge._duelist("gojo_satoru")
        self.sukuna = self.bridge._duelist("ryomen_sukuna")

    def command(self, caster, command, **fields):
        return self.bridge.apply_command({"type": command, "actor_id": caster.identifier, **fields})

    def set_and_cast(self, caster, target, slot, components):
        # Hold the real opponent on the opening plaza so the seeded replay
        # isolates the skill, not random evasive movement during flight.
        target.time_lock_remaining = 5.0
        self.assertTrue(self.command(caster, "player_control", active=True)["ok"])
        self.assertTrue(self.command(caster, "set_loadout", slot=slot, components=components)["ok"])
        command = "player_attack" if slot == "LMB" else "cast_loadout"
        import web_fps_aim
        dx, dz = (b-a for a,b in zip(caster.anchor,target.anchor))
        eye_y = caster.base_y + web_fps_aim.dims(caster)[0]
        pitch = math.atan2(target.base_y+target.center_height-eye_y, math.hypot(dx,dz))
        self.assertTrue(self.command(caster, command, slot=slot, view="first_person",
                                     yaw=math.atan2(-dx,-dz),pitch=pitch)["ok"])
        self.assertEqual(
            self.command(caster, "cast_loadout", slot=slot)["reason"], "loadout_resource_or_cooldown",
        )

    def resolve_shots(self, target, before):
        game = self.bridge.game
        for _ in range(100):
            self.bridge.advance(1 / 60)
            if not any(shot.cast_plan is not None for shot in game.combat_feel.projectiles):
                break
        reports = [
            hit for hit in self.bridge.public_state()["loadout_impacts"]
            if hit["target"] == target.identifier
        ]
        self.assertTrue(reports, "The emitted projectile never reached the real target")
        self.assertLess(target.hp, before)
        self.assertAlmostEqual(sum(hit["damage"] for hit in reports), before - target.hp, delta=0.02)
        return reports

    def test_live_fire_slash_lands_but_does_not_gain_infinity_bypass(self):
        before = self.gojo.hp
        self.assertEqual(getattr(self.gojo, "domain_burnout", 0.0), 0.0)
        self.set_and_cast(self.sukuna, self.gojo, "LMB", ["dismantle", "merlin_fire_infusion"])
        shot, = self.bridge.public_state()["projectiles"]
        self.assertEqual(shot["skill"], "dismantle")
        self.assertGreater(shot["loadout"]["attributes"][ATTR_IDX["thermal"]], 0.0)
        hit, = self.resolve_shots(self.gojo, before)
        self.assertEqual(hit["carrier"], "dismantle")
        fire, = hit["payloads"]
        self.assertEqual(fire["attribute"], "thermal")
        self.assertGreater(fire["damage"], 0.0)
        self.assertLess(fire["damage"], hit["damage"])
        self.assertLess(hit["damage"], 15.0)  # ordinary Infinity-filtered Dismantle

    def test_live_red_lightning_spread_launches_three_and_pays_real_damage(self):
        import boss_ai
        before = self.sukuna.hp
        self.set_and_cast(self.gojo, self.sukuna, "RMB", ["reversal_red", "electric_infusion", "multicast_split"])
        shots = self.bridge.game.combat_feel.projectiles
        self.assertEqual(len(shots), 3)
        self.assertEqual(len({tuple(shot.velocity) for shot in shots}), 3)
        self.assertAlmostEqual(sum(shot.power for shot in shots), boss_ai.SKILL_DAMAGE_PROFILE["reversal_red"][0])
        self.assertTrue(all(shot.skill_name == "reversal_red" for shot in shots))
        reports = self.resolve_shots(self.sukuna, before)
        self.assertTrue(all(hit["carrier"] == "reversal_red" for hit in reports))
        self.assertGreater(sum(part["damage"] for hit in reports for part in hit["payloads"]
                               if part["attribute"] == "electric"), 0.0)

    def test_catalog_rows_are_valid_runtime_projectiles_with_registered_blueprints(self):
        import boss_ai
        import combat_feel
        from skill_composition import SKILL_BLUEPRINTS

        for row in catalog()["carriers"]:
            cid = row["id"]
            with self.subTest(carrier=cid):
                self.assertIn(cid, SKILL_BLUEPRINTS)
                self.assertIn(cid, boss_ai.SKILL_DAMAGE_PROFILE)
                self.assertIn(cid, combat_feel.PROJECTILE_VISUALS)
                self.assertEqual(compile_slot([cid]).carrier_id, cid)

    def test_ai_release_uses_same_compiled_plan_and_elemental_damage(self):
        before = self.gojo.hp
        self.gojo.time_lock_remaining = 5.0
        self.assertTrue(self.command(self.sukuna, "set_loadout", slot="3", components=[
            "dismantle", "merlin_fire_infusion",
        ])["ok"])
        # Seed the last frame of a normal AI windup, not a player cast. The
        # target chooser, release, reservation, flight and contact remain live.
        self.sukuna.ai_pending_skill = "dismantle"
        self.sukuna.ai_telegraph = 0.005
        self.bridge.advance(1 / 60)
        shot, = self.bridge.game.combat_feel.projectiles
        self.assertIs(shot.cast_plan, self.sukuna._vector_loadout.get("3"))
        self.assertFalse(getattr(self.sukuna, "_player_controlled", False))
        self.assertLess(self.sukuna._vector_loadout.available_mana(self.bridge.game.elapsed), 100.0)
        hit, = self.resolve_shots(self.gojo, before)
        self.assertEqual(hit["carrier"], "dismantle")
        self.assertGreater(hit["payloads"][0]["damage"], 0.0)
