"""Batched Shrine wear: bounded field work, authoritative vector detachment."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

import scene_destruction as destruction

RATE = 1000
STRIKES_PER_VISIT = 4
WEAR_PER_STRIKE = .19
FLUSH_SECONDS = .10
MAX_DETACH_PER_FLUSH = 18
MAX_PENDING_DETACH = 4 * MAX_DETACH_PER_FLUSH


@dataclass
class ShrineCutBatch:
    credit: float = 0.
    flush_clock: float = 0.
    cursor: int = 0
    scheduled: int = 0
    applied: int = 0
    detached: int = 0
    visual_pulse: int = 0
    visual_cut: dict | None = None
    region: tuple | None = None
    indices: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=np.intp))
    wear: dict[int, float] = field(default_factory=dict)
    ready: dict[int, None] = field(default_factory=dict)

    def _eligible(self, game, center, radius, exclusions):
        region = (tuple(center), float(radius), tuple(exclusions))
        if region != self.region:
            self.region = region
            # Initial snapshot only; no large-radius capped spatial-hash scan every tick.
            # The live check below excludes anything severed since this snapshot.
            ids = np.flatnonzero(game._destructible_env_mask)
            pts = game.rasterizer.positions[ids].astype(np.float64)
            rel = pts - center
            keep = np.einsum("ij,ij->i", rel, rel) <= radius * radius
            for rival_center, rival_radius in exclusions:
                off = pts - rival_center
                keep &= np.einsum("ij,ij->i", off, off) > rival_radius * rival_radius
            ids = ids[keep]
            # Stable locality-independent order, so a long facade isn't serviced before the street.
            key = (ids.astype(np.uint64) * 2654435761) & 0xFFFFFFFF
            self.indices = ids[np.argsort(key,kind="stable")]
            self.cursor %= max(1,len(self.indices))
        return self.indices

    def step(self, game, center, radius, dt, exclusions=()):
        self.credit += RATE * dt
        budget = int(self.credit + 1e-8)
        self.credit = max(0., self.credit-budget)
        self.scheduled += budget
        self.flush_clock += dt
        if getattr(game,"rasterizer",None) is None:
            return 0
        destruction._ensure_state(game)
        valid = self._eligible(game, center, radius, exclusions)
        ids_count = len(valid)
        raster, claimed = game.rasterizer, game._destruction_claimed
        # Do not spend work scanning every destroyed ID per frame. Compact in one
        # vectorized pass when attrition actually exhausts the bounded local scan.
        attempts, allowance = 0, min(ids_count, 64)
        resistance = game._material_min_strength
        while budget and attempts < allowance and ids_count and len(self.ready)<MAX_PENDING_DETACH:
            idx = int(valid[self.cursor % ids_count])
            self.cursor = (self.cursor+1) % ids_count
            attempts += 1
            if not raster.active[idx] or claimed[idx] or idx in self.ready:
                continue
            hits = min(STRIKES_PER_VISIT, budget)
            budget -= hits
            self.applied += hits
            weight = self.wear.get(idx,0.) + hits*WEAR_PER_STRIKE
            if weight + 1e-7 >= resistance[idx]:
                self.ready[idx]=None
                self.wear.pop(idx,None)
            else:
                self.wear[idx]=weight
        if budget and allowance and attempts == allowance:
            live = raster.active[valid] & ~claimed[valid]
            if not np.all(live):
                self.indices = valid[live]
                self.cursor %= max(1,len(self.indices))

        if self.flush_clock < FLUSH_SECONDS or not self.ready:
            return 0
        self.flush_clock = math.fmod(self.flush_clock,FLUSH_SECONDS)
        fresh = []
        for idx in tuple(self.ready):
            if not raster.active[idx] or claimed[idx]:
                self.ready.pop(idx,None)
                continue
            pos = raster.positions[idx] + raster.offsets[idx]
            if math.dist(pos,center)>radius or any(math.dist(pos,c)<=r for c,r in exclusions):
                # Do not carry queued hits through a changed field/counter-domain.
                self.ready.pop(idx,None)
                continue
            self.ready.pop(idx,None)
            fresh.append(idx)
            if len(fresh) >= MAX_DETACH_PER_FLUSH:
                break
        # Snapshot the actual surface coordinates before they become moving
        # debris. Ship at most four sampled cuts per flush, not 1000 FX/sec.
        selected = sorted(fresh, key=lambda i: math.dist(raster.positions[i] + raster.offsets[i], center))[:4]
        points = {i: [round(float(v),3) for v in raster.positions[i] + raster.offsets[i]] for i in selected}
        count=destruction.detach_claimed_batch(game,fresh,center)
        if count:
            contacts = [point for i, point in points.items() if game._destruction_claimed[i]]
            if contacts:
                self.visual_pulse += 1
                self.visual_cut = {"pulse": self.visual_pulse, "at": round(float(game.elapsed),4), "contacts": contacts}
        self.detached += count
        return count
