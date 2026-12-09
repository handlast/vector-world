"""Scene-agnostic material defaults for glyph-vector rendering.

Scene authors name semantic parts such as ``dragon-armor-left`` or
``forest-canopy`` and receive safe detail, occlusion and silhouette defaults
without hand-tuning every object.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

try:
    from numba import njit
except ImportError:
    njit = None


@dataclass(frozen=True)
class MaterialProfile:
    kind: str
    shade: float
    detail: float
    coverage: float
    occludes: bool = True
    rim_rgb: tuple[float, float, float] = (1.0, 1.0, 1.0)


PROFILES = {
    "terrain": MaterialProfile("terrain", 0.62, 0.24, 1.15),
    "water": MaterialProfile(
        "water",
        0.48,
        0.68,
        0.78,
        rim_rgb=(1.08, 1.10, 1.16),
    ),
    "architecture": MaterialProfile(
        "architecture",
        0.66,
        0.62,
        1.14,
        rim_rgb=(1.12, 1.12, 1.10),
    ),
    "structure": MaterialProfile(
        "structure",
        0.60,
        0.82,
        0.16,
        occludes=False,
        rim_rgb=(1.08, 1.08, 1.05),
    ),
    "vegetation": MaterialProfile(
        "vegetation",
        0.59,
        0.60,
        0.58,
        rim_rgb=(1.18, 1.26, 1.12),
    ),
    "creature": MaterialProfile(
        "creature",
        0.56,
        0.90,
        0.34,
        rim_rgb=(1.20, 1.16, 1.12),
    ),
    "creature-body": MaterialProfile(
        "creature-body",
        0.50,
        0.88,
        0.38,
        rim_rgb=(1.24, 1.18, 1.10),
    ),
    "creature-limb": MaterialProfile(
        "creature-limb",
        0.70,
        0.94,
        0.30,
        rim_rgb=(1.42, 1.31, 1.15),
    ),
    "boss-body": MaterialProfile(
        "boss-body",
        0.56,
        0.78,
        0.86,
        rim_rgb=(1.32, 1.24, 1.08),
    ),
    "boss-limb": MaterialProfile(
        "boss-limb",
        0.74,
        0.76,
        0.54,
        rim_rgb=(1.52, 1.38, 1.16),
    ),
    "armor": MaterialProfile(
        "armor",
        0.84,
        0.96,
        0.82,
        rim_rgb=(1.36, 1.28, 1.10),
    ),
    "effect": MaterialProfile(
        "effect",
        0.90,
        1.0,
        0.22,
        occludes=False,
        rim_rgb=(1.40, 1.24, 1.08),
    ),
    "accent": MaterialProfile(
        "accent",
        0.78,
        1.0,
        0.18,
        occludes=False,
        rim_rgb=(1.24, 1.18, 1.08),
    ),
    "unknown": MaterialProfile("unknown", 0.56, 0.65, 0.30),
}

_BODY_PARTS = {
    "body",
    "torso",
    "chest",
    "pelvis",
    "head",
    "face",
    "hair",
    "neck",
    "waist",
    "skirt",
    "mantle",
    "robe",
    "cloth",
    "身体",
    "躯干",
    "胸甲",
    "骨盆",
    "头",
    "脸",
    "头发",
    "颈",
    "腰",
    "裙",
    "披风",
    "长袍",
}
_LIMB_PARTS = {
    "arm",
    "forearm",
    "shoulder",
    "fist",
    "hand",
    "leg",
    "thigh",
    "shin",
    "foot",
    "boot",
    "shoe",
    "wing",
    "tail",
    "ear",
    "finger",
    "thumb",
    "glove",
    "bracer",
    "手臂",
    "前臂",
    "肩",
    "拳",
    "手",
    "腿",
    "大腿",
    "小腿",
    "脚",
    "靴",
    "鞋",
    "翼",
    "翅膀",
    "尾",
    "耳",
    "指",
}
_VEGETATION_TOKENS = {
    "tree",
    "leaf",
    "canopy",
    "crown",
    "grass",
    "foliage",
    "vine",
    "flower",
    "bush",
    "moss",
    "树",
    "叶",
    "冠",
    "草",
    "森林",
    "花",
    "藤",
    "灌木",
    "苔",
}
_ARCHITECTURE_TOKENS = {
    "building",
    "wall",
    "roof",
    "tower",
    "house",
    "ship",
    "bridge",
    "column",
    "pillar",
    "window",
    "door",
    "ridge",
    "arena",
    "gate",
    "pedestal",
    "monument",
    "shrine",
    "建筑",
    "墙",
    "屋顶",
    "塔楼",
    "房屋",
    "船",
    "桥",
    "柱",
    "窗",
    "门",
    "平台",
    "广场",
    "祭坛",
    "遗迹",
    "神殿",
    "城门",
    "基座",
    "纪念碑",
}
_CREATURE_TOKENS = {
    "monster",
    "thrall",
    "creature",
    "enemy",
    "player",
    "npc",
    "dragon",
    "wolf",
    "bird",
    "fish",
    "squid",
    "whale",
    "cat",
    "dog",
    "horse",
    "rabbit",
    "deer",
    "beast",
    "animal",
    "怪物",
    "敌人",
    "玩家",
    "角色",
    "人物",
    "龙",
    "狼",
    "鸟",
    "鱼",
    "鲸",
    "兽",
    "生物",
}
_EFFECT_TOKENS = {
    "core",
    "crack",
    "fire",
    "flame",
    "magic",
    "glow",
    "slash",
    "impact",
    "particle",
    "beam",
    "rune",
    "portal",
    "energy",
    "orb",
    "star",
    "spoke",
    "spokes",
    "ring",
    "comet",
    "diamond",
    "魔法",
    "法术",
    "火焰",
    "光效",
    "发光",
    "辉光",
    "粒子",
    "符文",
    "传送",
    "法阵",
    "能量",
    "战斗",
    "冲击",
    "斩击",
    "光球",
    "星",
    "环",
    "彗星",
}
_STRUCTURE_TOKENS = {
    "rail",
    "post",
    "wire",
    "rope",
    "antenna",
    "horn",
    "spike",
    "blade",
    "staff",
    "ridge",
    "栏杆",
    "缆",
    "绳索",
    "天线",
    "角",
    "尖刺",
    "刀刃",
    "剑",
    "长杖",
}
_ARMOR_TOKENS = {"armor", "plate", "shield", "盔甲", "护甲", "装甲", "护盾", "甲胄"}
_ACCENT_TOKENS = {"eye", "lamp", "lantern", "window", "door", "眼", "灯", "窗", "门"}
_CHARACTER_CONTEXT = {
    "character",
    "creature",
    "human",
    "humanoid",
    "elf",
    "dwarf",
    "mage",
    "warrior",
    "player",
    "npc",
    "enemy",
    "monster",
    "animal",
    "角色",
    "人物",
    "人类",
    "法师",
    "战士",
    "敌人",
    "怪物",
    "动物",
}
_MAGIC_CONTEXT = {
    "magic",
    "spell",
    "effect",
    "rune",
    "seal",
    "portal",
    "魔法",
    "法术",
    "特效",
    "符文",
    "法阵",
    "传送",
}
_BUILDING_CONTEXT = {
    "building",
    "architecture",
    "tower",
    "house",
    "ship",
    "建筑",
    "塔楼",
    "房屋",
    "船只",
}
_PLANT_CONTEXT = {
    "plant",
    "tree",
    "vegetation",
    "flower",
    "植物",
    "树木",
    "花草",
}
_MACHINE_CONTEXT = {
    "machine",
    "mechanical",
    "vehicle",
    "robot",
    "mech",
    "机械",
    "车辆",
    "机器人",
}
_ARTIFACT_CONTEXT = {
    "artifact",
    "relic",
    "prop",
    "tool",
    "道具",
    "遗物",
    "工具",
    "武器",
}


def _matches(source, tokens, markers):
    return bool(tokens & markers) or any(
        not marker.isascii() and marker in source
        for marker in markers
    )


def entity_context(entity) -> str:
    return " ".join(
        value
        for value in (
            getattr(entity, "kind", ""),
            getattr(entity, "material", ""),
            getattr(entity, "name", ""),
            getattr(entity, "description", ""),
        )
        if value
    )


@lru_cache(maxsize=256)
def classify_material(part: str, context: str = "") -> str:
    """Resolve arbitrary agent-authored part names to a stable visual class."""
    name = re.sub(r"[\W_]+", "-", str(part).lower()).strip("-")
    tokens = set(name.split("-"))
    context_tokens = set(
        re.sub(r"[\W_]+", "-", str(context).lower()).strip("-").split("-")
    )
    if not name:
        return "unknown"
    if _matches(name, tokens, _ARMOR_TOKENS):
        return "armor"
    if name == "ground" or _matches(
        name,
        tokens,
        {
            "terrain",
            "land",
            "floor",
            "soil",
            "rock",
            "cliff",
            "地面",
            "土地",
            "地板",
            "地砖",
            "岩石",
            "岩壁",
            "悬崖",
            "沙地",
        },
    ):
        return "terrain"
    if _matches(
        name,
        tokens,
        {
            "water",
            "river",
            "lake",
            "ocean",
            "sea",
            "wave",
            "水面",
            "河流",
            "湖",
            "海",
            "波浪",
        },
    ):
        return "water"
    if _matches(name, tokens, _EFFECT_TOKENS):
        return "effect"
    if _matches(name, tokens, _ACCENT_TOKENS):
        return "accent"
    if "boss" in tokens or "首领" in name or "头目" in name:
        if _matches(name, tokens, _BODY_PARTS):
            return "boss-body"
        if _matches(name, tokens, _LIMB_PARTS):
            return "boss-limb"
        return "boss-body"
    if _matches(name, tokens, _CREATURE_TOKENS):
        return "creature"
    if _matches(name, tokens, _STRUCTURE_TOKENS):
        return "structure"
    if _matches(name, tokens, _VEGETATION_TOKENS):
        return "vegetation"
    if _matches(name, tokens, _ARCHITECTURE_TOKENS):
        return "architecture"
    if _matches(str(context).lower(), context_tokens, _CHARACTER_CONTEXT):
        if _matches(name, tokens, _BODY_PARTS):
            return "creature-body"
        if _matches(name, tokens, _LIMB_PARTS):
            return "creature-limb"
        return "creature"
    if _matches(str(context).lower(), context_tokens, _MAGIC_CONTEXT):
        return "effect"
    if _matches(str(context).lower(), context_tokens, _BUILDING_CONTEXT):
        return "architecture"
    if _matches(str(context).lower(), context_tokens, _PLANT_CONTEXT):
        return "vegetation"
    if _matches(str(context).lower(), context_tokens, _MACHINE_CONTEXT):
        return "structure"
    if _matches(str(context).lower(), context_tokens, _ARTIFACT_CONTEXT):
        return "structure"
    return "unknown"


def material_profile(part: str, context: str = "") -> MaterialProfile:
    return PROFILES[classify_material(part, context)]


@lru_cache(maxsize=1024)
def glyph_shade(part: str, context: str = "") -> float:
    """Return a material tint without changing legacy unclassified colours."""
    profile = material_profile(part, context)
    if profile.kind == "unknown":
        return 1.0
    # Authored models already contain lighting, so preserve overall luminance
    # while retaining relative material separation around a midpoint.
    return 1.0 + (profile.shade - 0.65) * 0.75


@lru_cache(maxsize=4096)
def shaded_glyph_color(color: str, part: str, context: str = "") -> str:
    """Quantize the generic material tint once before dynamic lighting."""
    shade = glyph_shade(part, context)
    if shade == 1.0:
        return color
    red = max(0, min(255, round(int(color[1:3], 16) * shade)))
    green = max(0, min(255, round(int(color[3:5], 16) * shade)))
    blue = max(0, min(255, round(int(color[5:7], 16) * shade)))
    return f"#{red:02x}{green:02x}{blue:02x}"


def _audit_counts(counts):
    total = sum(counts.values())
    unknown = counts.get("unknown", 0)
    environment = sum(
        counts.get(kind, 0)
        for kind in ("terrain", "water", "architecture", "vegetation")
    )
    focus = sum(
        counts.get(kind, 0)
        for kind in (
            "creature",
            "creature-body",
            "creature-limb",
            "boss-body",
            "boss-limb",
            "armor",
            "accent",
            "effect",
        )
    )
    warnings = []
    if unknown:
        warnings.append("unknown material names")
    if not environment:
        warnings.append("no environment material")
    if not focus:
        warnings.append("no visual focus material")
    return {
        "total": total,
        "categories": dict(sorted(counts.items())),
        "unknown": unknown,
        "unknown_ratio": unknown / max(1, total),
        "warnings": warnings,
    }


def audit_materials(parts, context: str = "") -> dict:
    """Report semantic coverage before a generated scene is accepted."""
    return _audit_counts(
        Counter(classify_material(part, context) for part in parts)
    )


def audit_entities(entities) -> dict:
    """Audit a mixed scene using each entity's kind and material as context."""
    counts = Counter()
    for entity in entities:
        context = entity_context(entity)
        counts.update(
            classify_material(glyph.part, context)
            for glyph in entity.glyphs
        )
    return _audit_counts(counts)


