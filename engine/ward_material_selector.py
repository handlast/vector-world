"""Data-driven architectural material selector for Shibuya Ward buildings.

Reuses existing validated VEC1 urban base material IDs (0..126; never reserved
slot 127) from `surface_catalog.BASE_IDS` without changing wire layout, PBR
definitions, geometry, physics, or collision.

All default assignments for anonymous PLATEAU ward shells are explicitly tagged
`evidence="inferred"` (游戏推断) because the source dataset provides massing
and coarse style class rather than per-facade material surveys.
"""
from __future__ import annotations

import zlib
from dataclasses import dataclass

from surface_catalog import BASE_IDS

_VALID_BASE_IDS = frozenset(BASE_IDS.values())

EVIDENCE_INFERRED = "inferred"
EVIDENCE_VERIFIED = "verified"


@dataclass(frozen=True, slots=True)
class BuildingMaterialFamily:
    """Reusable material slot recipe for a building typology."""

    family_id: str
    wall_slots: tuple[int, ...]
    podium_slots: tuple[int, ...]
    glass_slots: tuple[int, ...]
    storefront_slots: tuple[int, ...]
    roof_slots: tuple[int, ...]
    structure_slots: tuple[int, ...]
    evidence: str = EVIDENCE_INFERRED


@dataclass(frozen=True, slots=True)
class WardMaterialAssignment:
    """Resolved base material IDs (0..126) for one ward building shell."""

    family_id: str
    evidence: str
    wall: int
    podium: int
    glass: int
    storefront: int
    roof: int
    structure: int


