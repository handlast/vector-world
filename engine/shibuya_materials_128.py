"""Shibuya 128-Material Registry (256-ready uint16 VEC1 wire extension).

Bit layout for VEC1_FLAG_MAT16 (header flags |= 16):
- bits 0..7   : material ID (0..255; slots 0..127 active now, 128..255 reserved)
- bits 8..9   : 4-level structural crack state (0..3)
- bits 10..15 : 6-bit dynamic surface state flags:
    * bit 0 (1): scorched / Fuga carbonized
    * bit 1 (2): rain-soaked / wet specular
    * bit 2 (4): clean Shrine slash cut-face
    * bit 3 (8): cursed-energy residue glow
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np

VEC1_FLAG_MAT16 = 16
MAT16_CRACK_SHIFT = 8
MAT16_STATE_SHIFT = 10

STATE_SCORCHED = 1
STATE_WET = 2
STATE_SLASH_CUT = 4
STATE_CURSED_RESIDUE = 8

# Human-readable 16-family registry (slots 0..127 active, 128..255 reserved for next step)
MATERIAL_FAMILIES_128: dict[int, tuple[str, tuple[str, ...]]] = {
    0: ("Concrete & Structural", (
        "concrete_std", "concrete_rough", "concrete_panel", "viaduct_deck",
        "viaduct_pier", "roof_concrete", "subway_concrete", "concrete_weathered",
    )),
    1: ("Glass & Water", (
        "curtain_glass_a", "curtain_glass_b", "curtain_glass_c", "skylight_glass",
        "subway_glass", "river_water_a", "river_water_b", "rain_asphalt_legacy",
    )),
    2: ("Neon & Storefront", (
        "neon_cyan", "neon_magenta", "neon_warm", "neon_blue",
        "traffic_signal", "lamp_accent", "tower_beacon", "lit_storefront",
    )),
    3: ("Metals & Transit", (
        "structural_steel", "hvac_metal", "lamp_gantry", "aluminum_a",
        "titanium_b", "viaduct_rail", "commuter_train", "street_vehicle",
    )),
    4: ("Asphalt & Stone", (
        "asphalt_road", "viaduct_road", "crosswalk_paint", "sidewalk_paver",
        "granite_ashlar", "river_embankment", "dark_curb", "plaza_stone",
    )),
    5: ("Ceramic & Facade Tile", (
        "ceramic_0", "ceramic_1", "ceramic_2", "ceramic_3",
        "ceramic_4", "ceramic_5", "ceramic_6", "ceramic_7",
    )),
    6: ("Brick & Timber", (
        "brick_0", "brick_1", "brick_2", "brick_3",
        "timber_louver", "cedar_plank", "wood_panel", "dark_timber",
    )),
    7: ("Nature & Parks", (
        "foliage_deep", "foliage_sakura", "foliage_autumn", "tree_trunk",
        "park_lawn_a", "park_lawn_b", "park_grass_a", "park_grass_b",
    )),
    # --- Shibuya Dedicated 64..127 ---
    8: ("Shibuya Jumbo Screens & Media", (
        "qfront_led_screen", "curved_glass_screen", "pixel_billboard", "acrylic_lightbox",
        "vertical_neon_tube", "mall_emissive_logo", "ticker_led_strip", "glitch_damaged_screen",
    )),
    9: ("Shibuya Metro & Fukutoshin B1F-B5F", (
        "tactile_yellow_tile", "metro_white_subway_tile", "ticket_gate_steel", "platform_screen_door",
        "tunnel_segment_concrete", "ceiling_cable_duct", "emergency_exit_green", "wet_platform_tile",
    )),
    10: ("Shibuya Street Micro-Furniture", (
        "vending_machine_glow", "konbini_fascia_glow", "worn_crosswalk_paint", "white_guardrail",
        "traffic_cone_barrier", "cast_iron_manhole", "street_bin_postbox", "bus_stop_canopy",
    )),
    11: ("Landmark Architectural Skins", (
        "champagne_anodized_alu", "matte_black_titanium", "frosted_laminated_glass", "architectural_fairfaced_concrete",
        "perforated_sunscreen_mesh", "mirror_stainless_curtain", "roof_gravel_membrane", "helipad_nonslip_coat",
    )),
    12: ("Commercial Interiors & Windows", (
        "office_warm_ceiling", "boutique_display_case", "izakaya_noren_wood", "cafe_warm_interior",
        "garage_epoxy_floor", "stairwell_terrazzo", "elevator_brushed_steel", "corridor_emergency_wall",
    )),
    13: ("Rainy Night Wet Surfaces", (
        "wet_mirror_asphalt", "puddle_crosswalk", "raindrop_curtain_glass", "wet_dark_granite",
        "mossy_wet_stone_steps", "oily_alley_pavement", "wet_fire_escape_steel", "neon_bounce_wet_wall",
    )),
    14: ("Destruction Fracture & Battle Damage", (
        "fresh_concrete_fracture", "exposed_bent_rebar", "shattered_tempered_glass", "fuga_charred_carbon",
        "molten_ember_edge", "crater_compacted_rubble", "shrine_mirror_cut_face", "exposed_inner_masonry",
    )),
    15: ("Shibuya Landmarks & Jujutsu Specials", (
        "hachiko_oxidized_bronze", "miyashita_wood_deck", "shibuya_river_revetment", "vintage_green_train_car",
        "veil_barrier_crystal", "domain_crimson_bone", "hollow_purple_afterglow", "reserved_slot_127",
    )),
}


def pack_material16(mat_id: int, crack: int = 0, state: int = 0) -> int:
    """Pack `(mat_id 0..255, crack 0..3, state 0..63)` into one uint16 code."""
    return (int(mat_id) & 0xFF) | ((int(crack) & 3) << MAT16_CRACK_SHIFT) | ((int(state) & 0x3F) << MAT16_STATE_SHIFT)


def pack_material16_array(
    mat_ids: np.ndarray,
    crack: np.ndarray | None = None,
    state: np.ndarray | None = None,
) -> np.ndarray:
    """Vectorized uint16 packing for VEC1_FLAG_MAT16 frames."""
    out = mat_ids.astype(np.uint16, copy=True) & np.uint16(0xFF)
    if crack is not None:
        out |= (crack.astype(np.uint16, copy=False) & np.uint16(3)) << np.uint16(MAT16_CRACK_SHIFT)
    if state is not None:
        out |= (state.astype(np.uint16, copy=False) & np.uint16(0x3F)) << np.uint16(MAT16_STATE_SHIFT)
    return out


@lru_cache(maxsize=4096)
def classify_shibuya_128_material(
    part: str,
    color: str = "",
    variant: int = 0,
    fallback_64=None,
) -> int:
    """Map a scene glyph `(part, color, variant)` to the 0..127 Shibuya material table.

    Falls back cleanly to the 0..63 Tokyo classifier for generic parts so existing
    visual balance stays intact while Shibuya landmarks, interiors, metro, street
    furniture, wet roads, and battle surfaces automatically upgrade into 64..127.
    """
    low = str(part or "").lower()
    v = int(variant) & 7

    # 120..127 Shibuya Landmarks & Jujutsu Specials
    if "hachiko" in low or "bronze" in low or "statue" in low:
        return 120
    if "miyashita" in low or "boardwalk" in low or "wood-deck" in low:
        return 121
    if "revetment" in low or "shibuya-river" in low:
        return 122
    if "green-train" in low or "aogaeru" in low:
        return 123
    if "veil" in low or "barrier" in low:
        return 124
    if "shrine-bone" in low or "domain-flesh" in low:
        return 125
    if "purple-rim" in low or "afterglow" in low:
        return 126

    # 112..119 Destruction & Battle Damage
    if "fracture" in low or "broken-concrete" in low:
        return 112
    if "rebar" in low:
        return 113
    if "shattered-glass" in low:
        return 114
    if "charred" in low or "scorched" in low:
        return 115
    if "molten" in low or "ember" in low:
        return 116
    if "crater" in low:
        return 117
    if "inner-masonry" in low:
        return 119
    if "slash-cut" in low:
        return 118

    # Specific surfaces take precedence over generic screen/sign matches.
    if "platform-door" in low or "screen-door" in low:
        return 75
    if "exit-sign" in low:
        return 78
    if "perforated" in low or "sunscreen" in low:
        return 92

    # 64..71 Shibuya Jumbo Screens & Commercial Media
    if "qfront" in low or "jumbo" in low or "billboard" in low or "screen" in low:
        if "glitch" in low or "damaged" in low:
            return 71
        if "curved" in low or "109" in low:
            return 65
        if "ticker" in low:
            return 70
        return 64 if (v & 1) == 0 else 66
    if "lightbox" in low:
        return 67
    if "vertical-neon" in low or ("sign" in low and "signal" not in low and (v & 3) == 2):
        return 68
    if "mall-logo" in low or "marquee" in low:
        return 69

    # 72..79 Shibuya Metro & Underground B1F-B5F
    if "tactile" in low or "braille" in low:
        return 72
    if "subway-tile" in low or "metro-wall" in low:
        return 73
    if "ticket-gate" in low or "turnstile" in low:
        return 74
    if "tunnel" in low:
        return 76
    if "duct" in low.split("-") or "cable-tray" in low:
        return 77
    if "platform" in low and "subway" in low:
        return 79

    # 80..87 Shibuya Street Micro-Furniture
    if "vending" in low:
        return 80
    if "konbini" in low or "convenience" in low:
        return 81
    # The Tokyo builder labels both painted stripes and asphalt as "road".
    if "crosswalk" in low or (low == "road" and str(color).lower() == "#e2e9f6"):
        return 105 if (v & 3) == 3 else 82
    if "guardrail" in low or "bollard" in low:
        return 83
    if "cone" in low or "barricade" in low:
        return 84
    if "manhole" in low or "grate" in low:
        return 85
    if "postbox" in low or "trash-bin" in low:
        return 86
    if "bus-stop" in low or "canopy" in low:
        return 87

    # 88..95 Landmark Architectural Skins
    if "helipad" in low:
        return 95
    if "champagne" in low or "scramble-square" in low or "hikarie" in low:
        return 88
    if "black-titanium" in low or "dark-mullion" in low:
        return 89
    if "frosted" in low:
        return 90
    if "fairfaced" in low or "ando" in low:
        return 91
    if "mirror-steel" in low:
        return 93
    if "roof-gravel" in low or "membrane" in low:
        return 94

    # 96..103 Commercial Interiors & Windows
    if "lit-window" in low:
        return 96 if (v & 1) == 0 else 99
    if "boutique" in low or "showcase" in low:
        return 97
    if "izakaya" in low or "noren" in low:
        return 98
    if "cafe" in low:
        return 99
    if "garage" in low or "parking" in low:
        return 100
    if "stair" in low or "terrazzo" in low:
        return 101
    if "elevator" in low:
        return 102
    if "corridor" in low:
        return 103

    # 104..111 Rainy Night Wet Surfaces
    if "wet-glass" in low or "raindrop" in low:
        return 106
    if "wet-granite" in low:
        return 107
    if "wet-stone" in low or "mossy-step" in low:
        return 108
    if "wet-wall" in low:
        return 111
    if "wet-asphalt" in low or "puddle" in low:
        return 104
    if "fire-escape" in low:
        return 110
    if "alley" in low:
        return 109
    if low == "road" and str(color).lower() == "#cfd6e2":
        return 34
    if low in ("road", "ground") and v in (0, 4):
        # Mix subtle rain-mirror asphalt patches into Shibuya streets
        return 104

    # Auto-enrich generic Tokyo/Shibuya urban building parts into 64..127 slots
    if ("sign" in low and "signal" not in low) or "neon" in low:
        return 64 + (v & 3)
    if "glass" in low or "window" in low:
        if v == 1:
            return 90  # frosted_laminated_glass
        if v == 3:
            return 106  # raindrop_curtain_glass
        if v == 5:
            return 97  # boutique_display_case
        if v == 7:
            return 96  # office_warm_ceiling
        if fallback_64 is not None:
            return int(fallback_64(part, color, variant)) & 0x3F
    if "aluminum" in low or "titanium" in low or "cocoon" in low:
        return 88 if (v & 1) == 0 else 89
    if "steel" in low or "girder" in low:
        return 93 if v == 6 else (92 if v == 2 else 24)
    if "roof" in low:
        return 95 if v == 7 else (94 if (v & 1) == 1 else 5)
    if "subway" in low:
        return 73 if (v & 1) == 0 else 76
    if "sidewalk" in low or "paver" in low or "plaza" in low:
        return 72 if v == 7 else (107 if v == 5 else 35)
    if "storefront" in low or "shop" in low or "kiosk" in low:
        return 81 if (v & 1) == 0 else 99
    if "lamp-pole" in low or "gantry" in low:
        return 83 if (v & 1) == 0 else 26
    if "facade" in low or "wall" in low or "tower" in low or "building" in low:
        if v == 5:
            return 91  # architectural_fairfaced_concrete
        if v == 6:
            return 111  # neon_bounce_wet_wall

    if fallback_64 is not None:
        return int(fallback_64(part, color, variant)) & 0x3F
    return 0