def frame_metrics(background_colors, glyphs, alpha, chars, columns, rows):
    """Return deterministic composition signals for an already packed frame."""
    size = int(columns) * int(rows)
    if any(len(values) != size for values in (
        background_colors,
        glyphs,
        alpha,
        chars,
    )):
        raise ValueError("frame buffers must match the declared canvas")
    background = np.asarray(background_colors, dtype=np.uint32)
    glyph_values = np.asarray(glyphs, dtype=np.uint32)
    coverage = np.asarray(alpha, dtype=np.float32) / 255.0
    try:
        char_values = np.asarray(chars)
    except (TypeError, ValueError):
        char_values = np.fromiter(
            (ord(value) if isinstance(value, str) else int(value) for value in chars),
            dtype=np.uint32,
            count=size,
        )
    background_rgb = np.stack(
        (
            background & 255,
            (background >> 8) & 255,
            (background >> 16) & 255,
        ),
        axis=1,
    ).astype(np.float32)
    glyph_rgb = np.stack(
        (
            glyph_values & 255,
            (glyph_values >> 8) & 255,
            (glyph_values >> 16) & 255,
        ),
        axis=1,
    ).astype(np.float32)
    mixed = (
        background_rgb * (1.0 - coverage[:, None])
        + glyph_rgb * coverage[:, None]
    )
    luminance = (
        mixed[:, 0] * 0.2126
        + mixed[:, 1] * 0.7152
        + mixed[:, 2] * 0.0722
    )
    luminance_grid = luminance.reshape(int(rows), int(columns))
    horizontal = np.abs(np.diff(luminance_grid, axis=1))
    vertical = np.abs(np.diff(luminance_grid, axis=0))
    edges = np.concatenate((horizontal.ravel(), vertical.ravel()))
    chroma = mixed.max(axis=1) - mixed.min(axis=1)
    visible_ratio = float(np.count_nonzero(char_values != 32) / max(1, size))
    bands = len(np.unique(np.clip(luminance // 16, 0, 15).astype(np.uint8)))
    high_frequency = float(np.count_nonzero(edges >= 18.0) / max(1, len(edges)))
    accent_ratio = float(
        np.count_nonzero((luminance >= 128.0) & (chroma >= 40.0)) / max(1, size)
    )
    standard_deviation = float(np.std(luminance))
    range_value = float(np.max(luminance) - np.min(luminance))
    warnings = []
    if visible_ratio <= 0.0:
        warnings.append("empty frame")
    if standard_deviation < 6.0:
        warnings.append("flat composition")
    if bands < 3:
        warnings.append("few luminance bands")
    if high_frequency > 0.42:
        warnings.append("high-frequency noise")
    if accent_ratio < 0.0005:
        warnings.append("no bright accent")
    return {
        "visible_ratio": round(visible_ratio, 5),
        "luminance_mean": round(float(np.mean(luminance)), 3),
        "luminance_std": round(standard_deviation, 3),
        "luminance_range": round(range_value, 3),
        "luminance_bands": bands,
        "high_frequency_density": round(high_frequency, 5),
        "bright_accent_ratio": round(accent_ratio, 5),
        "warnings": warnings,
    }


def _apply_postprocess_kernel(
    background,
    glyphs,
    alpha,
    chars,
    haze,
    vignette,
    columns,
    rows,
):
    for index in range(len(background)):
        x = index % columns
        y = index // columns
        glow_red = 0.0
        glow_green = 0.0
        glow_blue = 0.0
        for offset_y in range(-1, 2):
            neighbor_y = y + offset_y
            if neighbor_y < 0 or neighbor_y >= rows:
                continue
            for offset_x in range(-1, 2):
                neighbor_x = x + offset_x
                if neighbor_x < 0 or neighbor_x >= columns:
                    continue
                neighbor = neighbor_y * columns + neighbor_x
                if alpha[neighbor] == 0:
                    continue
                glyph = glyphs[neighbor]
                red = float(glyph & 255)
                green = float((glyph >> 8) & 255)
                blue = float((glyph >> 16) & 255)
                maximum = max(red, max(green, blue))
                minimum = min(red, min(green, blue))
                char = chars[neighbor]
                if (
                    maximum <= 128.0
                    or maximum - minimum <= 24.0
                    or char == 46
                    or char == 39
                    or (
                        neighbor_y < rows * 0.22
                        and (char == 64 or char == 42 or char == 45)
                    )
                ):
                    continue
                glow_red = max(glow_red, red * 0.22)
                glow_green = max(glow_green, green * 0.22)
                glow_blue = max(glow_blue, blue * 0.22)

        color = background[index]
        red = (
            float(color & 255)
            + haze[y] * 4.0
            + glow_red * 0.30
        ) * vignette[index]
        green = (
            float((color >> 8) & 255)
            + haze[y] * 9.0
            + glow_green * 0.30
        ) * vignette[index]
        blue = (
            float((color >> 16) & 255)
            + haze[y] * 7.0
            + glow_blue * 0.30
        ) * vignette[index]
        background[index] = (
            np.uint32(round(min(255.0, max(0.0, red))))
            | (np.uint32(round(min(255.0, max(0.0, green)))) << 8)
            | (np.uint32(round(min(255.0, max(0.0, blue)))) << 16)
        )


_POSTPROCESS_COMPILED = njit is not None
if _POSTPROCESS_COMPILED:
    _apply_postprocess_kernel = njit(
        cache=True,
        nogil=True,
    )(_apply_postprocess_kernel)


def _apply_postprocess_numpy(
    background,
    glyphs,
    alpha,
    chars,
    haze,
    vignette,
    columns,
    rows,
):
    shape = (rows, columns)
    glyph_values = glyphs.reshape(shape)
    glyph_rgb = np.stack((
        glyph_values & 255,
        (glyph_values >> 8) & 255,
        (glyph_values >> 16) & 255,
    ), axis=2).astype(np.float32)
    char_values = chars.reshape(shape)
    alpha_values = alpha.reshape(shape)
    bright = (
        (alpha_values > 0)
        & (glyph_rgb.max(axis=2) > 128)
        & (glyph_rgb.max(axis=2) - glyph_rgb.min(axis=2) > 24)
        & (char_values != 46)
        & (char_values != 39)
    )
    top_token = (
        ((char_values == 64) | (char_values == 42) | (char_values == 45))
        & (np.arange(rows)[:, None] < rows * 0.22)
    )
    bright &= ~top_token
    signal = glyph_rgb * (bright[..., None] * 0.22)
    padded = np.pad(signal, ((1, 1), (1, 1), (0, 0)))
    glow = np.lib.stride_tricks.sliding_window_view(
        padded,
        (3, 3),
        axis=(0, 1),
    ).max(axis=(-2, -1))

    colors = background.reshape(shape)
    red = (colors & 255).astype(np.float32)
    green = ((colors >> 8) & 255).astype(np.float32)
    blue = ((colors >> 16) & 255).astype(np.float32)
    scale = vignette.reshape(shape)
    red = (red + haze[:, None] * 4.0 + glow[..., 0] * 0.30) * scale
    green = (green + haze[:, None] * 9.0 + glow[..., 1] * 0.30) * scale
    blue = (blue + haze[:, None] * 7.0 + glow[..., 2] * 0.30) * scale
    packed = (
        np.rint(np.clip(red, 0, 255)).astype(np.uint32)
        | (np.rint(np.clip(green, 0, 255)).astype(np.uint32) << 8)
        | (np.rint(np.clip(blue, 0, 255)).astype(np.uint32) << 16)
    )
    background[:] = packed.ravel()


def apply_postprocess(
    background,
    glyphs,
    alpha,
    chars,
    haze,
    vignette,
    columns,
    rows,
):
    """Apply the shared bloom/haze/vignette pass to any packed frame."""
    if _POSTPROCESS_COMPILED:
        _apply_postprocess_kernel(
            background,
            glyphs,
            alpha,
            chars,
            haze,
            vignette,
            columns,
            rows,
        )
    else:
        _apply_postprocess_numpy(
            background,
            glyphs,
            alpha,
            chars,
            haze,
            vignette,
            columns,
            rows,
        )


def _compose_coverage_numpy(
    background_colors,
    background_alpha,
    grid_chars,
    grid_colors,
    grid_alpha,
    depth,
    colors,
    alphas,
    char_codes,
    parts,
    columns,
    rows,
    part_shade,
    part_detail,
    no_block_mask,
    rim_mask,
    rim_rgb,
):
    """Composite a coverage z-buffer through the shared material hierarchy."""


    visible = np.flatnonzero(depth > -1.0e29)
    if not len(visible):
        return 0
    xs = visible % columns
    ys = visible // columns
    visible_parts = parts[visible].astype(np.intp)
    base_mask = ~no_block_mask[visible_parts]
    base_indexes = visible[base_mask]
    if len(base_indexes):
        base_parts = parts[base_indexes].astype(np.intp)
        base_x = xs[base_mask]
        base_y = ys[base_mask]
        smooth_light = (
            np.sin(base_x * 0.045 + base_y * 0.13) * 0.050
            + np.sin(
                base_x * 0.017 - base_y * 0.055
            )
            * 0.030
        )
        fine_dither = (
            (base_x * 41)
            ^ (base_y * 73)
        ) & 7
        shade = (
            part_shade[base_parts]
            + smooth_light
            + (fine_dither - 3) * 0.002
        )
        source = colors[base_indexes]
        red = np.clip(
            (source & 255).astype(np.float32) * shade,
            0,
            255,
        ).astype(np.uint32)
        green = np.clip(
            ((source >> 8) & 255).astype(np.float32) * shade,
            0,
            255,
        ).astype(np.uint32)
        blue = np.clip(
            ((source >> 16) & 255).astype(np.float32) * shade,
            0,
            255,
        ).astype(np.uint32)
        background_colors[base_indexes] = (
            red | (green << 8) | (blue << 16)
        )
        background_alpha[base_indexes] = 255

    solid = (depth > -1.0e29).reshape(rows, columns)
    part_grid = parts.reshape(rows, columns)
    boundary = np.zeros_like(solid)
    boundary[1:, :] |= ~solid[:-1, :] | (part_grid[1:, :] != part_grid[:-1, :])
    boundary[:-1, :] |= ~solid[1:, :] | (part_grid[:-1, :] != part_grid[1:, :])
    boundary[:, 1:] |= ~solid[:, :-1] | (part_grid[:, 1:] != part_grid[:, :-1])
    boundary[:, :-1] |= ~solid[:, 1:] | (part_grid[:, :-1] != part_grid[:, 1:])
    boundary[0, :] |= solid[0, :]
    boundary[-1, :] |= solid[-1, :]
    boundary[:, 0] |= solid[:, 0]
    boundary[:, -1] |= solid[:, -1]
    rim = np.flatnonzero((rim_mask[part_grid] & boundary).ravel())
    if len(rim):
        rim_colors = background_colors[rim]
        rim_scale = rim_rgb[parts[rim].astype(np.intp)]
        rim_red = np.minimum(
            255,
            (
                (rim_colors & 255).astype(np.float32)
                * rim_scale[:, 0]
                + 6
            ).astype(np.uint32),
        )
        rim_green = np.minimum(
            255,
            (
                ((rim_colors >> 8) & 255).astype(np.float32)
                * rim_scale[:, 1]
                + 6
            ).astype(np.uint32),
        )
        rim_blue = np.minimum(
            255,
            (
                ((rim_colors >> 16) & 255).astype(np.float32)
                * rim_scale[:, 2]
                + 6
            ).astype(np.uint32),
        )
        background_colors[rim] = (
            rim_red | (rim_green << 8) | (rim_blue << 16)
        )

    detail_hash = (
        (xs * 73856093) ^ (ys * 19349663)
    ) & 255
    detail_indexes = visible[
        detail_hash < (part_detail[visible_parts] * 255.0)
    ]
    if len(detail_indexes):
        grid_chars[detail_indexes] = char_codes[detail_indexes].astype("<u2")
        grid_colors[detail_indexes] = colors[detail_indexes]
        grid_alpha[detail_indexes] = alphas[detail_indexes]
    # 1-pass pure read-only interior pinhole sealing for solid bodies (L+R or T+B enclosed)
    for y in range(1, rows - 1):
        row_off = y * columns
        for x in range(1, columns - 1):
            idx = row_off + x
            if depth[idx] > -1.0e29:
                continue
            l_i, r_i = idx - 1, idx + 1
            u_i, d_i = idx - columns, idx + columns
            lr_solid = (
                depth[l_i] > -1.0e29 and depth[r_i] > -1.0e29
                and not no_block_mask[int(parts[l_i])]
                and not no_block_mask[int(parts[r_i])]
            )
            ud_solid = (
                depth[u_i] > -1.0e29 and depth[d_i] > -1.0e29
                and not no_block_mask[int(parts[u_i])]
                and not no_block_mask[int(parts[d_i])]
            )
            if lr_solid or ud_solid:
                src = l_i if lr_solid else u_i
                background_colors[idx] = background_colors[src]
                background_alpha[idx] = 255
    return int(len(visible))


def _compose_coverage_kernel(
    background_colors,
    background_alpha,
    grid_chars,
    grid_colors,
    grid_alpha,
    depth,
    colors,
    alphas,
    char_codes,
    parts,
    columns,
    rows,
    part_shade,
    part_detail,
    no_block_mask,
    rim_mask,
    rim_rgb,
):
    size = columns * rows


    visible_count = 0
    for index in range(size):
        if depth[index] <= -1.0e29:
            continue
        visible_count += 1
        part = int(parts[index])
        if no_block_mask[part]:
            continue
        x = index % columns
        y = index // columns
        smooth_light = (
            np.sin(x * 0.045 + y * 0.13) * 0.050
            + np.sin(x * 0.017 - y * 0.055) * 0.030
        )
        fine_dither = ((x * 41) ^ (y * 73)) & 7
        shade = np.float32(
            part_shade[part]
            + smooth_light
            + (fine_dither - 3) * 0.002
        )
        source = colors[index]
        red = min(255, max(0, int(np.float32(source & 255) * shade)))
        green = min(
            255,
            max(0, int(np.float32((source >> 8) & 255) * shade)),
        )
        blue = min(
            255,
            max(0, int(np.float32((source >> 16) & 255) * shade)),
        )
        background_colors[index] = np.uint32(
            red | (green << 8) | (blue << 16)
        )
        background_alpha[index] = 255

    for y in range(rows):
        for x in range(columns):
            index = y * columns + x
            part = int(parts[index])
            if not rim_mask[part]:
                continue
            boundary = False
            if y:
                neighbor = index - columns
                boundary = (
                    depth[neighbor] <= -1.0e29
                    or int(parts[neighbor]) != part
                )
            if not boundary and y + 1 < rows:
                neighbor = index + columns
                boundary = (
                    depth[neighbor] <= -1.0e29
                    or int(parts[neighbor]) != part
                )
            if not boundary and x:
                neighbor = index - 1
                boundary = (
                    depth[neighbor] <= -1.0e29
                    or int(parts[neighbor]) != part
                )
            if not boundary and x + 1 < columns:
                neighbor = index + 1
                boundary = (
                    depth[neighbor] <= -1.0e29
                    or int(parts[neighbor]) != part
                )
            solid = depth[index] > -1.0e29
            if not boundary and solid:
                boundary = x == 0 or y == 0 or x + 1 == columns or y + 1 == rows
            if not boundary:
                continue
            rim_color = background_colors[index]
            scale = rim_rgb[part]
            red = int(np.float32(rim_color & 255) * scale[0] + 6)
            green = int(
                np.float32((rim_color >> 8) & 255) * scale[1] + 6
            )
            blue = int(
                np.float32((rim_color >> 16) & 255) * scale[2] + 6
            )
            background_colors[index] = np.uint32(
                min(255, red)
                | (min(255, green) << 8)
                | (min(255, blue) << 16)
            )

    for index in range(size):
        if depth[index] <= -1.0e29:
            continue
        x = index % columns
        y = index // columns
        part = int(parts[index])
        detail_hash = (
            (x * 73856093) ^ (y * 19349663)
        ) & 255
        if detail_hash < np.float32(part_detail[part] * 255.0):
            grid_chars[index] = np.uint16(char_codes[index])
            grid_colors[index] = colors[index]
            grid_alpha[index] = alphas[index]
    # 1-pass pure read-only interior pinhole sealing for solid bodies (L+R or T+B enclosed)
    for y in range(1, rows - 1):
        row_off = y * columns
        for x in range(1, columns - 1):
            idx = row_off + x
            if depth[idx] > -1.0e29:
                continue
            l_i, r_i = idx - 1, idx + 1
            u_i, d_i = idx - columns, idx + columns
            lr_solid = (
                depth[l_i] > -1.0e29 and depth[r_i] > -1.0e29
                and not no_block_mask[int(parts[l_i])]
                and not no_block_mask[int(parts[r_i])]
            )
            ud_solid = (
                depth[u_i] > -1.0e29 and depth[d_i] > -1.0e29
                and not no_block_mask[int(parts[u_i])]
                and not no_block_mask[int(parts[d_i])]
            )
            if lr_solid or ud_solid:
                src = l_i if lr_solid else u_i
                background_colors[idx] = background_colors[src]
                background_alpha[idx] = 255
    return visible_count


_COMPOSE_COVERAGE_COMPILED = njit is not None
if _COMPOSE_COVERAGE_COMPILED:
    _compose_coverage_kernel = njit(
        cache=True,
        nogil=True,
    )(_compose_coverage_kernel)


def compose_coverage(
    background_colors,
    background_alpha,
    grid_chars,
    grid_colors,
    grid_alpha,
    depth,
    colors,
    alphas,
    char_codes,
    parts,
    columns,
    rows,
    part_shade,
    part_detail,
    no_block_mask,
    rim_mask,
    rim_rgb,
):
    """Composite a coverage z-buffer through the shared material hierarchy."""
    arguments = (
        background_colors,
        background_alpha,
        grid_chars,
        grid_colors,
        grid_alpha,
        depth,
        colors,
        alphas,
        char_codes,
        parts,
        columns,
        rows,
        part_shade,
        part_detail,
        no_block_mask,
        rim_mask,
        rim_rgb,
    )
    if _COMPOSE_COVERAGE_COMPILED:
        return int(_compose_coverage_kernel(*arguments))
    return _compose_coverage_numpy(*arguments)
