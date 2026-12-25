"""Joint contract and negative controls, independent of the original patch test modules."""
from dataclasses import replace
from fractions import Fraction
from itertools import product
from math import inf, nan, nextafter
import unittest

from tools.chc_offline import (
    AABB, Replay, Reply, SceneItem, View, WebGL2QueryCapabilities,
    assess_capability_and_budget, baseline, can_occluder_cover_target_rect,
)
from tools.chc_offline._bounds import Plane, box_visible_in_frustum
from tools.chc_offline._passes import BenchItem, _run_pass_b_conservative_chc

VIEW = View((0, 0, 10), (4, 4), 1, 30)
SIM = WebGL2QueryCapabilities(True, True, True, True, True, False)
WALL = SceneItem("wall", "a", AABB((-2, -2, 3), (2, 2, 4)))
BACK = SceneItem("back", "a", AABB((-1, -1, -1), (1, 1, 0)))
ITEMS = (BACK, WALL)


def step(r, frame, replies=(), **kw):
    args = dict(scene=1, generation=1, view_epoch=1, simulate=SIM, view=VIEW, items=ITEMS)
    args.update(kw)
    result = r.step(frame=frame, replies=replies, **args)
    if result["draw"] != [x.item_id for x in args["items"]] or result["physical_queries"]:
        raise AssertionError("incomplete draw")
    return result


class Geometry(unittest.TestCase):
    def test_invalid_snapshots_rejected_before_bvh(self):
        for p in ((0, 0), (0, 0, 0, 0), (0, 0, nan), (0, False, 0), (0, inf, 0),
                  (0, 0, 10**500), [0, 0, 0]):
            with self.assertRaises(ValueError):
                baseline([replace(BACK, bounds=AABB(p, (2, 2, 2)))], VIEW)
            with self.assertRaises(ValueError):
                baseline(ITEMS, replace(VIEW, eye=p))
        for it in (BACK, replace(WALL, item_id=" "), replace(WALL, owner_id=None),
                   replace(WALL, is_dynamic=True), replace(WALL, bounds=AABB((1, 2, 3), (0, 0, 0)))):
            with self.assertRaises(ValueError):
                baseline([BACK, it], VIEW)
        for v in (replace(VIEW, half=(0, 1)), replace(VIEW, near=30), replace(VIEW, far=nan)):
            with self.assertRaises(ValueError):
                baseline(ITEMS, v)

    def test_independent_eight_corner_extrema(self):
        # Exact signs computed on all corners, independent of the support point choice.
        for k in (-70, -10, 0, 8, 30, 70):
            s = 10.0**k
            box = AABB((-s, 2*s, -4*s), (s, 3*s, -2*s))
            for n in product((-1., 1.), repeat=3):
                peak = max(sum(Fraction(x)*Fraction(y) for x, y in zip(corner, n))
                           for corner in product(*zip(box.min_pt, box.max_pt)))
                d = float(-peak)
                for delta in (nextafter(d, -inf), d, nextafter(d, inf)):
                    self.assertEqual(box_visible_in_frustum(box, (0, 0, 0), (Plane(n, delta),)),
                                     peak + Fraction(delta) >= 0)

    def test_no_omission_outside_inside_near_or_empty(self):
        for box in (AABB((9, 9, 0), (10, 10, 1)), AABB((-1, -1, 9), (1, 1, 12)),
                    AABB((-1, -1, 8), (1, 1, 9))):
            r = step(Replay(), 1, items=(replace(WALL, bounds=box),))
            self.assertFalse(r["simulated_issued"])
        self.assertEqual(step(Replay(), 1, items=())["draw"], [])

    def test_rectangles_are_only_a_filter(self):
        rect = (-1, -1, 1, 1)
        for outer, far in ((rect, 3), (rect, 4), ((0, 0, 1, 1), 1), ((0, 0, 0, 0), 1),
                           ((False, 0, 1, 1), 1), ((0, 1), 1), (rect, nan)):
            self.assertFalse(can_occluder_cover_target_rect(outer, far, rect, 3)[0])
        r = step(Replay(), 1, simulate=None)
        self.assertEqual(r["rectangle_pairs"], {"back": "wall"})
        self.assertEqual(r["occlusion_evidence"], "WAIT_INPUT")
        self.assertFalse(r["simulated_issued"])


