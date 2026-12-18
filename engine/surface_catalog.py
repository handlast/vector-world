"""Stable surface identities. Catalog capacity is NOT the negotiated wire width."""
from dataclasses import dataclass
from operator import index
from types import MappingProxyType

from shibuya_materials_128 import MATERIAL_FAMILIES_128, MAT16_CRACK_SHIFT, MAT16_STATE_SHIFT


@dataclass(frozen=True, slots=True)
class SurfaceLayout:
    """A 16-bit word: base, optional finish, two crack bits, then state."""
    base_bits: int
    crack_shift: int
    state_shift: int

    def __post_init__(self):
        if not (0 < self.base_bits <= self.crack_shift and
                self.crack_shift + 2 == self.state_shift <= 12):
            raise ValueError("a VEC1 layout must retain two crack and at least four state bits")

    @property
    def base_mask(self):
        return (1 << self.base_bits) - 1

    def replace_base(self, words, slots, state):
        """Replace only the base; accumulate flags without losing finish or cracks."""
        return (words & (0xFFFF ^ self.base_mask)) | slots | (state << self.state_shift)


LEGACY = SurfaceLayout(8, MAT16_CRACK_SHIFT, MAT16_STATE_SHIFT)
DISTRICT = SurfaceLayout(7, 10, 12)
FINISHES = ("original", "rain", "polished", "brushed", "weathered", "satin", "coated", "aged")


def _base_names():
    # Numeric family keys, not dict insertion order, are part of the wire ABI.
    if set(MATERIAL_FAMILIES_128) != set(range(16)):
        raise ValueError("urban family keys must be 0..15")
    names = []
    for family in range(16):
        _, rows = MATERIAL_FAMILIES_128[family]
        if len(rows) != 8:
            raise ValueError(f"expected 8 surfaces in family {family}")
        names.extend(rows)
    if names[127] != "reserved_slot_127" or len(set(names)) != len(names):
        raise ValueError("duplicate urban keys or missing reservation")
    return tuple(names)


BASE_NAMES = _base_names()
BASE_IDS = MappingProxyType({name: i for i, name in enumerate(BASE_NAMES) if i != 127})
MATERIALS = tuple((name, finish) for finish in FINISHES for name in BASE_NAMES)


@dataclass(frozen=True, slots=True)
class ThemePack:
    """A sparse allocation. Empty slots are reserved, never substitute materials."""
    key: str
    first: int
    capacity: int
    entries: tuple[tuple[str, str] | None, ...] = ()

    def __post_init__(self):
        if (not isinstance(self.key, str) or not self.key.strip()
                or type(self.first) is not int or type(self.capacity) is not int
                or self.first < 0 or self.capacity <= 0 or not isinstance(self.entries, tuple)
                or len(self.entries) > self.capacity):
            raise ValueError("invalid theme allocation")
        named = [row for row in self.entries if row is not None]
        if any(not isinstance(row, tuple) or len(row) != 2 or
               any(not isinstance(key, str) or not key.strip() for key in row) for row in named):
            raise ValueError("invalid surface key")
        if len(set(named)) != len(named):
            raise ValueError("duplicate surface key within pack")

    def catalog_id(self, local_id):
        slot = index(local_id)
        if not 0 <= slot < len(self.entries) or self.entries[slot] is None:
            raise ValueError(f"unassigned {self.key} slot {slot}")
        return self.first + slot

    def district_id(self, local_id):
        """Validate raw IDs *before* casting or packing. Bit 10 is already crack."""
        value = self.catalog_id(local_id)
        if value >= (1 << DISTRICT.crack_shift):
            raise ValueError("not representable in VEC1 district mode")
        return value


def registry(packs, capacity):
    if type(capacity) is not int or capacity <= 0:
        raise ValueError("invalid atlas capacity")
    result = {}
    end = 0
    for pack in sorted(packs, key=lambda p: p.first):
        if pack.key in result or pack.first < end or pack.first + pack.capacity > capacity:
            raise ValueError(f"duplicate, overlapping or overflowing theme: {pack.key}")
        result[pack.key] = pack
        end = pack.first + pack.capacity
    return MappingProxyType(result)


CATALOG_CAPACITY = 2048
PACKS = registry((
    ThemePack("urban", 0, 1024, tuple(row if row[0] in BASE_IDS else None for row in MATERIALS)),
    ThemePack("nature", 1024, 512),
    ThemePack("magic", 1536, 512),
), CATALOG_CAPACITY)

# Compile a lookup once, not a chain of string/manifest checks per city vector.
# Reserved bases are absent, not clamped or aliased to a usable entry.
URBAN_ROWS = tuple(
    MappingProxyType({base: PACKS["urban"].district_id(base + page * len(BASE_NAMES))
                      for base in BASE_IDS.values()})
    for page in range(len(FINISHES))
)