# Data-driven typology table keyed by PLATEAU style code `s` (0..7).
# IDs come verbatim from `shibuya_materials_128.MATERIAL_FAMILIES_128`:
#   Concrete: 0 std, 1 rough, 2 panel, 5 roof_concrete, 7 weathered, 91 fairfaced
#   Glass:    8/9/10 curtain_a/b/c, 11 skylight, 12 subway, 90 frosted, 106 raindrop
#   Metals:   24 structural_steel, 25 hvac_metal, 27 aluminum_a, 28 titanium_b,
#             88 champagne_alu, 89 black_titanium, 92 perforated_mesh, 93 mirror_steel
#   Stone:    36 granite_ashlar, 38 dark_curb/slate, 39 plaza_stone,
#             101 stairwell_terrazzo, 107 wet_dark_granite
#   Ceramic:  40..47 ceramic_0..7
#   Brick:    48..51 brick_0..3
#   Timber:   52 timber_louver, 53 cedar_plank, 54 wood_panel, 55 dark_timber
#   Roof:     5 roof_concrete, 94 roof_gravel_membrane, 95 helipad_nonslip_coat
#   Shop window: 97 boutique_display_case (glazed); opaque shop finishes do not belong on panes.
MATERIAL_FAMILIES: dict[int, tuple[BuildingMaterialFamily, ...]] = {
    0: (  # scramble_core
        BuildingMaterialFamily(
            family_id="scramble_concrete_glass",
            wall_slots=(2, 91),
            podium_slots=(24, 107),
            glass_slots=(9, 106),
            storefront_slots=(97, 9),
            roof_slots=(94, 5),
            structure_slots=(24, 89),
        ),
    ),
    1: (  # landmark_tower
        BuildingMaterialFamily(
            family_id="landmark_champagne_curtain",
            wall_slots=(88, 27),
            podium_slots=(36, 107),
            glass_slots=(8, 106, 9),
            storefront_slots=(97, 8),
            roof_slots=(5, 94),
            structure_slots=(89, 93, 24),
        ),
        BuildingMaterialFamily(
            family_id="landmark_titanium_curtain",
            wall_slots=(28, 89),
            podium_slots=(107, 24),
            glass_slots=(9, 90, 8),
            storefront_slots=(97, 9),
            roof_slots=(5, 94),
            structure_slots=(92, 24, 88),
        ),
    ),
    2: (  # shrine_temple (non-emissive timber/stone/slate; replaces legacy lamp/neon IDs)
        BuildingMaterialFamily(
            family_id="shrine_timber_stone",
            wall_slots=(53, 55),
            podium_slots=(36, 39),
            glass_slots=(90, 11),
            storefront_slots=(90, 11),
            roof_slots=(38, 55),
            structure_slots=(52, 55),
        ),
    ),
    3: (  # station_transit
        BuildingMaterialFamily(
            family_id="transit_steel_concrete",
            wall_slots=(24, 91, 2),
            podium_slots=(36, 101, 24),
            glass_slots=(12, 90),
            storefront_slots=(12, 97),
            roof_slots=(94, 5),
            structure_slots=(92, 25, 24),
        ),
    ),
    4: (  # park_pavilion (non-emissive timber/concrete; replaces legacy lamp_accent wall)
        BuildingMaterialFamily(
            family_id="pavilion_timber_concrete",
            wall_slots=(52, 53, 91),
            podium_slots=(39, 36),
            glass_slots=(11, 90, 12),
            storefront_slots=(12, 90),
            roof_slots=(94, 5),
            structure_slots=(53, 24),
        ),
    ),
    5: (  # commercial_retail
        BuildingMaterialFamily(
            family_id="commercial_ceramic_tile",
            wall_slots=(40, 41, 42, 43, 44, 45, 46, 47),
            podium_slots=(107, 36),
            glass_slots=(9, 106, 10),
            storefront_slots=(97, 9, 90),
            roof_slots=(94, 5),
            structure_slots=(24, 25),
        ),
        BuildingMaterialFamily(
            family_id="commercial_brick_arcade",
            wall_slots=(48, 49, 50),
            podium_slots=(36, 39),
            glass_slots=(10, 90),
            storefront_slots=(10, 90, 97),
            roof_slots=(5, 94),
            structure_slots=(24, 2),
        ),
        BuildingMaterialFamily(
            family_id="commercial_concrete_panel",
            wall_slots=(2, 91, 0),
            podium_slots=(24, 107),
            glass_slots=(8, 9),
            storefront_slots=(97, 90),
            roof_slots=(94, 5),
            structure_slots=(24, 92),
        ),
        BuildingMaterialFamily(
            family_id="commercial_metal_glass",
            wall_slots=(27, 88),
            podium_slots=(89, 107),
            glass_slots=(106, 9, 8),
            storefront_slots=(97, 9),
            roof_slots=(94, 5),
            structure_slots=(89, 92, 24),
        ),
        BuildingMaterialFamily(
            family_id="commercial_timber_modern",
            wall_slots=(52, 54),
            podium_slots=(107, 36),
            glass_slots=(90, 10),
            storefront_slots=(90, 10),
            roof_slots=(5, 94),
            structure_slots=(55, 24),
        ),
    ),
    6: (  # office_highrise
        BuildingMaterialFamily(
            family_id="office_curtain_alu",
            wall_slots=(27, 88),
            podium_slots=(36, 107),
            glass_slots=(8, 9),
            storefront_slots=(97, 8),
            roof_slots=(94, 5),
            structure_slots=(24, 89),
        ),
        BuildingMaterialFamily(
            family_id="office_dark_titanium",
            wall_slots=(89, 28),
            podium_slots=(107, 24),
            glass_slots=(106, 8),
            storefront_slots=(9, 97),
            roof_slots=(94, 5),
            structure_slots=(93, 24),
        ),
        BuildingMaterialFamily(
            family_id="office_ceramic_midrise",
            wall_slots=(42, 44, 45, 46),
            podium_slots=(36, 101),
            glass_slots=(90, 10),
            storefront_slots=(10, 90),
            roof_slots=(5, 94),
            structure_slots=(2, 24),
        ),
        BuildingMaterialFamily(
            family_id="office_fairfaced_concrete",
            wall_slots=(91, 0, 2),
            podium_slots=(24, 101),
            glass_slots=(9, 11),
            storefront_slots=(9, 97),
            roof_slots=(94, 5),
            structure_slots=(92, 24),
        ),
    ),
    7: (  # residential
        BuildingMaterialFamily(
            family_id="residential_brick",
            wall_slots=(48, 49, 50, 51),
            podium_slots=(36, 39),
            glass_slots=(90, 10),
            storefront_slots=(10, 90),
            roof_slots=(5, 94),
            structure_slots=(2, 24),
        ),
        BuildingMaterialFamily(
            family_id="residential_ceramic",
            wall_slots=(40, 41, 43, 47),
            podium_slots=(1, 39),
            glass_slots=(10, 11),
            storefront_slots=(10, 11),
            roof_slots=(94, 5),
            structure_slots=(25, 24),
        ),
        BuildingMaterialFamily(
            family_id="residential_concrete",
            wall_slots=(7, 1, 91),
            podium_slots=(39, 107),
            glass_slots=(10, 12),
            storefront_slots=(12, 10),
            roof_slots=(5, 94),
            structure_slots=(27, 24),
        ),
        BuildingMaterialFamily(
            family_id="residential_timber_cladding",
            wall_slots=(53, 54, 55),
            podium_slots=(36, 1),
            glass_slots=(11, 10),
            storefront_slots=(11, 90),
            roof_slots=(94, 5),
            structure_slots=(52, 24),
        ),
    ),
}


