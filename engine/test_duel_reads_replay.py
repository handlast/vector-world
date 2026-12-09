"""Replays for the autonomous opening: a real miss, then an earned real hit."""

import math
import unittest

import shinjuku_duel
import web_bridge
import world_game


DT = 1.0 / 30.0


class DuelReadsReplayTest(unittest.TestCase):
    def setUp(self):
        self.bridge = web_bridge.ArenaBridge("shinjuku_ruins")
        self.addCleanup(self.bridge.close)
        self.game = self.bridge.game
        self.gojo = self.bridge._duelist(shinjuku_duel.GOJO_PRESET)
        self.sukuna = self.bridge._duelist(shinjuku_duel.SUKUNA_PRESET)
        self.start_hp = (self.gojo.hp, self.sukuna.hp)
        self.shot_frames = {}

    def _events(self, kind, exchange=None):
        return [
            e for e in getattr(self.game, "_tactical_log", ())
            if e["kind"] == kind and (exchange is None or e.get("exchange_id") == exchange)
        ]

    def _advance(self):
        self.bridge.advance(DT)
        for shot in self.game.combat_feel.projectiles:
            self.shot_frames.setdefault(shot.identifier, []).append((
                shot.owner_id, shot.skill_name, tuple(shot.position), tuple(shot.velocity),
            ))

    def _until(self, kind, *, exchange=None, steps=120):
        for _ in range(steps):
            self._advance()
            if found := self._events(kind, exchange):
                return found[0]
        self.fail(f"Missing {kind} for {exchange!r}: {getattr(self.game, '_tactical_log', ())}")

    def _probe(self):
        probe = self._until("duel_probe")
        self.assertEqual(probe["actor_id"], self.sukuna.identifier)
        self.assertEqual(probe["target_id"], self.gojo.identifier)
        self.assertEqual(probe["skill"], "dismantle")
        self.assertEqual((self.gojo.hp, self.sukuna.hp), self.start_hp)
        self.assertFalse(self._events("duel_opening", probe["exchange_id"]))
        self.assertFalse(self._events("duel_punish", probe["exchange_id"]))
        self.assertFalse(self._events("duel_punish_hit", probe["exchange_id"]))
        dx = probe["aim"][0] - probe["origin"][0]
        dz = probe["aim"][2] - probe["origin"][2]
        self.assertGreater(math.hypot(dx, dz), 8.0)
        return probe

    @staticmethod
    def _perpendicular_distance(point, probe):
        ox, _, oz = probe["origin"]
        ax, _, az = probe["aim"]
        dx, dz = ax - ox, az - oz
        return abs(dx * (point[1] - oz) - dz * (point[0] - ox)) / math.hypot(dx, dz)

    def _real_shot(self, owner, skill):
        return next(
            (frames for frames in self.shot_frames.values() if frames[0][:2] == (owner.identifier, skill)),
            [],
        )

    def test_actual_sidestep_then_locked_probe_miss_earns_a_landed_red(self):
        probe = self._probe()
        exchange = probe["exchange_id"]
        evade = self._until("duel_evade", exchange=exchange)
        self.assertEqual(evade["actor_id"], self.gojo.identifier)
        self.assertGreater(self._perpendicular_distance(self.gojo.anchor, probe), 2.0)
        self.assertFalse(self._events("duel_opening", exchange), "The sidestep alone is not a miss receipt")
        self.assertFalse(self._events("duel_punish", exchange))
        self.assertEqual(self.gojo.hp, self.start_hp[0])

        opening = self._until("duel_opening", exchange=exchange)
        self.assertEqual(opening["actor_id"], self.gojo.identifier)
        self.assertEqual(opening["target_id"], self.sukuna.identifier)
        trial = self.shot_frames[opening["projectile_id"]]
        self.assertEqual(trial[0][:2], (self.sukuna.identifier, "dismantle"))
        self.assertGreaterEqual(len(trial), 2, "Dismantle never traveled through the arena")
        self.assertGreater(math.dist(trial[0][2], trial[-1][2]), 2.0)
        vx, _, vz = trial[0][3]
        dx = probe["aim"][0] - probe["origin"][0]
        dz = probe["aim"][2] - probe["origin"][2]
        self.assertAlmostEqual(vx * dz - vz * dx, 0.0, places=5,
                               msg="Probe chased the sidestepping opponent instead of honoring committed aim")
        self.assertEqual(self.gojo.hp, self.start_hp[0])
        self.assertEqual(self.sukuna.hp, self.start_hp[1])

        punish = self._until("duel_punish", exchange=exchange)
        self.assertEqual(punish["actor_id"], self.gojo.identifier)
        self.assertEqual(punish["target_id"], self.sukuna.identifier)
        self.assertEqual(punish["skill"], "reversal_red")
        red_id = punish["projectile_id"]
        self.assertEqual(self.shot_frames[red_id][0][:2], (self.gojo.identifier, "reversal_red"))
        outcome = self._until("duel_punish_hit", exchange=exchange)
        self.assertEqual(outcome["projectile_id"], red_id)
        self.assertEqual(outcome["actor_id"], self.gojo.identifier)
        self.assertEqual(outcome["target_id"], self.sukuna.identifier)
        self.assertLess(self.sukuna.hp, self.start_hp[1], "A claimed punish never removed real HP")
        self.assertLess(probe["t"], evade["t"])
        self.assertLess(evade["t"], opening["t"])
        self.assertLessEqual(opening["t"], punish["t"])
        self.assertLess(punish["t"], outcome["t"])

    def test_collision_blocked_sidestep_cannot_earn_a_punish(self):
        probe = self._probe()
        exchange = probe["exchange_id"]
        ax, az = self.gojo.anchor
        collision = self.game.collision
        # Anchor-in-corridor control: keep the X opening through which the
        # committed slash can fly, but place a solid wall on either Z side.
        walls = (
            world_game.BoxCollider(ax, az + 1.4, 27.0, 0.65, "test_wall", 7.0),
            world_game.BoxCollider(ax, az - 1.4, 27.0, 0.65, "test_wall", 7.0),
        )
        collision.colliders += walls
        y = self.gojo.base_y
        self.assertFalse(collision.blocked_3d(ax, y, az))
        for side in (-1, 1):
            self.assertTrue(collision.blocked_3d(ax, y, az + side * 1.0))

        for _ in range(75):
            self._advance()
            probe_shots = self._real_shot(self.sukuna, "dismantle")
            if probe_shots and not any(
                p.owner_id == self.sukuna.identifier and p.skill_name == "dismantle"
                for p in self.game.combat_feel.projectiles
            ):
                break
        else:
            self.fail("The blocked control never resolved the real Dismantle projectile")
        self.assertLess(self.gojo.hp, self.start_hp[0], "The control should actually take the hit")
        self.assertLess(self._perpendicular_distance(self.gojo.anchor, probe), 1.0)
        # Run past its former opening window to reject delayed false credit.
        for _ in range(50):
            self._advance()
        self.assertFalse(self._events("duel_evade", exchange))
        self.assertFalse(self._events("duel_opening", exchange))
        self.assertFalse(self._events("duel_punish", exchange))
        self.assertFalse(self._events("duel_punish_hit", exchange))

    def test_player_button_still_fires_dismantle_without_ai_earning_an_opening(self):
        sukuna, gojo = self.sukuna, self.gojo
        result = self.bridge.apply_command({
            "type": "player_control", "actor_id": sukuna.identifier,
            "active": True, "skill_key": "1",
        })
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["actor"], sukuna.identifier)
        self.assertEqual(sukuna._duel_slash_progress, (gojo.identifier, 1, 0))
        self.assertTrue(any(
            p.owner_id == sukuna.identifier and p.skill_name == "dismantle"
            for p in self.game.combat_feel.projectiles
        ))
        for _ in range(28):
            self._advance()
        self.assertLess(gojo.hp, self.start_hp[0])
        self.assertFalse(self._events("duel_probe"))
        self.assertFalse(self._events("duel_opening"))
        self.assertFalse(self._events("duel_punish"))
