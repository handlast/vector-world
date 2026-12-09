"""Data-driven skill commands and effect resolution for Sunfall Vale."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np


SKILL_SPEC_FORMAT = "skill-spec/1"
EFFECT_CHANNELS = frozenset({
    "hp_damage", "poise_damage", "control", "buff", "terrain", "movement", "summon",
})

# (CONST_NAME, channels, hp, poise, ctrl, mode, strength, mass_limit)
_SKILL_DEFS = (
    ("SPATIAL_SLASH", ("hp_damage", "poise_damage", "terrain"), 90.0, 42.0, 0.0, "slice", 1.0, None),
    ("GOLDEN_CHAIN", ("control", "poise_damage"), 0.0, 55.0, 6.0, "bind", 0.075, None),
    ("BLACK_HOLE", ("movement",), 0.0, 0.0, 0.0, "attract", 0.36, 1200.0),
    # Gojo Satoru (五条悟)
    ("LIMITLESS_INFINITY", ("buff", "control", "movement"), 0.0, 0.0, 4.5, "infinity_barrier", 0.88, None),
    ("LAPSE_BLUE", ("movement", "hp_damage", "poise_damage"), 72.0, 36.0, 0.0, "blue_vortex", 0.52, 2200.0),
    ("REVERSAL_RED", ("movement", "hp_damage", "poise_damage"), 125.0, 78.0, 0.0, "repulse_blast", 1.45, None),
    ("HOLLOW_PURPLE", ("hp_damage", "poise_damage", "movement", "terrain"), 240.0, 140.0, 0.0, "imaginary_erase", 1.85, None),
    ("UNLIMITED_VOID", ("control", "buff", "terrain"), 0.0, 95.0, 5.5, "domain_void", 1.0, None),
    # Ryomen Sukuna (两面宿傩)
    ("CLEAVE", ("hp_damage", "poise_damage"), 115.0, 64.0, 0.0, "cleave_adapt", 1.25, None),
    ("DISMANTLE", ("hp_damage", "poise_damage", "terrain"), 85.0, 38.0, 0.0, "dismantle_grid", 1.1, None),
    ("WORLD_CUTTING_SLASH", ("hp_damage", "poise_damage", "terrain", "control"), 210.0, 120.0, 0.6, "world_cut", 1.9, None),
    ("FUGA_FLAME", ("hp_damage", "poise_damage", "movement", "terrain"), 195.0, 110.0, 0.0, "flame_arrow", 1.55, None),
    ("MALEVOLENT_SHRINE", ("hp_damage", "poise_damage", "terrain"), 45.0, 28.0, 6.0, "domain_shrine", 1.35, None),
    # General Force / Arcane / Elemental / Buff
    ("ARCANE_IMPACT", ("hp_damage", "poise_damage", "movement"), 95.0, 62.0, 0.0, "shockwave_pulse", 1.3, None),
    ("ARCANE_DOMAIN", ("buff", "control", "terrain"), 0.0, 0.0, 6.5, "domain_amplify", 1.35, None),
    ("POWER_BUFF", ("buff",), 0.0, 0.0, 6.0, "power_amplify", 1.6, None),
    ("GRAVITY_CRUSH", ("movement", "hp_damage", "poise_damage"), 110.0, 95.0, 0.0, "gravity_crush", 1.4, None),
    ("VORTEX_LIFT", ("movement", "control", "hp_damage"), 68.0, 0.0, 2.6, "vortex_lift", 0.95, 1800.0),
    ("FROST_NOVA", ("control", "hp_damage", "poise_damage"), 78.0, 48.0, 3.8, "frost_nova", 0.85, None),
    ("LIGHTNING_CHAIN", ("hp_damage", "poise_damage", "movement"), 105.0, 54.0, 0.0, "lightning_chain", 1.15, None),
    ("STARFALL_METEOR", ("hp_damage", "poise_damage", "movement", "terrain"), 185.0, 130.0, 0.0, "starfall_meteor", 1.7, None),
    # Noita-style Wand Modifiers
    ("TRIGGER_ON_HIT", ("buff",), 0.0, 0.0, 0.0, "wand_trigger", 1.2, None),
    ("MULTICAST_SPLIT", ("buff",), 0.0, 0.0, 0.0, "wand_multicast", 3.0, None),
    ("HOMING_VECTOR", ("buff", "movement"), 0.0, 0.0, 0.0, "wand_homing", 1.25, None),
)
VECTOR_CONTROL_MODES = {"attract_bind", *(row[5] for row in _SKILL_DEFS)}


def register_vector_mode(mode: str) -> str:
    if not mode or not isinstance(mode, str):
        raise ValueError("vector mode must be a non-empty string")
    VECTOR_CONTROL_MODES.add(mode)
    return mode


@dataclass(frozen=True)
class VectorControlSpec:
    mode: str
    strength: float
    mass_limit: float | None = None

    def __post_init__(self):
        if self.mode not in VECTOR_CONTROL_MODES:
            raise ValueError(f"unknown vector control mode: {self.mode!r}")
        if not math.isfinite(float(self.strength)) or self.strength <= 0.0:
            raise ValueError("vector control strength must be positive")
        if self.mass_limit is not None and self.mass_limit <= 0.0:
            raise ValueError("vector control mass limit must be positive")


@dataclass(frozen=True)
class SkillSpec:
    identifier: str
    channels: tuple[str, ...]
    hp_damage: float = 0.0
    poise_damage: float = 0.0
    control_seconds: float = 0.0
    vector_control: VectorControlSpec | None = None

    def __post_init__(self):
        if self.identifier != "skill-spec/1":
            raise ValueError("unsupported skill specification")
        if not self.channels or len(set(self.channels)) != len(self.channels):
            raise ValueError("a skill must declare unique effect channels")
        if set(self.channels) - EFFECT_CHANNELS:
            raise ValueError(f"unknown effect channels: {sorted(set(self.channels) - EFFECT_CHANNELS)}")
        if any(not math.isfinite(float(v)) or v < 0.0 for v in (self.hp_damage, self.poise_damage, self.control_seconds)):
            raise ValueError("skill amounts must be finite and non-negative")
        if self.vector_control is None:
            raise ValueError("every skill must declare vector control")


for _name, _ch, _hp, _poise, _ctrl, _mode, _str, _mass in _SKILL_DEFS:
    globals()[_name] = SkillSpec(
        SKILL_SPEC_FORMAT, _ch, _hp, _poise, _ctrl, VectorControlSpec(_mode, _str, _mass)
    )


def vector_mass(glyph_count, average_coverage=1.0):
    """Mass is the actual character-vector quantity, not the actor's world scale."""
    if glyph_count < 0 or average_coverage < 0.0:
        raise ValueError("vector mass inputs must be non-negative")
    return float(glyph_count) * float(average_coverage)


