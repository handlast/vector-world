"""Negotiated VEC1 surface layout. Low 10 bits are material, then crack and four flags."""
import numpy as np

from shibuya_materials_128 import classify_shibuya_128_material
from surface_catalog import DISTRICT, FINISHES, MATERIALS, URBAN_ROWS

FLAG_MAT1024 = 32
CRACK_SHIFT = DISTRICT.crack_shift
STATE_SHIFT = DISTRICT.state_shift


def pack_surfaces(materials, cracks):
    out = materials & np.uint16(0xFFFF ^ (3 << CRACK_SHIFT))
    if cracks is not None:
        out |= (cracks.astype(np.uint16) & 3) << CRACK_SHIFT
    return out.astype("<u2", copy=False).tobytes()


def district_materials(glyphs, geometry, props, fallback):
    """Keep the original destructible cells and attach finishes to their authored lots."""
    def surface(g):
        x, y, z = g.position
        part = g.part
        block = (int(x // 24) * 7 + int(z // 24) * 13) & 7
        if part == "road":
            if g.color.lower() == "#e2e9f6":
                return URBAN_ROWS[0][82]
            if g.color.lower() == "#cfd6e2":
                return URBAN_ROWS[0][34]
            return URBAN_ROWS[1][104]
        if part == "path":
            return URBAN_ROWS[0][107] if abs(x) < 18 or abs(z) < 18 else URBAN_ROWS[block][35]
        if part == "steel-train":
            return URBAN_ROWS[0][123]
        slot = classify_shibuya_128_material(part, g.color, block, fallback_64=fallback)
        if "lit-window" in part:
            slot = (96, 98, 99, 103)[int(y // 7) % 4]
        elif "glass" in part and y < 8:
            slot = 97
        elif "neon-sign" in part:
            slot = 64 + block
        return URBAN_ROWS[block][slot]

    result = np.fromiter(map(surface, glyphs), dtype=np.uint16, count=len(glyphs))
    for geo in geometry:
        if geo.prop_index >= len(props):
            continue
        prop = props[geo.prop_index]
        if prop.get("kind") != "skyscraper":
            continue
        x, z = prop["x"], prop["z"]
        # The two towers facing the scramble have dedicated display bays.
        screen = (x, z) == (44, -16)
        curved = (x, z) == (-44, -16)
        if not (screen or curved):
            continue
        for i in range(geo.start, min(len(result), geo.stop)):
            gx, gy, gz = glyphs[i].position
            if abs(gx) <= abs(x) - prop["width"] * .5 + 2 and abs(gz-z) < prop["depth"]*.45:
                if 12 <= gy <= 36:
                    result[i] = URBAN_ROWS[6][64 if screen else 65]
                elif gy < 10:
                    result[i] = URBAN_ROWS[0][81 if screen else 97]
    return result
