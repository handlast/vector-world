"""A web-only viaduct made from the city's real vector collision samples.

Dimensions are legacy arena units, not SI. Metadata boxes only index roofs;
ArenaBridge's VectorBuildings owns them and checks the visible samples.
"""
from dataclasses import dataclass

from vector_scale import ENV_MAX_SCALE
from vector_structure_shapes import shape_cells

CELL = 3.66
RAMP_COUNT = 48
RAMP_PITCH = 1.68
RAMP_RISE = .39
RAMP_START_TOP = .88
DECK_TOP = RAMP_START_TOP + RAMP_COUNT * RAMP_RISE


@dataclass(frozen=True)
class Piece:
    position: tuple[float, float, float]
    normal: tuple[float, float, float]
    color: str
    part: str


APPROACH_PREFIX = "concrete-viaduct-approach:"


def sample_width(part):
    """A bridge tread's VEC1 cube width, using the exact published byte."""
    if part.startswith(APPROACH_PREFIX):
        return int(part.split(":", 1)[1]) * ENV_MAX_SCALE / 255
    return None


def approach(x0, z0):
    """Stair treads with collision/render centres and VEC1 widths in common."""
    treads = []
    for i in range(RAMP_COUNT):
        top = RAMP_START_TOP + i * RAMP_RISE
        # Keep low centres above the shader's flat asphalt interval.
        size_byte = min(96 * 6 / ENV_MAX_SCALE, int((top - .46) * 2 * 255 / ENV_MAX_SCALE))
        half = size_byte * ENV_MAX_SCALE / 510
        treads.append((top, size_byte, half))
    x = x0 - ((round(3.68 / ENV_MAX_SCALE * 255) * ENV_MAX_SCALE / 510) + treads[-1][2] - .15)
    for i in range(RAMP_COUNT-1, -1, -1):
        top, size_byte, half = treads[i]
        yield x, top-half, z0, size_byte
        if i:
            x -= min(RAMP_PITCH, half + treads[i-1][2] - .025)


def deck(x0, z0):
    """Generate open-span supports, deck panels, brace silhouettes and rails."""
    bottom = DECK_TOP - 2 * (round(3.68 / ENV_MAX_SCALE * 255) * ENV_MAX_SCALE / 510)
    deck_y = (bottom + DECK_TOP) * .5
    pieces = {}
    def add(pos, part, color, normal=(0., 1., 0.)):
        pieces.setdefault(pos, Piece(pos, normal, color, part))

    # Three repeatable deck panels. Slight overlap closes quantized seams.
    for span in range(3):
        for ix, _, iz in shape_cells("panel", (4, 1, 3), origin=(span*4, 0, -1)):
            add((x0+ix*CELL, deck_y, z0+iz*CELL), "concrete-viaduct-deck",
                "#7e8a99" if iz == 0 else "#62748b")
    for ix in (0, 5, 11):
        center_x = x0 + ix*CELL
        for _, iy, iz in shape_cells("beam", (1, 4, 2)):
            add((center_x, bottom-.98-iy*CELL, z0+(iz-.5)*CELL),
                "concrete-viaduct-pier", "#727f89", (1.,0.,0.))
        for iz in (-.5, .5):
            # The visible lower pier used to end two units above the road.
            # This measured footing reaches both the road and the next box.
            add((center_x, 1.12, z0+iz*CELL), "concrete-viaduct-pier", "#727f89", (1.,0.,0.))
    for offset in (0, 6):
        for ix, iy, _ in shape_cells("brace", (4, 2, 1), mirror=(offset > 0, False, False)):
            for side in (-1,1):
                add((x0+(offset+ix)*CELL, bottom-5.3+iy*CELL, z0+side*CELL),
                    "steel-viaduct-brace", "#997557", (0.,0.,float(side)))
    # Parallel low rail edge rows leave a real central lane.
    for ix, _, _ in shape_cells("beam", (12, 1, 1)):
        for side in (-1,1):
            add((x0+ix*CELL, deck_y+2.8, z0+side*5.3),
                "steel-viaduct-rail", "#cca87b", (0.,0.,float(side)))
    return tuple(pieces.values()), deck_y


def add_viaduct(builder, colliders, prop, collider_class):
    """Compile one scene prop to a set of precise vector ownership groups."""
    x0,z0 = float(prop["x"]),float(prop["z"])
    start = len(builder.glyphs)
    pieces, deck_y = deck(x0,z0)
    for p in pieces:
        builder.add(p.position, p.normal, "#", p.color, p.part)
    marker = collider_class(x0+CELL*5.5, z0, CELL*6, 6., "viaduct", height=deck_y)
    colliders.append(marker)
    groups = [(marker,start,len(builder.glyphs))]

    for x,y,z,size_byte in approach(x0,z0):
        start = len(builder.glyphs)
        half_x = size_byte * ENV_MAX_SCALE / 510
        for column in range(-2,3):
            builder.add((x,y,z+column*half_x*1.65), (0.,1.,0.), "#",
                        "#757887" if column == 0 else "#5e687f", f"{APPROACH_PREFIX}{size_byte}")
        marker = collider_class(x,z,half_x,half_x*4.4,"viaduct",height=y)
        colliders.append(marker)
        groups.append((marker,start,len(builder.glyphs)))
    return groups