def validate_material_families(
    table: dict[int, tuple[BuildingMaterialFamily, ...]] = MATERIAL_FAMILIES,
) -> None:
    """Validate that every referenced material slot is an active urban base ID (0..126)."""
    for style, families in table.items():
        if not families:
            raise ValueError(f"style {style} has no material families")
        for fam in families:
            if fam.evidence not in (EVIDENCE_INFERRED, EVIDENCE_VERIFIED):
                raise ValueError(f"invalid evidence tag {fam.evidence!r} in {fam.family_id}")
            for role in (
                "wall_slots",
                "podium_slots",
                "glass_slots",
                "storefront_slots",
                "roof_slots",
                "structure_slots",
            ):
                slots = getattr(fam, role)
                if not slots:
                    raise ValueError(f"empty {role} in {fam.family_id}")
                for slot in slots:
                    if type(slot) is not int or slot not in _VALID_BASE_IDS:
                        raise ValueError(
                            f"invalid or reserved material slot {slot!r} in {fam.family_id}.{role}"
                        )


validate_material_families()


def _stable_seed(bldg_id: str, chunk_key: str) -> int:
    """Deterministic seed independent of iteration order or cache eviction."""
    return zlib.crc32(f"{chunk_key}:{bldg_id}".encode("utf-8")) & 0xFFFFFFFF


def _pick(slots: tuple[int, ...], seed: int, shift: int) -> int:
    return slots[(seed >> shift) % len(slots)]


def select_ward_building_materials(
    rec: dict,
    chunk_key: str,
    *,
    style: int | None = None,
    height: float | None = None,
) -> WardMaterialAssignment:
    """Select deterministic, typology-appropriate base material IDs for one building.

    Does not read `_inferred_facade` paint colors so color palettes and material
    assignments remain orthogonal.
    """
    s = int(rec.get("s", 7) if style is None else style)
    h = float(rec.get("h", 12.0) if height is None else height)
    families = MATERIAL_FAMILIES.get(s, MATERIAL_FAMILIES[7])
    seed = _stable_seed(str(rec.get("id", "")), str(chunk_key))
    fam = families[seed % len(families)]

    roof = _pick(fam.roof_slots, seed, 17)
    # Tall office/landmark roofs may carry helipad non-slip coating (slot 95)
    # when the family permits roof membrane variation.
    if s in (1, 6) and h >= 48.0 and (seed & 0x1F) == 0:
        roof = 95

    return WardMaterialAssignment(
        family_id=fam.family_id,
        evidence=fam.evidence,
        wall=_pick(fam.wall_slots, seed, 4),
        podium=_pick(fam.podium_slots, seed, 8),
        glass=_pick(fam.glass_slots, seed, 12),
        storefront=_pick(fam.storefront_slots, seed, 20),
        roof=roof,
        structure=_pick(fam.structure_slots, seed, 24),
    )
