"""Deterministic bounded work for a long, horizontal game-space ribbon.

The broad phase stores indices, not copies of building geometry. Partition
objects by every tile they touch. Traversal is a one-shot release, not a
slow projectile; effects are reconciled in distance bands on later ticks.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from itertools import chain
import math


@dataclass(frozen=True, slots=True)
class Box:
    x: float
    z: float
    hx: float
    hz: float


@dataclass(frozen=True, slots=True)
class Ribbon:
    x: float
    z: float
    dx: float
    dz: float
    length: float
    half_width: float

    def __post_init__(self):
        if not all(map(math.isfinite, (self.x, self.z, self.dx, self.dz, self.length, self.half_width))):
            raise ValueError("non-finite ribbon")
        norm = math.hypot(self.dx, self.dz)
        if norm < 1.e-7 or self.length <= 0 or self.half_width < 0:
            raise ValueError("invalid ribbon")
        object.__setattr__(self, 'dx', self.dx / norm)
        object.__setattr__(self, 'dz', self.dz / norm)

    def point(self, distance):
        return self.x + self.dx*distance, self.z + self.dz*distance

    def intersects(self, box):
        # SAT for oriented strip vs AABB. Tests on strip axes alone
        # over-admit oblique contacts beyond the flat end caps.
        x, z = box.x-self.x, box.z-self.z
        dx, dz = self.dx, self.dz
        a, b = abs(dx), abs(dz)
        half, w = self.length*.5, self.half_width
        return (abs(x*dz-z*dx) <= w+box.hx*b+box.hz*a+1.e-8
                and abs(x*dx+z*dz-half) <= half+box.hx*a+box.hz*b+1.e-8
                and abs(x-dx*half) <= box.hx+half*a+w*b+1.e-8
                and abs(z-dz*half) <= box.hz+half*b+w*a+1.e-8)


class Grid:
    """Immutable after load. Use a fresh traversal for each independent cast."""
    def __init__(self, boxes, tile=128.):
        if not math.isfinite(tile) or tile <= 0:
            raise ValueError("invalid tile pitch")
        self.boxes, self.tile = tuple(boxes), tile
        bins = defaultdict(list)
        for i, item in enumerate(self.boxes):
            if (not all(map(math.isfinite, (item.x, item.z, item.hx, item.hz)))
                    or min(item.hx,item.hz) < 0 or max(item.hx,item.hz) > 3*tile):
                raise ValueError("split oversized proxies before indexing (half extent <= 3 tiles)")
            for key in self.cover(item.x-item.hx, item.z-item.hz, item.x+item.hx, item.z+item.hz):
                bins[key].append(i)
        self.bins = {k:tuple(v) for k,v in bins.items()}

    def cover(self, x0, z0, x1, z1):
        for i in range(math.floor((x0-1.e-8)/self.tile), math.floor((x1+1.e-8)/self.tile)+1):
            for j in range(math.floor((z0-1.e-8)/self.tile), math.floor((z1+1.e-8)/self.tile)+1):
                yield i, j


class Traversal:
    def __init__(self, grid, ribbon):
        if ribbon.half_width > .25*grid.tile:
            raise ValueError("long ribbon must be narrow (half width <= tile / 4)")
        self.grid, self.ribbon = grid, ribbon
        self.exhausted = False
        self.covered = self.tests = self.visits = self.hits = 0
        self.tiles, self.seen = set(), set()
        self.pending = None

    def advance(self, accept, *, max_bands=2, max_visits=128, max_hits=16):
        """Bound both hits and broad misses (including duplicates).

        accept(index) sees each geometric hit once; filter stale or inactive
        rows in that callback. covered measures completed bands, not just
        distance to the last object. This is NOT a visual front: candidates
        may touch an earlier tile, hence resolve before their centre band.
        No all-world sort or per-cast scan. Each band covers <= 3x3 tiles.
        """
        if min(max_bands, max_visits, max_hits) < 1:
            raise ValueError("budgets must be positive")
        if self.exhausted:
            return
        g, r = self.grid, self.ribbon
        for _ in range(max_bands):
            stop = min(self.covered+g.tile, r.length)
            if self.pending is None:
                x0, z0 = r.point(self.covered)
                x1, z1 = r.point(stop)
                w = r.half_width
                keys = g.cover(min(x0,x1)-w, min(z0,z1)-w, max(x0,x1)+w, max(z0,z1)+w)
                fresh = [k for k in keys if k not in self.tiles]
                self.tiles.update(fresh)
                self.pending = chain.from_iterable(g.bins.get(k, ()) for k in fresh)
            for i in self.pending:
                max_visits -= 1
                self.visits += 1
                if i not in self.seen:
                    self.seen.add(i)
                    self.tests += 1
                    if r.intersects(g.boxes[i]):
                        accept(i)
                        self.hits += 1
                        max_hits -= 1
                if not max_visits or not max_hits:
                    return
            self.pending = None
            self.covered = stop
            if stop >= r.length:
                self.exhausted = True
                return
