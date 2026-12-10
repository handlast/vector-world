"""Bounded, pointwise Shrine samples. Damage is applied by the normal destruction engine."""
from __future__ import annotations

import numpy as np


class ShrineVectorField:
    # This budget is per 0.65 simulation seconds, NOT per frame. A rotated
    # starting sector and an interleaved sample avoid starving far-side props.
    def __init__(self, center, radius):
        self.center = np.asarray(center, dtype=np.float32)
        self.radius = float(radius)
        self.excluded = ()
        self.indices = None
        self.sectors = None
        self.turn = 0
        self.pulverized = 0
        self.contacts = []
        self.fatigue = {}

    def begin(self, excluded):
        self.excluded = tuple((np.asarray(c, dtype=np.float32), float(r)**2) for c,r in excluded)
        self.turn += 1
        self.pulverized = 0
        self.contacts = []

    def inside(self, pts):
        d = pts-self.center
        ok = np.einsum("ij,ij->i", d,d) <= self.radius**2
        for c,r2 in self.excluded:
            d = pts-c
            ok &= np.einsum("ij,ij->i", d,d) > r2
        return ok

    def candidates(self, game):
        if self.indices is None:
            # Compile this stationary field once from occupied static buckets.
            # Do not inherit small per-impact scan limits or miss the 42m rim.
            slash = game.slash_system
            ids = []
            cmin = slash._environment_cell(self.center-self.radius)
            cmax = slash._environment_cell(self.center+self.radius)
            for (x,y,z), bucket in slash.environment_cells.items():
                if cmin[0]<=x<=cmax[0] and cmin[1]<=y<=cmax[1] and cmin[2]<=z<=cmax[2]:
                    ids.extend(bucket)
            raw = np.asarray(ids,dtype=np.intp)
            raw = raw[raw < len(game._destructible_env_mask)]
            self.indices = raw[game._destructible_env_mask[raw] & ~game._bonded_mask[raw]]
            pos = game.rasterizer.positions[self.indices]-self.center
            self.sectors = (np.floor(np.arctan2(pos[:,2],pos[:,0])*(4/np.pi)).astype(np.int8) % 8)
        # Four quadrants per pulse, alternating narrow slices. Shape membership
        # is tested against current transforms after this cached broad phase.
        return self.indices[(self.sectors % 2)==(self.turn % 2)]

    def spread(self, ids, maximum):
        if len(ids)>maximum:
            ids = ids[np.arange(maximum)*len(ids)//maximum]
        return ids

    def load_bonds(self, assembly, delivered):
        # Exposure fatigue belongs to this active field. Only a live, directly
        # touched member builds it; hard edges shear on repeated pulses but
        # untouched supports and independent buildings retain their strength.
        for name,peak in tuple(delivered.items()):
            k=(id(assembly),name)
            cumulative=min(8.,self.fatigue.get(k,0.)+.56*peak)
            self.fatigue[k]=cumulative
            delivered[name]=peak+cumulative-.56*peak

    def witness(self, points):
        if len(points):
            slots = min(4-len(self.contacts), len(points))
            if slots:
                self.contacts.extend(points[i].tolist() for i in np.arange(slots)*len(points)//slots)
