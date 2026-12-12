"""Opt-in natural geometry in authored metres; legacy arenas are not rescaled."""
from bisect import bisect_right
from dataclasses import dataclass, field
from types import MappingProxyType
import math

ADULT_REFERENCE_M = 1.8
MAX_CELLS = 40_000
MATERIALS = {
    "timber": ("#72533c", True, True),
    "foliage": ("#63884e", False, False),
    "bank": ("#8b7754", True, False),
    "bed": ("#645e54", True, False),
    "water": ("#4989ae", False, False),
    "rock": ("#838691", True, False),
    "loose_rock": ("#987d6a", True, True),
}
Cell = tuple[int, int, int]


@dataclass(frozen=True, slots=True)
class Sample:
    cell: Cell
    material: str

    @property
    def solid(self):
        return MATERIALS[self.material][1]

    @property
    def fracturable(self):
        return MATERIALS[self.material][2]


@dataclass(frozen=True, slots=True)
class NaturalPreset:
    pitch_m: float
    samples: tuple[Sample, ...]  # One owner per cell; visual and physical use this exact set.
    fluid_surface_m: float | None = None
    fluid_columns: tuple[tuple[int, int, float], ...] = ()  # x,z,bed top in metres
    _surface_index: object = field(init=False, repr=False, compare=False)
    _water_index: object = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        if not math.isfinite(self.pitch_m) or self.pitch_m <= 0:
            raise ValueError("pitch_m must be positive and finite")
        if len(self.samples) > MAX_CELLS or len({s.cell for s in self.samples}) != len(self.samples):
            raise ValueError("natural preset cells must be unique and bounded")
        if any(s.material not in MATERIALS for s in self.samples):
            raise ValueError("unsupported material")
        tops = {}
        for s in self.samples:
            if s.solid:
                i, j, k = s.cell
                tops.setdefault((i, k), []).append((j + 1) * self.pitch_m)
        object.__setattr__(self, "_surface_index", MappingProxyType({key: tuple(sorted(values)) for key, values in tops.items()}))
        water = {(i, k): bed for i, k, bed in self.fluid_columns}
        if len(water) != len(self.fluid_columns) or (
            self.fluid_surface_m is None and water
        ) or (self.fluid_surface_m is not None and (
            not math.isfinite(self.fluid_surface_m) or any(
                not math.isfinite(bed) or bed >= self.fluid_surface_m for bed in water.values()
            )
        )):
            raise ValueError("invalid fluid columns")
        object.__setattr__(self, "_water_index", MappingProxyType(water))

    def placed_samples(self, *, units_per_m: float, origin=(0., 0., 0.)):
        if not math.isfinite(units_per_m) or units_per_m <= 0:
            raise ValueError("units_per_m must be explicitly positive")
        size = self.pitch_m * units_per_m
        for sample in self.samples:
            # Collision adapter can use these centres and the same half-size as rendering.
            xyz = tuple(origin[i] + size * (sample.cell[i] + .5) for i in range(3))
            color = MATERIALS[sample.material][0]
            yield xyz, size, color, sample

    def support_top_m(self, x: float, z: float, *, below_m: float = math.inf):
        """Highest real solid top at x/z, never vegetation or water surfaces."""
        pitch = self.pitch_m
        ix, iz = math.floor(x / pitch), math.floor(z / pitch)
        column = self._surface_index.get((ix, iz), ())
        index = bisect_right(column, below_m)
        return column[index - 1] if index else None

    def water_depth_m(self, x: float, z: float):
        """Authored depth; not a trigger for automatic swimming."""
        if self.fluid_surface_m is None:
            return 0.
        ix, iz = math.floor(x / self.pitch_m), math.floor(z / self.pitch_m)
        return self.fluid_surface_m - self._water_index.get((ix, iz), self.fluid_surface_m)


def _preset(pitch, cells, **kwargs):
    return NaturalPreset(pitch, tuple(Sample(cell, tag) for cell, tag in sorted(cells.items())), **kwargs)


def street_tree():
    """5.4 m ornamental tree at 30 cm fidelity: pitched forks and a hollow foliage underside."""
    p = .30
    cells = {}
    for i in range(-7, 8):
        for j in range(10, 18):
            for k in range(-7, 8):
                if (i / 7)**2 + ((j - 13.5) / 4.2)**2 + (k / 7)**2 <= 1:
                    cells[i, j, k] = "foliage"
    for j in range(13):
        # Wide rooted foot, then visibly taper. Integer indexes start at -1
        # so that .3 m grid box centres straddle the central tree axis.
        radius = 1 if j < 3 else 0
        for i in range(-radius - 1, radius + 1):
            for k in range(-radius - 1, radius + 1):
                if j >= 3 or (i + .5)**2 + (k + .5)**2 <= 2.6:
                    cells[i, j, k] = "timber"
    for sign in (-1, 1):
        for step in range(6):
            x = (step if sign == 1 else -step - 1)
            y = 7 + step // 2
            cells[x, y, 0] = "timber"
            cells[x, y - 1, 0] = "timber"
    # A one-cell oversampled foliage sample never claims branch collision.
    return _preset(p, cells)


def stream_reach():
    """12 m of shallow stream; narrow wet channel and progressively higher banks."""
    p = .30
    cells, water = {}, []
    reach_surface = 0.0
    for k in range(40):
        midpoint = round(1.6 * math.sin(k / 8))
        for i in range(midpoint - 12, midpoint + 13):
            edge_distance = abs(i - midpoint)
            if edge_distance < 6:
                bed_bucket = -3 if edge_distance <= 3 else -2
                cells[i, bed_bucket - 1, k] = "bed"
                cells[i, -1, k] = "water"  # top plane y=0
                water.append((i, k, bed_bucket * p))
            else:
                bank_height = min(3, edge_distance - 5)
                for j in range(-3, bank_height):
                    cells[i, j, k] = "bank"
    return _preset(p, cells, fluid_surface_m=reach_surface, fluid_columns=tuple(water))


def rocky_foothill(*, loose_rock=False):
    """Walkable approach and flat terrace before an exposed cliff.

    A 20 m foothill section, not a whole mountain. Terrain remains anchored;
    only the explicit isolated overhang/talus cells can opt into fracture.
    """
    p, cells = .45, {}
    for i in range(44):
        if i < 24:
            top = 1 + i // 2  # discrete 1:2 uphill, not wall-stacked cuboids
        elif i < 33:
            top = 12          # open ledge
        else:
            top = 22          # sudden headwall
        for k in range(-12, 13):
            shoulder_trim = max(0, (abs(k) - 7) // 2)
            h = max(1, top - shoulder_trim)
            for j in range(h):
                unstable = loose_rock and i < 40 and i >= 33 and k in (-7, -6, -5) and j >= h - 2
                cells[i, j, k] = "loose_rock" if unstable else "rock"
    return _preset(p, cells)


PRESETS = {"street_tree": street_tree, "stream_reach": stream_reach, "rocky_foothill": rocky_foothill}


def make_natural(name: str, **options):
    """Returns data only; scene code decides when and where to instantiate it."""
    if name not in PRESETS:
        raise ValueError(f"unknown natural preset: {name}")
    return PRESETS[name](**options)


if __name__ == "__main__":
    for name, factory in PRESETS.items():
        preset = factory()
        print(name, len(preset.samples), "samples @", preset.pitch_m, "m cell pitch",
              sum(s.solid for s in preset.samples), "solid")