@dataclass(frozen=True)
class VectorPullResult:
    applied: bool
    mass: float
    capacity: float | None
    offsets: tuple[tuple[float, float, float], ...]
    reason: str


@dataclass(frozen=True)
class VectorSplitResult:
    hit_mask: np.ndarray
    positive_mask: np.ndarray
    negative_mask: np.ndarray
    split_offsets: np.ndarray
    plane_normal: tuple[float, float, float]
    fragment_labels: np.ndarray


def split_vectors_along_curve(
    points, curve_start, curve_end, view_forward, *, radius=3.5, gap=1.1, slide=0.45
):
    """Freeze-select vectors swept by a slash segment and split them into two halves."""
    pts = np.asarray(points, dtype=np.float32)
    n = len(pts)
    start, end = np.asarray(curve_start, np.float32), np.asarray(curve_end, np.float32)
    seg = end - start
    seg_len = float(np.linalg.norm(seg))
    if seg_len <= 1e-6 or n == 0:
        z = np.zeros((n,), dtype=bool)
        return VectorSplitResult(z, z, z, np.zeros((n, 3), np.float32), (0.0, 1.0, 0.0), np.zeros((n,), np.int32))
    d = seg / seg_len
    normal = np.cross(d, np.asarray(view_forward, np.float32))
    if float(np.linalg.norm(normal)) <= 1e-5:
        normal = np.cross(d, np.array([0.0, 1.0, 0.0], np.float32))
    n_len = float(np.linalg.norm(normal))
    normal = normal / n_len if n_len > 1e-5 else np.array([0.0, 1.0, 0.0], np.float32)

    rel = pts - start
    closest = start + np.clip(rel @ d, 0.0, seg_len)[:, None] * d
    hit = np.linalg.norm(pts - closest, axis=1) <= float(radius)
    pos = hit & ((rel @ normal) >= 0.0)
    neg = hit & ~pos
    offsets = np.zeros((n, 3), np.float32)
    labels = np.zeros((n,), np.int32)
    shift = normal * float(gap) + d * float(slide)
    offsets[pos], offsets[neg] = shift, -shift
    labels[pos], labels[neg] = 1, 2
    return VectorSplitResult(hit, pos, neg, offsets, tuple(map(float, normal)), labels)


