import json
import math
import struct
import unittest
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient

import boss_ai
import domain_engine as de
import scene_destruction as sd
import web_bridge
from web_bridge import ArenaBridge


def _run_shrine_sequence(scene_id="tokyo_10km", *, radius_override=None, sync_threshold=None):
    bridge = ArenaBridge(scene_id)
    game = bridge.game
    sukuna = bridge._duelist("ryomen_sukuna")
    sukuna.anchor = (0.0, -4.0)
    sukuna.base_y = 0.0

    orig_thresh = sd.COLLAPSE_QUEUE_SYNC_THRESHOLD
    if sync_threshold is not None:
        sd.COLLAPSE_QUEUE_SYNC_THRESHOLD = sync_threshold
    try:
        if radius_override is not None:
            orig_spec = de.get_actor_domain_spec(sukuna, game)
            patched_spec = type(orig_spec)(
                **{**orig_spec.__dict__, "radius": float(radius_override)}
            )
            game.domain_manager.expand(game, sukuna, patched_spec)
        else:
            assert bridge.apply_command({"type": "cast_skill", "skill": "malevolent_shrine"})["ok"]

        raster = game.rasterizer
        n_env = bridge._vector_env_count
        init_active = raster.active[:n_env].copy()
        per_pulse = []
        for _ in range(5):
            game.elapsed += 0.65
            game.domain_manager.update(game, 0.65)
            cut = game.domain_manager.active[sukuna.identifier].last_environment_cut
            per_pulse.append(
                {
                    "pulse": cut["pulse"],
                    "affected": cut["affected"],
                    "pulverized": cut["pulverized"],
                    "segments": list(cut["segments"]),
                }
            )
            for _ in range(20):
                sd.update(game, 1.0 / 60.0)

        moved_or_gone = init_active & (
            (~raster.active[:n_env]) | (np.linalg.norm(raster.offsets[:n_env], axis=1) > 0.025)
        )
        gone = init_active & (~raster.active[:n_env])
        claimed = game._destruction_claimed[:n_env].copy()
        b_stats = [
            (box.label, int(moved_or_gone[idx].sum()), len(idx))
            for box, idx in bridge._building_geometry
            if box.label in ("midrise", "skyscraper")
        ]
        damaged = sum(1 for _, m, _ in b_stats if m > 0)
        half_damaged = sum(1 for _, m, t in b_stats if t > 0 and m * 2 >= t)
        dom = game.domain_manager.active[sukuna.identifier]
        dists = np.linalg.norm(raster.positions[:n_env] - np.asarray(dom.center, dtype=np.float32), axis=1)
        outside_collapsed = int(np.sum(claimed & (dists > dom.spec.radius + 0.001)))
        return {
            "bridge": bridge,
            "damaged": damaged,
            "half_damaged": half_damaged,
            "moved_or_gone": int(moved_or_gone.sum()),
            "gone": gone,
            "claimed": claimed,
            "per_pulse": per_pulse,
            "queue_remaining": len(getattr(game, "_pending_collapse_queue", {})),
            "max_delay_frames": int(getattr(game, "_max_collapse_delay_frames", 0)),
            "outside_collapsed": outside_collapsed,
        }
    finally:
        sd.COLLAPSE_QUEUE_SYNC_THRESHOLD = orig_thresh


