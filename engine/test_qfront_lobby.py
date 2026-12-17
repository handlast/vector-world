"""QFRONT intended route, alternate skill route, room residency and slot pressure."""
from __future__ import annotations

import math
import unittest
from unittest.mock import patch


import boss_ai
import shibuya_ward_battle as ward
import ward_interiors
from city_building_registry import BuildingTier
from web_bridge import ArenaBridge


QFRONT = ward_interiors.QFRONT_ID
ROOM = QFRONT + "/interior/"
DT = 1.0 / 60.0
FRONT = (-20.4, -26.0)
LOBBY = (-20.4, -34.0)
RED_POINT = (-10.9, -22.0)


def _controlled_physics(game, dt):
    """Freeze opponent decisions, not player support, gravity or projectiles."""
    game.combat_feel.step_projectiles(game, dt)
    for actor in game.roster.actors.values():
        if getattr(actor, "_player_controlled", False):
            boss_ai._step_vertical_physics(game, actor, dt)


class QfrontLobbyTest(unittest.TestCase):
    def setUp(self):
        physics = patch.object(boss_ai, "step_all", _controlled_physics)
        physics.start()
        self.addCleanup(physics.stop)
        self.bridge = ArenaBridge("shibuya_ward_2025", materials1024=True)
        self.addCleanup(self.bridge.close)
        self.game = self.bridge.game
        self.player = self.bridge._duelist("gojo_satoru")
        self.stream = self.bridge._ward_streamer
        self.command(yaw=0., pitch=0.)
        self.bridge.advance(DT)

    def command(self, **fields):
        ack = self.bridge.apply_live_command({
            "type": "player_control", "actor_id": self.player.identifier,
            "active": True, "view": "first_person", **fields,
        })
        self.assertTrue(ack.get("ok"), ack)
        return ack

    def tick_walk(self, yaw):
        self.command(yaw=yaw, pitch=0., forward=1, continuous_walk=True, shift_held=False)
        self.bridge._fresh_walk_received = True
        self.bridge.advance(DT)

    def go(self, x, z, tol=.5):
        for _ in range(680):
            dx, dz = x - self.player.anchor[0], z - self.player.anchor[1]
            if math.hypot(dx, dz) <= tol:
                return
            self.tick_walk(math.atan2(-dx, -dz))
        self.fail(f"Can't reach {(x,z)} from {self.player.anchor} at y={self.player.base_y}")

    def stop(self):
        self.bridge.apply_live_command({"type":"walk_stop", "actor_id":self.player.identifier})

    def test_front_stairs_and_east_exit_from_default_spawn(self):
        self.assertTrue(self.game.collision.blocked_3d(-12., .35, -30.))
        self.go(*FRONT)
        self.go(*LOBBY)
        self.go(-20.4, -35.4)
        self.go(-20.4, -45.2)
        self.assertAlmostEqual(self.player.base_y, 3.6, delta=.05)
        self.go(-23.0, -46.0)
        self.assertAlmostEqual(self.player.base_y, 3.6, delta=.05)
        self.go(-20.4, -45.2)
        for x, z in [(-20.4,-35.5), (-16.,-35.5), (-12.,-42.6), (-4.,-43.8), (5.,-44.)]:
            self.go(x, z)
        self.assertLess(abs(self.player.base_y), .1)
        self.assertGreater(self.player.anchor[0], 4.)
        self.assertGreater(self.game.collision.rooftop_height(-12.,-45.,100.),45.)

    def test_furniture_and_decoration_use_distinct_live_cells(self):
        item = self.game.building_registry.get(ROOM + "east-counter")
        detail = self.game.building_registry.get(ROOM + "accents")
        self.assertTrue(self.bridge._vector_solid[item.slot_start:item.slot_stop].all())
        self.assertFalse(self.bridge._vector_solid[detail.slot_start:detail.slot_stop].any())
        self.assertTrue(self.game.rasterizer.active[detail.slot_start:detail.slot_stop].all())
        self.assertIs(ward_interiors.qfront_parts(), ward_interiors.qfront_parts())
        self.assertTrue(self.game.collision.blocked_3d(-11.2,.1,-46.55))
        self.go(*FRONT)
        self.go(*LOBBY)
        self.go(-16.,-35.5)
        self.go(-11.2,-42.6)
        self.stop()
        self.command(yaw=0., pitch=0., skill_key="2")
        for _ in range(180):
            self.bridge.advance(DT)
        self.assertTrue(self.game._destruction_claimed[item.slot_start:item.slot_stop].any())

    def test_force_vectors_only_if_entrance_and_stairs_both_fit(self):
        # Hold exact floor + all earlier parts + the QFRONT shell itself;
        # missing one mandatory stair slot must keep that door non-live.
        start = self.game.building_registry.get(QFRONT).slot_start
        shell = next(p for p in self.stream.pack._core_parts if p[0].bldg_id == QFRONT)
        capacity = start + len(shell[1]) + shell[0].entrance_support_slots - 1
        self.assertLess(capacity, ward.ENV_POOL_CAPACITY)
        with patch.object(ward, "ENV_POOL_CAPACITY", capacity):
            stream = ward.ShibuyaWardStreamer(self.stream.pack)
            (cx,cz), keys = stream.compute_desired_battle_keys(-20.4,-26.)
            stream.update_visual_window(cx,cz)
            stream.build_active_arrays(keys,-20.4,-26.)
        self.assertEqual(stream.registry.get(QFRONT).tier, BuildingTier.COLLISION_PROXY)
        self.assertFalse(any(p["bldg_id"].startswith(QFRONT) for p in stream.active_parts))
        self.assertIsNone(stream.registry.get(ROOM + "stairs-landing"))
        normal = next(p for p in self.stream.active_parts if p["bldg_id"] == QFRONT)
        self.assertTrue(normal["live_apertures"])
        self.assertIsNotNone(self.stream.registry.get(ROOM + "stairs-landing"))

    def test_red_alternate_wall_is_physical_before_and_after_real_revisit(self):
        self.go(*RED_POINT)
        for _ in range(55):
            self.tick_walk(0.)
        self.assertGreater(self.player.anchor[1], -29.)
        self.go(*RED_POINT)
        self.stop()
        self.command(yaw=0., pitch=0., skill_key="2")
        q = self.game.building_registry.get(QFRONT)
        for _ in range(180):
            self.bridge.advance(DT)
        self.assertTrue(self.game._destruction_claimed[q.slot_start:q.slot_stop].any())
        self.assertTrue(self.game.collision.blocked_3d(-33.,.35,-45.))
        self.assertAlmostEqual(self.game.collision.rooftop_height(-12.,-45.,100.),45.9,delta=.1)
        for _ in range(92):
            self.tick_walk(0.)
        self.assertLess(self.player.anchor[1], -32.)
        for x,z in [RED_POINT, (14.,-18.), (14.,-68.), (18.,-120.), (20.,-190.), (20.,-270.)]:
            self.go(x,z,tol=2.)
        q = self.game.building_registry.get(QFRONT)
        self.assertTrue(q is None or q.slot_start is None)
        for x,z in [(20.,-190.), (18.,-120.), (14.,-68.), (14.,-18.)]:
            self.go(x,z,tol=1.8)
        self.go(*RED_POINT)
        self.assertIsNotNone(self.game.building_registry.get(ROOM+"stairs-landing"))
        for _ in range(92):
            self.tick_walk(0.)
        self.assertLess(self.player.anchor[1], -32.)
        self.assertTrue(self.game.collision.blocked_3d(-33.,.35,-45.))