def attract_all_vectors(points, center, glyph_count, spec=BLACK_HOLE.vector_control):  # noqa: F821
    """Pull every vector toward one point, or reject the whole body as too heavy."""
    if spec.mode not in ("attract", "blue_vortex"):
        raise ValueError("attract_all_vectors requires an attract vector control")
    mass = vector_mass(glyph_count)
    if spec.mass_limit is not None and mass > spec.mass_limit:
        return VectorPullResult(False, mass, spec.mass_limit, tuple((0.0, 0.0, 0.0) for _ in points), "too-heavy")
    occupancy = 0.0 if spec.mass_limit is None else min(0.92, mass / spec.mass_limit * 0.92)
    factor = spec.strength * (1.0 - occupancy)
    offsets = tuple(tuple((float(center[i]) - float(pt[i])) * factor for i in range(3)) for pt in points)
    return VectorPullResult(True, mass, spec.mass_limit, offsets, "attracted")


@dataclass(frozen=True)
class SkillCommand:
    """A renderer-independent instruction emitted by one skill cast."""
    cast_id: str
    target_id: str
    channel: str
    amount: float = 0.0
    source: str = ""
    payload: tuple[tuple[str, object], ...] = ()

    def __post_init__(self):
        if not self.cast_id or not self.target_id:
            raise ValueError("skill commands require cast and target identifiers")
        if self.channel not in EFFECT_CHANNELS:
            raise ValueError(f"unknown effect channel: {self.channel!r}")
        if not math.isfinite(float(self.amount)):
            raise ValueError("skill command amount must be finite")

    def get(self, key, default=None):
        return dict(self.payload).get(key, default)


@dataclass(frozen=True)
class BuffModifier:
    identifier: str
    hp_multiplier: float = 1.0
    poise_multiplier: float = 1.0
    defense_multiplier: float = 1.0
    speed_multiplier: float = 1.0
    duration: float = 0.0

    def __post_init__(self):
        for name in ("hp_multiplier", "poise_multiplier", "defense_multiplier", "speed_multiplier"):
            val = float(getattr(self, name))
            if not math.isfinite(val) or val <= 0.0:
                raise ValueError(f"{name} must be finite and positive")


@dataclass
class EffectHit:
    target_id: str
    channel: str
    requested: float
    applied: float


@dataclass
class EffectResult:
    hits: list[EffectHit] = field(default_factory=list)
    skipped_duplicates: int = 0


def _buff_value(command):
    payload = dict(command.payload)
    return BuffModifier(
        identifier=str(payload.get("identifier", command.cast_id)),
        hp_multiplier=float(payload.get("hp_multiplier", 1.0)),
        poise_multiplier=float(payload.get("poise_multiplier", 1.0)),
        defense_multiplier=float(payload.get("defense_multiplier", 1.0)),
        speed_multiplier=float(payload.get("speed_multiplier", 1.0)),
        duration=float(payload.get("duration", command.amount)),
    )


class SkillEffectEngine:
    """Resolve channel commands once per target while preserving modifier order."""

    def __init__(self):
        self._seen: set[tuple[str, str, str]] = set()

    def reset(self):
        self._seen.clear()

    def apply(self, commands, targets) -> EffectResult:
        result = EffectResult()
        ordered = sorted(commands, key=lambda c: (c.channel != "buff", c.target_id, c.channel, c.source))
        hp_mult = {tid: 1.0 for tid in targets}
        poise_mult = {tid: 1.0 for tid in targets}
        accepted = []
        for cmd in ordered:
            key = (cmd.cast_id, cmd.target_id, cmd.channel)
            if key in self._seen:
                result.skipped_duplicates += 1
                continue
            self._seen.add(key)
            accepted.append(cmd)
            if cmd.channel == "buff":
                mod = _buff_value(cmd)
                hp_mult[cmd.target_id] *= mod.hp_multiplier
                poise_mult[cmd.target_id] *= mod.poise_multiplier
        for cmd in accepted:
            target = targets.get(cmd.target_id)
            if target is None:
                continue
            if cmd.channel == "buff":
                target.add_buff(_buff_value(cmd))
            elif cmd.channel == "hp_damage":
                applied = target.apply_hp_damage(max(0.0, cmd.amount * hp_mult[cmd.target_id]))
                result.hits.append(EffectHit(cmd.target_id, cmd.channel, cmd.amount, applied))
            elif cmd.channel == "poise_damage":
                applied = target.apply_poise_damage(max(0.0, cmd.amount * poise_mult[cmd.target_id]))
                result.hits.append(EffectHit(cmd.target_id, cmd.channel, cmd.amount, applied))
            elif cmd.channel == "control":
                applied = target.apply_control(cmd.amount, cmd.source, dict(cmd.payload))
                result.hits.append(EffectHit(cmd.target_id, cmd.channel, cmd.amount, applied))
        return result


