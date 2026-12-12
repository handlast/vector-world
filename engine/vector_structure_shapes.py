"""Construction geometry on the vector-sample lattice (Y up).

Coordinates are integer *cell centers*, not metres. These tuples are the actual
occupied samples, suitable for a Member's render, collision and fracture IDs.
No cuboid outside that set is solid. Compile at scene load, not each frame.
"""
from dataclasses import dataclass
from math import isfinite

MAX_BOX_CELLS = 32_768
KINDS = ("beam", "panel", "angle", "brace", "wedge", "frame")
NORMALS = ((-1, 0, 0), (1, 0, 0), (0, -1, 0), (0, 1, 0), (0, 0, -1), (0, 0, 1))


def _triple(value, name, valid):
    if not isinstance(value, (tuple, list)) or len(value) != 3 or not all(valid(v) for v in value):
        raise ValueError(f"{name} must contain three valid components")
    return tuple(value)


def _integer(value):
    return type(value) is int


def _plus(a, b):
    return a[0] + b[0], a[1] + b[1], a[2] + b[2]


def _spine(w, h):
    # Face-connected discrete line between *centers*. At a corner crossing use
    # the X face and then the Y face rather than bonding two touching corners.
    x = y = 0
    yield x, y
    while x < w - 1 or y < h - 1:
        if x < w - 1 and (y == h - 1 or (2*x + 1)*(h - 1) <= (2*y + 1)*(w - 1)):
            x += 1
        else:
            y += 1
        yield x, y


def _transform(p, mirrors, turns):
    x, y, z = ((-v if mirror else v) for v, mirror in zip(p, mirrors))
    for _ in range(turns[0] % 4):
        y, z = -z, y
    for _ in range(turns[1] % 4):
        x, z = z, -x
    for _ in range(turns[2] % 4):
        x, y = -y, x
    return x, y, z


def shape_cells(kind, size, *, origin=(0, 0, 0), turns=(0, 0, 0),
                mirror=(False, False, False), wall=1, door=False):
    """Compile a preset into sorted unique (x,y,z) samples. No material implied.

    size is X,Y,Z in whole cells. Beam and panel use the full specified cuboid.
    Angle has an L profile in XY. Brace is a rising staircase strip, wedge is
    solid below its rising edge; both are extruded in Z. Frame is open through
    Z, with a sill by default; door=True removes the sill. wall is the leg/rim
    width for angle/frame only. Reflect on local axes, then apply right-handed
    quarter turns around X, Y, Z in that order. The result's minimum occupied
    coordinate is always origin, even for negative turns or reflections.
    """
    if kind not in KINDS:
        raise ValueError(f"unknown shape: {kind!r}")
    w, h, d = _triple(size, "size", lambda v: _integer(v) and v > 0)
    origin = _triple(origin, "origin", _integer)
    turns = _triple(turns, "turns", _integer)
    mirror = _triple(mirror, "mirror", lambda v: type(v) is bool)
    if w*h*d > MAX_BOX_CELLS:
        raise ValueError("shape exceeds the lattice budget")
    if not _integer(wall) or wall < 1 or (wall != 1 and kind not in ("angle", "frame")):
        raise ValueError("wall width must be a positive integer for angle/frame")
    if type(door) is not bool or (door and kind != "frame"):
        raise ValueError("door is a frame-only boolean")
    if kind in ("beam", "panel") and w == h == d:
        raise ValueError("use non-cubic dimensions for a beam or panel")
    if kind == "angle" and (w <= wall or h <= wall):
        raise ValueError("angle needs two projecting legs")
    if kind in ("wedge", "brace") and (w < 2 or h < 2):
        raise ValueError("slope needs at least two cells of width and rise")
    if kind == "frame" and (w <= 2*wall or h <= (1 if door else 2)*wall):
        raise ValueError("frame must have a positive opening")

    if kind == "brace":
        profile = _spine(w, h)
    else:
        def included(x, y):
            if kind == "angle":
                return x < wall or y < wall
            if kind == "wedge":
                return y <= x*(h - 1)//(w - 1)
            if kind == "frame":
                return x < wall or x >= w-wall or y >= h-wall or (not door and y < wall)
            return True
        profile = ((x, y) for x in range(w) for y in range(h) if included(x, y))
    points = [_transform((x, y, z), mirror, turns) for x, y in profile for z in range(d)]
    shift = tuple(o - low for o, low in zip(origin, map(min, zip(*points))))
    return tuple(sorted(_plus(p, shift) for p in points))


@dataclass(frozen=True)
class LatticeShape:
    """Derived read-only queries over the exact occupied cells of a preset."""
    cells: tuple

    def __post_init__(self):
        if not isinstance(self.cells, tuple) or not 0 < len(self.cells) <= MAX_BOX_CELLS:
            raise ValueError("cells must be a nonempty bounded tuple")
        if any(not isinstance(p, tuple) or len(p) != 3 or not all(_integer(v) for v in p)
               for p in self.cells) or len(set(self.cells)) != len(self.cells):
            raise ValueError("cells must be unique triples of integers")

    @property
    def cell_bounds(self):
        """Broad phase only: [minimum occupied index, maximum index + 1)."""
        axes = tuple(zip(*self.cells))
        return tuple(map(min, axes)), tuple(max(ax) + 1 for ax in axes)

    @property
    def boundary_faces(self):
        """Exterior and aperture faces as (occupied cell, outward unit normal)."""
        occupied = set(self.cells)
        return tuple((p, n) for p in self.cells for n in NORMALS if _plus(p, n) not in occupied)

    def contact_faces(self, other):
        """Only face-to-face contact areas; corner/edge contacts do not bond."""
        adjacent = set(other.cells)
        if not adjacent.isdisjoint(self.cells):
            raise ValueError("overlapping cells cannot form an interface")
        return tuple((p, n) for p in self.cells for n in NORMALS if _plus(p, n) in adjacent)

    def physical_bounds(self, cell_size, *, zero_center=(0, 0, 0)):
        """Outer cell faces in caller's unit, with grid index (0,0,0) at zero_center.

        Pass e.g. arena units per cell OR metres per cell, never a mixture;
        this does not change the renderer/collision scale or fill the broad box.
        """
        def finite(v):
            return type(v) in (float, int) and isfinite(v)
        if not finite(cell_size) or cell_size <= 0:
            raise ValueError("cell_size must be finite and positive")
        offset = _triple(zero_center, "zero_center", finite)
        lo, hi = self.cell_bounds
        return tuple(tuple(o + (i-.5)*cell_size for o, i in zip(offset, end)) for end in (lo, hi))


def compile_shape(kind, size, **placement):
    """Use shape_cells for raw Member samples or this for measurement/interfaces."""
    return LatticeShape(shape_cells(kind, size, **placement))
