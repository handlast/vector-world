"""Compile semantic part diagrams into three-level glyph-field assets.

The LLM authors anatomy and relationships, not individual characters.  This
module turns normalized part masks into contours, normals, depth, bones and
machine-readable semantics with the same deterministic compiler for every
species.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

import glyph_coverage
import glyph_vectors as gv
import semantic_composition


ASSET_FORMAT = "semantic-glyph-asset/1"
LODS = {
    "near": (120, 38),
    "mid": (60, 19),
    "far": (30, 10),
}
SPINE_BONES = 6


@dataclass(frozen=True)
class PartSpec:
    identifier: str
    role: str
    material: str
    color: str
    parent: str | None = None
    interior: tuple[str, ...] = ("≈", "≋", "~", "·", ":")
    edge: tuple[str, ...] = ("/", "\\", "-", "·", ":", "+")
    glyph: str | None = None
    alpha: int = 255
    depth: float = 1.4
    overlay: bool = False


@dataclass(frozen=True)
class SemanticAsset:
    species: str
    lod: str
    entity: gv.VectorEntity
    document: dict


def _pixel(point, width, height):
    x, y = point
    return ((x + 1.0) * 0.5 * (width - 1),
            (1.0 - y) * 0.5 * (height - 1))


def _bezier(points, amount=32):
    p0, p1, p2, p3 = points
    result = []
    for index in range(amount + 1):
        t = index / amount
        keep = 1.0 - t
        result.append((
            keep ** 3 * p0[0] + 3 * keep * keep * t * p1[0]
            + 3 * keep * t * t * p2[0] + t ** 3 * p3[0],
            keep ** 3 * p0[1] + 3 * keep * keep * t * p1[1]
            + 3 * keep * t * t * p2[1] + t ** 3 * p3[1],
        ))
    return result


class PartPainter:
    def __init__(self, canvas, spec):
        self.canvas = canvas
        self.spec = spec
        self.image = Image.new("1", (canvas.high_width, canvas.high_height), 0)
        self.draw = ImageDraw.Draw(self.image)

    def _line(self, points, width):
        pixels = [_pixel(point, self.canvas.high_width, self.canvas.high_height)
                  for point in points]
        self.draw.line(
            pixels,
            fill=1,
            width=max(1, round(width * self.canvas.high_height * 0.5)),
            joint="curve",
        )
        return self

    def ellipse(self, cx, cy, rx, ry):
        left, top = _pixel((cx - rx, cy + ry), self.canvas.high_width,
                           self.canvas.high_height)
        right, bottom = _pixel((cx + rx, cy - ry), self.canvas.high_width,
                               self.canvas.high_height)
        self.draw.ellipse((left, top, right, bottom), fill=1)
        return self

    def polygon(self, points):
        pixels = [_pixel(point, self.canvas.high_width, self.canvas.high_height)
                  for point in points]
        self.draw.polygon(pixels, fill=1)
        return self

    def line(self, points, width=0.018):
        return self._line(points, width)

    def curve(self, control_points, width=0.018, amount=32):
        return self._line(_bezier(control_points, amount), width)

    def rays(self, center, start_radius, end_radius, angles, width=0.012):
        for angle in angles:
            self.line((
                (center[0] + start_radius * math.cos(angle),
                 center[1] + start_radius * math.sin(angle)),
                (center[0] + end_radius * math.cos(angle),
                 center[1] + end_radius * math.sin(angle)),
            ), width)
        return self


class SemanticCanvas:
    def __init__(self, width, height, supersample=4):
        if width < 12 or height < 6 or supersample < 2:
            raise ValueError("语义画布至少为 12×6，超采样至少为 2")
        self.width = width
        self.height = height
        self.supersample = supersample
        self.high_width = width * supersample
        self.high_height = height * supersample
        self.parts = []

    def part(self, identifier, role, material, color, *, parent=None,
             interior=None, edge=None, glyph=None, alpha=255, depth=1.4,
             overlay=False):
        if any(item.spec.identifier == identifier for item in self.parts):
            raise ValueError(f"重复部件 ID: {identifier}")
        spec = PartSpec(
            identifier,
            role,
            material,
            color,
            parent,
            tuple(interior or ("≈", "≋", "~", "·", ":")),
            tuple(edge or ("/", "\\", "-", "·", ":", "+")),
            glyph,
            alpha,
            depth,
            overlay,
        )
        painter = PartPainter(self, spec)
        self.parts.append(painter)
        return painter

    def _owner(self):
        owner = np.full((self.high_height, self.high_width), -1, dtype=np.int16)
        for index, painter in enumerate(self.parts):
            mask = np.asarray(painter.image, dtype=bool)
            owner[mask] = index
        return owner

    def compile(self, *, species, lod, identity, document_extra=None):
        owner = self._owner()
        occupied = owner >= 0
        if not occupied.any():
            raise ValueError(f"{species}/{lod} 没有任何几何")
        inside = ndimage.distance_transform_edt(occupied)
        outside = ndimage.distance_transform_edt(~occupied)
        signed = inside - outside
        gradient_y, gradient_x = np.gradient(signed)
        palette = {}
        glyphs = []
        bounds = {}
        step = self.supersample
        bones = _spine_bones(self.width)
        bone_by_x = _nearest_spine(self.width)

        for part_index, painter in enumerate(self.parts):
            mask = np.asarray(painter.image, dtype=bool)
            ys, xs = np.nonzero(mask)
            if not len(xs):
                continue
            bounds[painter.spec.identifier] = {
                "min": [round(float(xs.min() / max(1, mask.shape[1] - 1) * 2 - 1), 4),
                        round(float(1 - ys.max() / max(1, mask.shape[0] - 1) * 2), 4)],
                "max": [round(float(xs.max() / max(1, mask.shape[1] - 1) * 2 - 1), 4),
                        round(float(1 - ys.min() / max(1, mask.shape[0] - 1) * 2), 4)],
            }

        for row in range(self.height):
            top = row * step
            bottom = top + step
            for column in range(self.width):
                left = column * step
                right = left + step
                block = owner[top:bottom, left:right]
                if not (block >= 0).any():
                    continue
                counts = np.bincount(block[block >= 0].ravel(),
                                     minlength=len(self.parts))
                overlays = [index for index in np.flatnonzero(counts)
                            if self.parts[index].spec.overlay]
                part_index = (
                    max(overlays) if overlays else int(counts.argmax())
                )
                painter = self.parts[part_index]
                part = painter.spec
                local = block == part_index
                coverage_cells = int(local.sum())
                if coverage_cells == 0:
                    continue
                edge = coverage_cells < step * step or any(
                    (
                        0 <= row + dy < self.height
                        and 0 <= column + dx < self.width
                        and owner[(row + dy) * step:(row + dy + 1) * step,
                                  (column + dx) * step:(column + dx + 1) * step].min() < 0
                    )
                    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))
                )
                target = int("".join("1" if value else "0"
                                     for value in local.ravel()), 2)
                if part.glyph:
                    char = part.glyph
                elif edge:
                    char = glyph_coverage.best_glyph(
                        target, candidates=part.edge,
                    )
                else:
                    texture = (
                        column * 7 + row * 13
                        + round((gradient_x[top:bottom, left:right].mean()) * 9)
                    )
                    char = part.interior[texture % len(part.interior)]
                center_y = top + step // 2
                center_x = left + step // 2
                nx = -float(gradient_x[center_y, center_x])
                ny = -float(gradient_y[center_y, center_x])
                length = math.hypot(nx, ny, 0.24) or 1.0
                normal = (nx / length, ny / length, 0.24 / length)
                inner = float(inside[top:bottom, left:right].max()) / step
                thickness = min(part.depth, 0.35 + inner * part.depth / 3.2)
                x = column + 0.5 - self.width / 2
                y = (self.height / 2 - row - 0.5) * 2.1
                bone = bone_by_x[column]
                weight = ((bone, 1.0),)
                light = max(0.58, min(1.18, 0.82 + normal[1] * 0.22 + normal[2] * 0.20))
                color = palette.setdefault(
                    (part.color, round(light, 2)),
                    _shaded(part.color, light),
                )
                glyphs.append(gv.GlyphVector(
                    (x, y, thickness), normal, char, color, part.alpha, weight,
                    part.identifier,
                ))
                glyphs.append(gv.GlyphVector(
                    (x, y, -thickness * 0.70),
                    (-normal[0], -normal[1], -normal[2]),
                    char, _shaded(part.color, 0.58), max(96, round(part.alpha * 0.70)),
                    weight, part.identifier,
                ))
                if edge:
                    side_char = "|" if abs(nx) >= abs(ny) else "─"
                    glyphs.append(gv.GlyphVector(
                        (x, y, 0.0),
                        gv._normalize((nx or 0.01, ny or 0.01, 0.10)),
                        side_char, _shaded(part.color, 0.74),
                        max(90, part.alpha - 25), weight, part.identifier,
                    ))

        document = {
            "format": ASSET_FORMAT,
            "id": f"{species}-{lod}",
            "species": species,
            "lod": lod,
            "canvas": {"width": self.width, "height": self.height,
                       "cell_aspect": 2.1, "supersample": self.supersample},
            "identity": list(identity),
            "parts": [
                {
                    "id": painter.spec.identifier,
                    "role": painter.spec.role,
                    "parent": painter.spec.parent,
                    "material": painter.spec.material,
                    "color": painter.spec.color,
                    "alpha": painter.spec.alpha,
                    "bounds_normalized": bounds.get(painter.spec.identifier),
                }
                for painter in self.parts
                if painter.spec.identifier in bounds
            ],
            "composition": document_extra or {},
            "semantics": {
                "glyph_part": "Every glyph.part equals a declared part id.",
                "normals": "Local outward normals generated from silhouette distance.",
                "depth": "Interior distance supplies front thickness; back surface is explicit.",
                "lod": "The same normalized part graph is compiled at the requested scale.",
            },
        }
        document["semantic_graph"] = semantic_composition.describe(
            gv.VectorEntity(
                identifier=f"semantic-{species}-{lod}",
                name=f"{species} {lod}",
                kind=f"animal/{species}",
                material="semantic multi-material character surface",
                glyphs=tuple(glyphs),
                bones=bones,
                description="; ".join(identity),
                splat_radius=1,
                geometry_source=f"engine/semantic_engine.py:{species}",
            ),
            category="animal",
            behavior="swim",
            collision="ellipse",
            parts=document["parts"],
            identity=identity,
        )
        entity = gv.VectorEntity(
            identifier=f"semantic-{species}-{lod}",
            name=f"{species} {lod}",
            kind=f"animal/{species}",
            material="semantic multi-material character surface",
            glyphs=tuple(glyphs),
            bones=bones,
            description="; ".join(identity),
            splat_radius=1,
            geometry_source=f"engine/semantic_engine.py:{species}",
        )
        gv._validate_entity(entity)
        return SemanticAsset(species, lod, entity, document)


def _spine_bones(width):
    left = -width / 2
    step = (width - 1) / (SPINE_BONES - 1)
    return tuple(
        gv.Bone(
            f"spine-{index}",
            None if index == 0 else f"spine-{index - 1}",
            (left + step * index, 0.0, 0.0),
        )
        for index in range(SPINE_BONES)
    )


def _nearest_spine(width):
    result = []
    for column in range(width):
        ratio = column / max(1, width - 1)
        result.append(f"spine-{round(ratio * (SPINE_BONES - 1))}")
    return result


def _shaded(color, factor):
    rgb = gv._hex_rgb(color)
    return gv._rgb_hex(tuple(max(0, min(255, value * factor)) for value in rgb))


def _draw_tail(canvas, *, color, upper=.38, lower=.32):
    canvas.part(
        "tail-fin", "fin", "membrane and fin rays", color,
        parent="body", interior=("/", "\\", "~", "="),
        edge=("/", "\\", "·", "-"), alpha=220,
    ).polygon(((-.67, 0), (-1.0, upper), (-.91, .08),
               (-1.0, -lower), (-.69, -.09)))


def _draw_shark(canvas):
    _draw_tail(canvas, color="#517c8c")
    canvas.part(
        "dorsal-fin", "fin", "cartilage and skin", "#6a96a1",
        parent="body", interior=("/", "\\", "·"),
        edge=("/", "\\", "·"), alpha=225,
    ).polygon(((-.18, .23), (.01, .76), (.24, .22)))
    canvas.part(
        "pectoral-fin", "fin", "cartilage and skin", "#436f80",
        parent="body", interior=("/", "\\", "·"),
        edge=("/", "\\", "·"), alpha=220,
    ).polygon(((.03, -.17), (.30, -.59), (-.10, -.20)))
    body = canvas.part(
        "body", "body", "rough shark skin", "#315d68",
        interior=("≈", "≋", "~", "·", ":"), edge=("/", "\\", "-", "·"),
    )
    body.ellipse(0, 0, .73, .27)
    canvas.part(
        "head", "head", "rough shark skin", "#3d6b75",
        parent="body", interior=("≈", "≋", "·", ":"),
        edge=("/", "\\", "-"),
    ).polygon(((.33, .20), (.92, .08), (.80, -.13), (.42, -.18)))
    canvas.part(
        "gill", "marking", "gill slits", "#8bcdd0",
        parent="head", interior=("|",), edge=("|",), glyph="|", alpha=190,
        overlay=True,
    ).line(((.31, .14), (.29, -.11)), .012).line(
        ((.36, .15), (.34, -.13)), .012,
    )
    canvas.part(
        "eye", "sensor", "glossy eye", "#ffd66c",
        parent="head", glyph="◉", alpha=255, overlay=True,
    ).ellipse(.74, .085, .035, .065)
    return ["torpedo body", "high triangular dorsal fin", "crescent tail",
            "side-set eye"]


def _draw_anglerfish(canvas):
    _draw_tail(canvas, color="#7f4d49", upper=.31, lower=.29)
    canvas.part(
        "dorsal-fin", "fin", "soft fin", "#a56b5e",
        parent="body", interior=("/", "\\", "~"), edge=("/", "\\", "·"),
    ).polygon(((-.25, .29), (-.10, .58), (.15, .30)))
    canvas.part(
        "pectoral-fin", "fin", "soft fin", "#8b5651",
        parent="body", interior=("\\", "/", "·"), edge=("\\", "/", "·"),
    ).polygon(((-.15, -.25), (.10, -.58), (.20, -.24)))
    canvas.part(
        "body", "body", "warty deep-sea skin", "#7f3e3f",
        interior=("≈", "~", "·", ":"), edge=("/", "\\", "·", "-"),
    ).ellipse(-.12, 0, .56, .38)
    canvas.part(
        "head", "head", "warty deep-sea skin", "#944a45",
        parent="body", interior=("≈", "~", "·", ":"),
        edge=("/", "\\", "·", "-"),
    ).ellipse(.43, -.02, .38, .30)
    canvas.part(
        "jaw", "mouth", "pale jaw interior", "#d2b28f",
        parent="head", interior=("-", "·"), edge=("-", "/", "\\"),
        alpha=235, overlay=True,
    ).polygon(((.22, -.16), (.83, -.22), (.72, -.42), (.16, -.27)))
    teeth = canvas.part(
        "teeth", "protection", "translucent teeth", "#f1ead8",
        parent="jaw", glyph="v", alpha=245, overlay=True,
    )
    for x in (.28, .37, .46, .55, .64, .73):
        teeth.line(((x, -.18), (x + .035, -.26)), .015)
    canvas.part(
        "lure-stalk", "appendage", "bioluminescent lure stalk", "#9ca79b",
        parent="head", interior=("|", "/"), edge=("|", "/"), glyph="|",
        alpha=220,
    ).curve(((-.08, .31), (.05, .62), (.30, .91), (.56, .76)), .014)
    canvas.part(
        "lure-bulb", "light", "bioluminescent organ", "#e7e58a",
        parent="lure-stalk", glyph="✦", alpha=255, overlay=True,
    ).ellipse(.57, .75, .07, .075)
    canvas.part(
        "eye", "sensor", "glossy eye", "#f5d45f",
        parent="head", glyph="●", alpha=255, overlay=True,
    ).ellipse(.48, .16, .035, .07)
    return ["round angler body", "oversized lower jaw and teeth",
            "dorsal bioluminescent lure", "rear-set eye"]


def _draw_lionfish(canvas):
    _draw_tail(canvas, color="#a64a37", upper=.30, lower=.28)
    spines = canvas.part(
        "venom-spines", "protection", "venomous fin rays", "#d87455",
        parent="body", interior=("/", "\\", "|", "^"),
        edge=("/", "\\", "|", "^"), glyph="^", alpha=235,
    )
    for row, count in ((-1, 13), (1, 12)):
        for index in range(count):
            x = -.49 + index * .11
            spines.line(((x, row * .18), (x + row * .15, row * .88)), .010)
    fan = canvas.part(
        "pectoral-fan", "fin", "translucent fan fin", "#e39455",
        parent="body", interior=("/", "\\", "~", "·"),
        edge=("/", "\\", "·"), alpha=175,
    )
    for angle in np.linspace(-2.2, 2.2, 12):
        fan.line(((0.18, -.02),
                  (.18 + .72 * math.cos(angle),
                   .04 + .64 * math.sin(angle))), .009)
    canvas.part(
        "body", "body", "striped lionfish skin", "#a73f32",
        interior=("≈", "≋", "~", "·"), edge=("/", "\\", "·", "-"),
    ).ellipse(-.08, 0, .64, .29)
    canvas.part(
        "head", "head", "striped lionfish skin", "#ba4b39",
        parent="body", interior=("≈", "~", "·", ":"),
        edge=("/", "\\", "·", "-"),
    ).ellipse(.52, .01, .28, .22)
    bands = canvas.part(
        "body-bands", "marking", "pale warning bands", "#e4c7a0",
        parent="body", glyph="≡", alpha=200, overlay=True,
    )
    for x in (-.43, -.20, .05, .30):
        bands.line(((x, .24), (x, -.23)), .012)
    canvas.part(
        "eye", "sensor", "glossy eye", "#f0e065",
        parent="head", glyph="◉", alpha=255, overlay=True,
    ).ellipse(.67, .08, .035, .065)
    return ["deep striped body", "many long venomous radial spines",
            "large translucent pectoral fan", "forward eye"]


def _draw_puffer(canvas):
    _draw_tail(canvas, color="#8e7440", upper=.20, lower=.20)
    spike = canvas.part(
        "spikes", "protection", "keratin spines", "#d49a61",
        parent="body", glyph="^", alpha=235,
    )
    for index in range(22):
        angle = math.tau * index / 22
        spike.line(((0.58 * math.cos(angle), 0.56 * math.sin(angle)),
                    (0.86 * math.cos(angle), 0.82 * math.sin(angle))), .014)
    canvas.part(
        "dorsal-fin", "fin", "soft fin", "#b18b52",
        parent="body", interior=("/", "\\", "·"), edge=("/", "\\", "·"),
    ).polygon(((-.25, .36), (-.06, .62), (.10, .34)))
    canvas.part(
        "body", "body", "inflated puffer skin", "#8e7440",
        interior=("≈", "≋", "~", "·"), edge=("/", "\\", "·", "-"),
    ).ellipse(-.08, 0, .55, .55)
    canvas.part(
        "head", "head", "inflated puffer skin", "#a6874e",
        parent="body", interior=("≈", "~", "·", ":"),
        edge=("/", "\\", "·", "-"),
    ).ellipse(.35, -.01, .28, .34)
    canvas.part(
        "mouth", "mouth", "small beak", "#f0d8af",
        parent="head", glyph="o", alpha=245, overlay=True,
    ).ellipse(.56, -.04, .035, .045)
    canvas.part(
        "eye", "sensor", "glossy eye", "#ffe36a",
        parent="head", glyph="◉", alpha=255, overlay=True,
    ).ellipse(.46, .16, .045, .075)
    return ["round inflated body", "radial spikes", "small beak",
            "short tail and fins"]


def _draw_octopus(canvas):
    arm_colors = ("#b84f69", "#c45c73", "#a8425c", "#ca657c")
    for index in range(8):
        side = -1 if index < 4 else 1
        spread = .18 + (index % 4) * .18
        end = (side * (.40 + spread), -.92 + (index % 3) * .06)
        canvas.part(
            f"arm-{index}", "limb", "muscular tentacle", arm_colors[index % 4],
            parent="body", interior=("~", "≈", "·", ":"),
            edge=("/", "\\", "~", "·"), alpha=225,
        ).curve((
            (side * .12, -.16),
            (side * (.28 + spread * .20), -.38),
            (side * (.52 + spread), -.58),
            end,
        ), .024 + (index % 3) * .005)
    canvas.part(
        "body", "body", "chromatophore mantle", "#b84f69",
        interior=("≈", "≋", "~", "·", ":"), edge=("/", "\\", "·", "-"),
    ).ellipse(-.02, .25, .42, .39)
    canvas.part(
        "head", "head", "chromatophore head", "#c45c73",
        parent="body", interior=("≈", "~", "·", ":"),
        edge=("/", "\\", "·", "-"),
    ).ellipse(.04, -.04, .35, .27)
    canvas.part(
        "eye-left", "sensor", "glossy eye", "#f1cb61",
        parent="head", glyph="◎", alpha=255, overlay=True,
    ).ellipse(-.13, .06, .045, .075)
    canvas.part(
        "eye-right", "sensor", "glossy eye", "#f1cb61",
        parent="head", glyph="◎", alpha=255, overlay=True,
    ).ellipse(.19, .06, .045, .075)
    canvas.part(
        "siphon", "appendage", "respiratory siphon", "#d77b8e",
        parent="head", interior=(">", "-"), edge=(">", "-"), glyph=">",
        overlay=True,
    ).line(((.30, -.02), (.49, .04)), .018)
    return ["large mantle", "round head", "two eyes", "eight distinct arms"]


def _draw_oarfish(canvas):
    canvas.part(
        "tail-fin", "fin", "ribbon fin", "#b35b63",
        parent="body", interior=("/", "\\", "~"), edge=("/", "\\", "·"),
    ).polygon(((-.82, 0), (-1.0, .22), (-.95, 0), (-1.0, -.18)))
    canvas.part(
        "body", "body", "silvery ribbon skin", "#9fb2ba",
        interior=("≋", "≈", "~", "·"), edge=("/", "\\", "·", "-"),
    ).curve(((-.82, 0), (-.30, .06), (.45, -.02), (.78, .02)), .085, 48)
    canvas.part(
        "head", "head", "silvery head", "#b7c8cd",
        parent="body", interior=("≈", "~", "·"), edge=("/", "\\", "·", "-"),
    ).ellipse(.76, .04, .18, .17)
    crest = canvas.part(
        "dorsal-crest", "fin", "long dorsal crest", "#d26061",
        parent="body", interior=("/", "|", "·"), edge=("/", "|", "·"),
        glyph="|", alpha=220,
    )
    for x in np.linspace(-.72, .62, 15):
        crest.line(((x, .10), (x - .02, .43 + .06 * math.sin(x * 9))), .008)
    canvas.part(
        "pectoral-fin", "fin", "small pectoral fin", "#ce7772",
        parent="head", interior=("/", "\\", "·"), edge=("/", "\\", "·"),
    ).polygon(((.63, -.06), (.56, -.30), (.78, -.11)))
    canvas.part(
        "eye", "sensor", "glossy eye", "#ead568",
        parent="head", glyph="◦", alpha=255, overlay=True,
    ).ellipse(.82, .09, .025, .045)
    return ["very long ribbon body", "continuous red dorsal crest",
            "small head", "tiny eye near the front"]


BUILDERS = {
    "shark": _draw_shark,
    "anglerfish": _draw_anglerfish,
    "lionfish": _draw_lionfish,
    "puffer": _draw_puffer,
    "octopus": _draw_octopus,
    "oarfish": _draw_oarfish,
}

COMPOSITIONS = {
    "shark": {"locomotion": ["cruise", "turn"], "contacts": ["mouth", "body"]},
    "anglerfish": {"locomotion": ["drift", "lunge"], "contacts": ["jaw", "lure"]},
    "lionfish": {"locomotion": ["drift", "turn"], "contacts": ["spines", "mouth"]},
    "puffer": {"locomotion": ["drift", "inflate"], "contacts": ["spikes", "beak"]},
    "octopus": {"locomotion": ["crawl", "jet"], "contacts": ["arms"]},
    "oarfish": {"locomotion": ["undulate"], "contacts": ["body"]},
}


def build_species(species, lod):
    if species not in BUILDERS:
        raise ValueError(f"未知物种语义模型: {species}")
    if lod not in LODS:
        raise ValueError(f"未知 LOD: {lod}")
    width, height = LODS[lod]
    canvas = SemanticCanvas(width, height)
    identity = BUILDERS[species](canvas)
    return canvas.compile(
        species=species,
        lod=lod,
        identity=tuple(identity),
        document_extra={
            **COMPOSITIONS[species],
            "parts_are_anatomical": True,
            "character_positions_are_compiled_not_authored": True,
        },
    )


def build_pilot_models():
    return {
        lod: {
            species: build_species(species, lod)
            for species in BUILDERS
        }
        for lod in LODS
    }