class Contract(unittest.TestCase):
    def test_capability_matrix_and_caps(self):
        for bits in product((False, True), repeat=6):
            caps = WebGL2QueryCapabilities(*bits)
            result = assess_capability_and_budget(caps, 1, 2)
            ok = all(bits[:5]) and not bits[5]
            self.assertIs(result["usable"], ok)
            self.assertEqual(result["admitted_queries"], int(ok))
            self.assertEqual(result["gpu_elapsed_ms"], "UNKNOWN")
        for bad in (True, 0, -1, 1.0, "1"):
            with self.assertRaises(ValueError):
                Replay(bad)
            with self.assertRaises(ValueError):
                assess_capability_and_budget(SIM, bad)
        for bad in (0, 1, None, "true", 1.0):
            with self.assertRaises(ValueError):
                step(Replay(), 1, simulate=replace(SIM, has_begin_query=bad))
        for bad in (True, -1, 0.5):
            with self.assertRaises(ValueError):
                assess_capability_and_budget(SIM, 2, bad)

    def test_benchmark_enums_even_outside(self):
        with self.assertRaises(ValueError):
            BenchItem("x", False, False, "other")
        for state, inside, stale in product(("pending", "unknown", "visible", "occluded"),
                                            (False, True), (False, True)):
            it = BenchItem("x", True, inside, state, stale)
            drawn, _ = _run_pass_b_conservative_chc([it])
            self.assertEqual("x" in drawn, inside or stale or state != "occluded")

    def test_forgery_unavailable_and_expiry(self):
        sim = Replay(1)
        t, = step(sim, 1)["simulated_issued"]
        self.assertEqual(t.item_id, "wall")
        bad = [Reply(replace(t), 2, False), Reply(replace(t, item_id="back"), 2, False),
               Reply(replace(t, issued=True), 2, False), Reply(t, 2, 0), Reply(t, 2, False, 1),
               Reply(t, 1, False), Reply(t, 3, False), Reply(replace(t, generation=2), 2, False),
               dict(query_proof_verified=True, query_id="x", occlusion_state="occluded")]
        r = step(sim, 2, bad)
        self.assertFalse(r["hypothetical_omissions"])
        self.assertEqual(r["simulated_pending"], 1)
        self.assertEqual(set(r["replies"]), {"invalid_reply", "unissued_or_stale"})
        expired = step(sim, 5, [Reply(t, 5, False)])
        self.assertEqual(expired["replies"], ["expired"])
        new, = expired["simulated_issued"]
        r = step(sim, 6, [Reply(t, 6, False, False), Reply(new, 6, False, False)])
        self.assertEqual(r["replies"], ["unissued_or_stale", "unavailable_conservative_unknown"])
        self.assertFalse(r["hypothetical_omissions"])

    def test_false_matching_reply_only_taints_simulation_and_rechecks(self):
        sim = Replay(1)
        t, = step(sim, 1)["simulated_issued"]
        r = step(sim, 2, [Reply(t, 2, False), Reply(t, 2, True)])
        self.assertEqual(r["hypothetical_omissions"], ["wall"])
        self.assertEqual(r["replies"], ["occluded", "unissued_or_stale"])
        self.assertEqual(step(sim, 9)["hypothetical_omissions"], ["wall"])
        self.assertFalse(step(sim, 10)["hypothetical_omissions"])

    def test_snapshot_reset_and_late_reply(self):
        for change in (dict(view_epoch=2), dict(scene=2), dict(generation=2),
                       dict(view=replace(VIEW, eye=(1, 0, 10))), dict(items=(WALL,)),
                       dict(items=(BACK, replace(WALL, owner_id="new"))),
                       dict(items=(BACK, replace(WALL, bounds=BACK.bounds))),
                       dict(simulate=replace(SIM, context_lost=True)), dict(simulate=None)):
            sim = Replay(1)
            t, = step(sim, 1)["simulated_issued"]
            r = step(sim, 2, [Reply(t, 2, False)], **change)
            self.assertTrue(r["reset"])
            self.assertEqual(r["replies"], ["unissued_or_stale"])
            self.assertFalse(r["hypothetical_omissions"])
            if "simulate" in change:
                self.assertFalse(r["simulated_issued"])

    def test_clocks_and_rejection_atomicity(self):
        sim = Replay(1)
        args = dict(frame=2, generation=2, scene=2, view_epoch=2)
        t, = step(sim, **args)["simulated_issued"]
        for key, bad in product(args, (1, True, 2.0, 0)):
            with self.assertRaises(ValueError):
                step(sim, **{**args, "frame": 3, key: bad})
        with self.assertRaises(ValueError):
            step(sim, **args)
        r = step(sim, **{**args, "frame": 3}, replies=[Reply(t, 3, True)])
        self.assertEqual(r["replies"], ["visible"])
        self.assertFalse(r["hypothetical_omissions"])
