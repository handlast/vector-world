"""Bounded, advisory AI routes through the arena's live, destructible streets.

A route is built *after contact*, never by scanning the city each frame.
Only boss_ai._move_actor is allowed to move the body; the grid cannot
authorize a jump, a wall pass or a hit. All distances here are metres.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import breadth_first_order

from web_movement import _nearby_boxes

_RADIUS = 38
_SIDE = 2 * _RADIUS + 1
_ORIGIN = _RADIUS * _SIDE + _RADIUS
_GRID = np.arange(_SIDE ** 2, dtype=np.int32).reshape(_SIDE, _SIDE)
_X = _GRID.ravel() % _SIDE - _RADIUS
_Z = _GRID.ravel() // _SIDE - _RADIUS
_FROM = np.concatenate((_GRID[:, :-1].ravel(), _GRID[:-1, :].ravel()))
_TO = np.concatenate((_GRID[:, 1:].ravel(), _GRID[1:, :].ravel()))


def local_route(sweep, start, goal):
    """One horizontal body slice. Cardinal edges avoid diagonal corner leaks.

    Expand by the same body radius as PlayerSweep. Rectangle differences
    rasterise the vector boxes without one collision query per grid cell.
    A fully enclosed goal yields a reachable approach, not a fabricated exit.
    """
    x, z = start
    lo = (x - _RADIUS, z - _RADIUS)
    hi = (x + _RADIUS, z + _RADIUS)
    pos, half, _ = _nearby_boxes(
        sweep.game, sweep.solid, sweep.half_sizes, sweep.half_max,
        lo, hi, sweep.feet, sweep.head, sweep.radius)
    if not len(pos):
        return []
    # Less than the sweep's .025 standoff, so a body pressed against
    # a long wall can still travel parallel to it.
    extent = half + sweep.radius + .012
    px = pos[:, 0] - lo[0]
    pz = pos[:, 2] - lo[1]
    left, top = np.ceil([px - extent, pz - extent]).astype(np.int32).clip(0, _SIDE)
    right, bottom = (np.floor([px + extent, pz + extent]).astype(np.int32) + 1).clip(0, _SIDE)
    diff = np.zeros((_SIDE + 1, _SIDE + 1), dtype=np.int32)
    for rows, cols, weight in ((top, left, 1), (bottom, right, 1),
                               (top, right, -1), (bottom, left, -1)):
        np.add.at(diff, (rows, cols), weight)
    free = (diff[:-1, :-1].cumsum(0).cumsum(1) == 0).ravel()
    free[_ORIGIN] = True
    edges = free[_FROM] & free[_TO]
    a, b = _FROM[edges], _TO[edges]
    graph = csr_matrix((np.ones(len(a), dtype=np.int8), (a, b)),
                       shape=(free.size, free.size))
    reached, prev = breadth_first_order(graph, _ORIGIN, directed=False)
    # BFS order makes shortest path the tie breaker for equally near exits.
    gx, gz = goal[0] - x, goal[1] - z
    costs = (_X[reached] - gx) ** 2 + (_Z[reached] - gz) ** 2
    node = int(reached[costs.argmin()])
    path = []
    direction = None
    while node != _ORIGIN:
        parent = int(prev[node])
        if direction != node - parent:
            path.append((x + float(_X[node]), z + float(_Z[node])))
            direction = node - parent
        node = parent
    return path  # stack: nearest turn is last


@dataclass
class Pursuit:
    target_id: str
    turns: list = field(default_factory=list)
    destination: tuple = ()
    next_plan: float = 0.
    next_sight: float = 0.
    sample_time: float = -1.
    sample_gap: float = 0.
    sample_target: tuple = ()
    burst_until: float = 0.
    ready_at: float = 0.
    next_vault: float = 0.
    last_vault_from: tuple = ()
    side: float = 1.
    flank_until: float = 0.

    def pressure(self, now, dist, target, chasing):
        """A brief catch-up only when a moving target has held its lead.

        Never boost stationary contact, give the body reach, or alter the
        target's speed. This is ordinary swept movement, not another blink.
        """
        age = now - self.sample_time
        if not chasing or self.turns:
            self.sample_time = -1.
            self.burst_until = 0.
            return 1.
        if self.sample_time < 0. or age >= .55:
            if (self.sample_time >= 0. and age < .75 and now >= self.ready_at
                    and dist >= self.sample_gap - .6
                    and math.dist(self.sample_target, target) >= 2.):
                self.burst_until, self.ready_at = now + .42, now + 2.5
            self.sample_time, self.sample_gap, self.sample_target = now, dist, target
        return 1.38 if now < self.burst_until else 1.

    def steer(self, now, start, target, stride, sweep):
        """Keep a turn long enough to escape U-shaped fronts and recheck shortcuts."""
        while self.turns and math.dist(start, self.turns[-1]) < .04:
            self.turns.pop()
        if not self.turns:
            return None
        if now >= self.next_sight:
            self.next_sight = now + .23
            distance = math.dist(start, target)
            if distance < .04 or (distance < 60. and sweep._vector_limit(start, target) == 1.):
                self.turns.clear()
                return None
            if math.dist(target, self.destination) > 8. and now >= self.next_plan:
                self.plan(now, start, target, sweep)
                if not self.turns:
                    return None
            # Skip obsolete turns after sliding past a corner. Limit lookahead
            # probes, especially after a large collapse.
            if len(self.turns) > 1 and sweep._vector_limit(start, self.turns[-2]) == 1.:
                self.turns.pop()
        tx, tz = self.turns[-1]
        scale = min(1., stride / max(1e-5, math.dist(start, (tx, tz))))
        return (tx - start[0]) * scale, (tz - start[1]) * scale

    def plan(self, now, start, target, sweep):
        self.turns.clear()
        if now < self.next_plan:
            return
        self.next_plan = now + .4
        self.next_sight = now + .23
        self.destination = target
        self.turns = local_route(sweep, start, target)