@dataclass(frozen=True)
class SpatialCurve:
    """A renderer-independent polyline sampled from the press-time camera."""
    points: tuple[tuple[float, float, float], ...]
    segment_lengths: tuple[float, ...]
    path_distance: float

    def sample_segments(self):
        yield from zip(self.points, self.points[1:], self.segment_lengths)


def _norm(vector):
    length = math.sqrt(sum(v * v for v in vector))
    return (0.0, 0.0, -1.0) if length <= 1e-12 else tuple(v / length for v in vector)


def _rotate_direction(forward, right, yaw_delta, pitch_delta):
    c, s = math.cos(yaw_delta), math.sin(yaw_delta)
    yawed = (forward[0] * c + right[0] * s, forward[1], forward[2] * c + right[2] * s)
    ra = _norm((-yawed[2], 0.0, yawed[0]))
    pc, ps = math.cos(pitch_delta), math.sin(pitch_delta)
    cross = (ra[1] * yawed[2] - ra[2] * yawed[1], ra[2] * yawed[0] - ra[0] * yawed[2], ra[0] * yawed[1] - ra[1] * yawed[0])
    proj = sum(a * b for a, b in zip(ra, yawed))
    return _norm(tuple(yawed[i] * pc + cross[i] * ps + ra[i] * proj * (1.0 - pc) for i in range(3)))


def _resample(points, target_distance):
    if len(points) < 2:
        points = (points[0], points[0])
    lengths = [math.dist(a, b) for a, b in zip(points, points[1:])]
    if sum(lengths) <= 1e-9:
        d = _norm(tuple(points[1][i] - points[0][i] for i in range(3)))
        return (points[0], tuple(points[0][i] + d[i] * target_distance for i in range(3))), (target_distance,)
    sampled = [points[0]]
    for a, b, length in zip(points, points[1:], lengths):
        steps = max(1, int(math.ceil(length / 2.5)))
        for st in range(1, steps + 1):
            r = st / steps
            sampled.append(tuple(a[i] + (b[i] - a[i]) * r for i in range(3)))
    resampled, remaining = [sampled[0]], target_distance
    for a, b in zip(sampled, sampled[1:]):
        seg = math.dist(a, b)
        if seg <= 0.0:
            continue
        r = min(remaining, seg) / seg
        resampled.append(tuple(a[i] + (b[i] - a[i]) * r for i in range(3)))
        remaining -= min(remaining, seg)
        if remaining <= 1e-9:
            break
    return tuple(resampled), tuple(math.dist(a, b) for a, b in zip(resampled, resampled[1:]))


def build_spatial_curve(camera, gesture, pointer_distance, *, minimum=10.0, maximum=32.0):
    """Build a stable 3-D curve from the camera snapshot at mouse-down."""
    if minimum <= 0.0 or maximum < minimum:
        raise ValueError("invalid slash range")
    eye, forward, right, _up = camera.basis()
    samples = list(gesture or [(0.0, 0.0)])
    if len(samples) > 32:
        stride = (len(samples) - 1) / 31.0
        samples = [samples[int(round(i * stride))] for i in range(32)]
    if len(samples) == 1:
        samples.append(samples[0])
    stretched = min(maximum, minimum + (maximum - minimum) * min(1.0, max(0.0, pointer_distance) / 180.0))
    raw, pt, step = [eye], eye, stretched / len(samples)
    for yaw_d, pitch_d in samples:
        d = _rotate_direction(forward, right, float(yaw_d), float(pitch_d))
        pt = tuple(pt[i] + d[i] * step for i in range(3))
        raw.append(pt)
    pts, segs = _resample(raw, stretched)
    return SpatialCurve(pts, segs, sum(segs))