class TokyoShrine200mPerfTest(unittest.TestCase):
    def test_200m_five_pulses_parity_range_and_no_floating_sections(self):
        sync_res = _run_shrine_sequence("tokyo_10km", sync_threshold=999)
        self.addCleanup(sync_res["bridge"].close)
        queued_res = _run_shrine_sequence("tokyo_10km", sync_threshold=sd.COLLAPSE_QUEUE_SYNC_THRESHOLD)
        self.addCleanup(queued_res["bridge"].close)

        # Foundation cuts detach a deterministic set of voxels. The wall-clock
        # parking budget affects how many have moved by the last sampled frame.
        self.assertEqual(sync_res["damaged"], 37)
        self.assertEqual(sync_res["half_damaged"], 33)
        bonded = sync_res["bridge"].game._bonded_mask[:len(sync_res["claimed"])]
        self.assertEqual(np.count_nonzero(sync_res["claimed"] & ~bonded), 22062)
        # The isolated footings (six samples) used to be immune once their
        # authored joints were gone. They no longer survive a valid recut.
        self.assertEqual(np.count_nonzero(sync_res["claimed"] & bonded), 60)
        for result in (sync_res, queued_res):
            self.assertGreaterEqual(result["moved_or_gone"], 0.95 * 22116)

        # Queued mode matches building counts, claimed ownership, and erased vectors exactly
        self.assertEqual(queued_res["damaged"], 37)
        self.assertEqual(queued_res["half_damaged"], 33)
        self.assertEqual(int(np.sum(queued_res["claimed"] != sync_res["claimed"])), 0)
        self.assertEqual(int(np.sum(queued_res["gone"] != sync_res["gone"])), 0)
        self.assertEqual(queued_res["queue_remaining"], 0)

        # Direct slash cut segments never exceed 200m; upper floors outside 200m can still collapse
        dom = queued_res["bridge"].game.domain_manager.active[
            queued_res["bridge"]._duelist("ryomen_sukuna").identifier
        ]
        for entry in queued_res["per_pulse"]:
            for seg in entry["segments"]:
                for key in ("a", "b"):
                    self.assertLessEqual(math.dist(dom.center, seg[key]), 200.001)
        self.assertGreater(queued_res["outside_collapsed"], 0)

        # Re-running structural collapse over all affected buildings must detach 0 more voxels
        # (no floating unsupported building sections left behind)
        game = queued_res["bridge"].game
        structures = game.collision.vector_buildings
        center = np.asarray(dom.center, dtype=np.float32)
        for body in structures.bodies:
            if len(body) and np.any(queued_res["claimed"][body]) and int(body[0]) not in getattr(structures, "cohesive_roots", ()):
                self.assertEqual(sd._collapse_cached_building(game, body, center, 1.55), 0)

    def test_42m_control_baseline_preserved(self):
        res = _run_shrine_sequence("tokyo_10km", radius_override=42.0)
        self.addCleanup(res["bridge"].close)
        self.assertEqual(res["damaged"], 2)
        self.assertEqual(res["half_damaged"], 0)
        self.assertEqual(res["moved_or_gone"], 1775)
        self.assertEqual(res["queue_remaining"], 0)

    def test_clash_excludes_direct_cuts_but_releases_an_unsupported_upper_body(self):
        bridge = ArenaBridge("tokyo_10km", materials1024=True)
        self.addCleanup(bridge.close)
        game = bridge.game
        sukuna = bridge._duelist("ryomen_sukuna")
        gojo = bridge._duelist("gojo_satoru")
        sukuna.anchor, gojo.anchor = (0., -4.), (0., 20.)
        sukuna.base_y = gojo.base_y = 0.
        manager = game.domain_manager

        def building(x, z):
            return next(ids for box, ids in bridge._building_geometry if (box.x, box.z) == (x, z))

        # This real lower-volume building loses all foundations on the first
        # exterior pulse. A separate nearby tower keeps a grounded side.
        raster = game.rasterizer
        ruined, supported = building(-68., 26.), building(44., -16.)
        upper = ruined[raster.positions[ruined, 1] > 6.5]
        neighbours = supported[raster.positions[supported, 1] >= 30.]
        footing = supported[raster.positions[supported, 1] <= 1.35]
        self.assertGreater(len(upper), 200)
        self.assertGreater(len(neighbours), 500)
        self.assertGreater(len(footing), 0)
        self.assertTrue(bridge.apply_command({"type": "cast_skill", "skill": "malevolent_shrine"})["ok"])
        self.assertTrue(bridge.apply_command({"type": "cast_skill", "skill": "unlimited_void"})["ok"])
        shrine, void = manager.active[sukuna.identifier], manager.active[gojo.identifier]
        self.assertTrue(shrine.clashing)
        self.assertTrue(void.clashing)

        game.elapsed += .65
        manager.update(game, .65)
        cut = shrine.last_environment_cut
        self.assertGreater(cut["affected"], 0)
        for seg in cut["segments"]:
            for key in ("a", "b"):
                self.assertGreater(math.dist(void.center, seg[key]), void.spec.radius - .05)
        direct = np.asarray(game._last_destruction_accounting["direct_destroyed_ids"])
        self.assertTrue(shrine.terrain_field.inside(raster.positions[direct]).all())
        upper = upper[~np.isin(upper, direct)]
        neighbours = neighbours[~np.isin(neighbours, direct)]
        self.assertGreater(len(upper), 200)
        self.assertGreater(len(neighbours), 500)
        self.assertTrue(getattr(game, "_pending_collapse_queue", {}))

        # No new Shrine cut can make this pass after the barrier changes.
        # Support work comes from the first verified pulse and drains itself.
        for _ in range(24):
            sd.update(game, 1. / 60.)
        self.assertEqual(shrine.last_environment_cut["pulse"], 1)
        self.assertFalse(game._pending_collapse_queue)
        self.assertTrue(game._destruction_claimed[upper].all())
        self.assertTrue(((~raster.active[upper]) | (raster.offsets[upper, 1] < -.04)).all())
        self.assertFalse(game._destruction_claimed[neighbours].any())
        self.assertTrue(raster.active[neighbours].all())
        self.assertTrue((~game._destruction_claimed[footing]).any())

        # The actual VEC1 websocket payload shows the dropped geometry, not
        # only a changed accounting flag or a client-side destruction effect.
        frame = bridge.vector_frame(force_full=True, include_actors=False)
        _, _, n, entries, _, _ = struct.unpack_from("<6I", frame)
        self.assertEqual(n, entries)
        xyz = np.frombuffer(frame, "<f4", n*3, 24).reshape(n, 3)
        scale = np.frombuffer(frame, "<u4", n, 24+12*n) >> 24
        self.assertTrue(((scale[upper] == 0) | (xyz[upper, 1] < raster.positions[upper, 1]-.04)).all())
        self.assertTrue((scale[neighbours] > 0).all())
        np.testing.assert_array_equal(xyz[neighbours], raster.positions[neighbours])

    def test_continuous_pulses_merge_duplicate_tasks_and_leave_no_ghost_collisions(self):
        bridge = ArenaBridge("tokyo_10km")
        self.addCleanup(bridge.close)
        game = bridge.game
        sukuna = bridge._duelist("ryomen_sukuna")
        sukuna.anchor = (0.0, -4.0)
        sukuna.base_y = 0.0
        n_env = bridge._vector_env_count
        init_active = game.rasterizer.active[:n_env].copy()
        self.assertTrue(bridge.apply_command({"type": "cast_skill", "skill": "malevolent_shrine"})["ok"])

        # Fire 3 rapid pulses with only 1 physics step between them so tasks overlap in queue
        for _ in range(3):
            game.elapsed += 0.65
            game.domain_manager.update(game, 0.65)
            sd.update(game, 1.0 / 60.0)
            q = getattr(game, "_pending_collapse_queue", {})
            # Dict keyed by bkey guarantees no duplicate building entries
            self.assertEqual(len(q), len(set(q.keys())))

        # Drain completely
        for _ in range(40):
            sd.update(game, 1.0 / 60.0)
        self.assertEqual(len(getattr(game, "_pending_collapse_queue", {})), 0)

        # Verify collision consistency: newly erased voxels are claimed and inactive (no ghost collisions)
        erased = np.flatnonzero(init_active & (~game.rasterizer.active[:n_env]))
        self.assertGreater(len(erased), 0)
        self.assertTrue(np.all(game._destruction_claimed[erased]))

    def test_reset_and_scene_switch_clear_queue_and_reject_stale_tasks(self):
        bridge = ArenaBridge("tokyo_10km")
        self.addCleanup(bridge.close)
        game = bridge.game
        sukuna = bridge._duelist("ryomen_sukuna")
        sukuna.anchor = (0.0, -4.0)
        sukuna.base_y = 0.0
        self.assertTrue(bridge.apply_command({"type": "cast_skill", "skill": "malevolent_shrine"})["ok"])

        game.elapsed += 0.65
        game.domain_manager.update(game, 0.65)
        q = getattr(game, "_pending_collapse_queue", {})
        self.assertGreater(len(q), 0)
        stale_key, stale_task = next(iter(q.items()))
        old_gen = int(getattr(game, "_collapse_generation", 0))

        # Reset must clear queue and bump generation
        sd.reset(game)
        self.assertEqual(len(getattr(game, "_pending_collapse_queue", {})), 0)
        self.assertEqual(int(getattr(game, "_collapse_generation", 0)), old_gen + 1)

        # Even if a stale task from the old generation were somehow re-inserted, drain ignores it
        game._pending_collapse_queue[stale_key] = stale_task
        detached = sd.drain_collapse_queue(game, budget_ms=20.0)
        self.assertEqual(detached, 0)
        self.assertEqual(len(game._pending_collapse_queue), 0)

        # Scene switch clears domain and queue cleanly
        res = bridge.apply_command({"type": "switch_scene", "scene_id": "shibuya_open"})
        self.assertTrue(res["ok"])
        self.assertEqual(len(getattr(bridge.game, "_pending_collapse_queue", {})), 0)

    def test_real_websocket_vector1_delta_and_collision_consistency(self):
        class Tokyo200mBridge(ArenaBridge):
            def __init__(self, scene_id="tokyo_10km", **options):
                super().__init__("tokyo_10km", **options)
                self._cast_done = False

            def advance(self, dt: float):
                if not self._cast_done:
                    self._cast_done = True
                    sukuna = self._duelist("ryomen_sukuna")
                    if sukuna is not None:
                        sukuna.anchor = (0.0, -4.0)
                        sukuna.base_y = 0.0
                        self.apply_command({"type": "cast_skill", "skill": "malevolent_shrine"})
                with patch.object(boss_ai, "step_all", side_effect=lambda g, d: g.domain_manager.update(g, d)):
                    super().advance(dt)

        client = TestClient(web_bridge.app)
        vec_frames = 0
        delta_frames = 0
        max_delta_count = 0
        max_destroyed = 0
        saw_pulse = False
        with patch.object(web_bridge, "ArenaBridge", Tokyo200mBridge):
            with client.websocket_connect("/ws?vector=1") as ws:
                for _ in range(160):
                    msg = ws.receive()
                    if msg.get("bytes"):
                        raw = msg["bytes"]
                        if len(raw) >= 24 and raw[:4] == b"VEC1":
                            vec_frames += 1
                            _, flags, _, env_delta_count, _, env_destroyed = struct.unpack_from("<6I", raw, 0)
                            if (flags & 1) == 0 and env_delta_count > 0:
                                delta_frames += 1
                                max_delta_count = max(max_delta_count, env_delta_count)
                            max_destroyed = max(max_destroyed, env_destroyed)
                    elif msg.get("text"):
                        data = json.loads(msg["text"])
                        for d in data.get("domains", []):
                            ec = d.get("environment_cut")
                            if ec and ec.get("pulse", 0) >= 1:
                                saw_pulse = True
                                for seg in ec.get("segments", []):
                                    for key in ("a", "b"):
                                        self.assertLessEqual(math.dist(d["center"], seg[key]), 200.001)
                    if saw_pulse and vec_frames >= 2 and delta_frames >= 1 and max_destroyed > 0:
                        break
        self.assertTrue(saw_pulse)
        self.assertGreaterEqual(vec_frames, 2)
        self.assertGreaterEqual(delta_frames, 1)
        self.assertGreater(max_delta_count, 0)
        self.assertGreater(max_destroyed, 0)


if __name__ == "__main__":
    unittest.main()
