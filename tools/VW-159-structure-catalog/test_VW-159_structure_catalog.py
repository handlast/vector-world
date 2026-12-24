"""Standalone verification suite for VW-159 urban parametric structure catalog.

Reuses engine/vector_structure_shapes.py and engine/voxel_scale_tiers.py directly
without modifying any production files. All timings are reported in milliseconds (ms).
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
ENGINE_DIR = ROOT / "engine"
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

from vector_structure_shapes import MAX_BOX_CELLS, compile_shape  # noqa: E402
from voxel_scale_tiers import ENV_MAX_SCALE, encode_env_scale_byte, quantize_to_tier  # noqa: E402

HERE = Path(__file__).resolve().parent
SCHEMA_PATH = HERE / "VW-159-schema.json"
SAMPLE_PATH = HERE / "VW-159-catalog-sample.json"

REQUIRED_CATEGORIES = {
    "wall_beam_column",
    "window_and_frame",
    "door",
    "cornice",
    "balcony",
    "floor_slab",
    "stair",
    "storefront_fixture",
}

FORBIDDEN_STYLE_KEYS = {
    "color",
    "hex",
    "rgb",
    "palette",
    "style",
    "theme",
    "texture",
    "albedo",
    "roughness",
    "emissive",
    "neon",
    "preset_style",
}


def _collect_keys(obj):
    keys = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            keys.add(str(k).lower())
            keys |= _collect_keys(v)
    elif isinstance(obj, list):
        for item in obj:
            keys |= _collect_keys(item)
    return keys


def _vec1_decoded_m(size_m: float) -> tuple[int, float, float]:
    byte_val = encode_env_scale_byte(size_m)
    decoded = byte_val * ENV_MAX_SCALE / 255.0
    return byte_val, decoded, decoded - size_m


def _compile_component_metrics(comp: dict) -> dict:
    spec = comp["shape_spec"]
    t0 = time.perf_counter()
    kwargs = {}
    for key in ("origin", "turns", "mirror", "wall", "door"):
        if key in spec:
            value = spec[key]
            kwargs[key] = tuple(value) if isinstance(value, list) else value
    shape = compile_shape(spec["kind"], tuple(spec["size_cells"]), **kwargs)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    cell_m = float(spec["cell_size_m"])
    lo, hi = shape.physical_bounds(cell_m)
    actual_m = tuple(round(hi[i] - lo[i], 6) for i in range(3))
    target_m = tuple(float(v) for v in comp["target_size_m"])
    err_m = tuple(round(actual_m[i] - target_m[i], 6) for i in range(3))
    byte_val, decoded_cell, cell_byte_err = _vec1_decoded_m(cell_m)
    tier_m = quantize_to_tier(cell_m)
    # Centre spacing remains the authored cell grid; byte quantization only
    # changes cube side length. Nonzero deltas create overhang/gaps/overlap.
    wire_outer=tuple(round(v+cell_byte_err,6) for v in actual_m)
    exact=abs(cell_byte_err)<=1e-6 and all(abs(e)<=1e-6 for e in err_m)
    if "opening_clear_m" in comp:
        assert spec["kind"]=="frame"
        w,h,_=spec["size_cells"]; wall=spec.get("wall",1)
        local_wh=((w-2*wall)*cell_m,(h-wall*(1 if spec.get("door",False) else 2))*cell_m)
        assert all(abs(v-u)<=1e-6 for u,v in zip(comp["opening_clear_m"],local_wh))
        wire_clear=(round(local_wh[0]-cell_byte_err,6),round(local_wh[1]-cell_byte_err*(.5 if spec.get("door",False) else 1),6)) # door measured from authored threshold plane
    else:wire_clear=None
    return {
        "id": comp["id"],
        "occupied_cells": len(shape.cells),
        "actual_m": actual_m,
        "target_m": target_m,
        "lattice_err_m": err_m,
        "vec1_byte": byte_val,
        "vec1_decoded_m": round(decoded_cell, 6),
        "vec1_err_m": round(cell_byte_err, 6),
        "nearest_tier_m": tier_m,
        "compile_ms": round(elapsed_ms, 4),
        "wire_outer_m":wire_outer,
        "wire_clear_m":wire_clear,
        "wire_gap_or_overlap_m":round(cell_byte_err,6),
        "classification":"OFFLINE_EXACT" if exact else "WAIT_INPUT_GEOMETRY",
    }


class TestVW159StructureCatalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        cls.catalog = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))

    def test_schema_validation(self):
        import jsonschema
        validator = jsonschema.Draft202012Validator(self.schema)
        errors = list(validator.iter_errors(self.catalog))
        self.assertEqual(errors, [], f"Schema errors: {[e.message for e in errors]}")

    def test_style_free_contract(self):
        self.assertFalse(self.catalog["style_bound"])
        all_keys = _collect_keys(self.catalog)
        leaked = sorted(all_keys & FORBIDDEN_STYLE_KEYS)
        self.assertEqual(leaked, [], f"Forbidden style keys found: {leaked}")

    def test_all_eight_categories_covered_and_unique_ids(self):
        comps = self.catalog["components"]
        ids = [c["id"] for c in comps]
        self.assertEqual(len(ids), len(set(ids)), "Duplicate component IDs")
        present = {c["category"] for c in comps}
        self.assertEqual(REQUIRED_CATEGORIES - present, set())

    def test_compile_all_lattice_components_and_quantization(self):
        compiled = []
        for comp in self.catalog["components"]:
            if comp["geometry_mode"] != "vector_structure_shape":
                continue
            m = _compile_component_metrics(comp)
            self.assertGreater(m["occupied_cells"], 0)
            self.assertLessEqual(m["occupied_cells"], MAX_BOX_CELLS)
            self.assertEqual(comp["runtime_status"],m["classification"])
            compiled.append(m)
        self.assertEqual(len(compiled),13)
        self.assertEqual(sum(m["classification"]=="OFFLINE_EXACT" for m in compiled),7)
        by_id = {m["id"]: m for m in compiled}
        # Thin glazing must explicitly show inflation error rather than claiming exact thickness.
        glazing = by_id["opening.window_glazing.panel_1p2x0p9m"]
        self.assertAlmostEqual(glazing["lattice_err_m"][2], 0.26, places=4)
        # Canonical lintel-door contact check from docs/VECTOR_STRUCTURE_SHAPES.md.
        door = compile_shape("frame", (6, 8, 1), door=True)
        lintel = compile_shape("beam", (6, 1, 1), origin=(0, 8, 0))
        self.assertEqual(len(door.contact_faces(lintel)), 6)

    def test_actual_quantization_negative_and_rotated_shape(self):
        q=next(c for c in self.catalog["components"] if c["id"]=="struct.beam.lintel_1p8m")
        m=_compile_component_metrics(q)
        self.assertEqual(m["classification"],"WAIT_INPUT_GEOMETRY")
        self.assertAlmostEqual(m["wire_gap_or_overlap_m"],.005882,places=6)
        r={"id":"rotation_probe","shape_spec":{"kind":"panel","size_cells":[2,1,3],
             "cell_size_m":.4,"origin":[-7,0,1],"turns":[0,1,0]},"target_size_m":[1.2,.4,.8]}
        self.assertEqual(_compile_component_metrics(r)["classification"],"OFFLINE_EXACT")

    def test_negative_rejection_and_wait_input_entries(self):
        statuses = {c["id"]: c["runtime_status"] for c in self.catalog["components"]}
        self.assertEqual(
            statuses["reject.polygon.chamfered_corner_wall"],
            "REJECTED_BY_RUNTIME_CONTRACT",
        )
        self.assertEqual(
            statuses["circ.stair_flight.stepped_approach"],
            "WAIT_INPUT_ROOM_REGISTRY",
        )
        # Verify engine actually rejects invalid cubic beam or overlapping shapes.
        with self.assertRaises(ValueError):
            compile_shape("beam", (2, 2, 2))
        a = compile_shape("panel", (2, 1, 2))
        b = compile_shape("panel", (2, 1, 2), origin=(0, 0, 0))
        with self.assertRaises(ValueError):
            a.contact_faces(b)


def _print_report():
    catalog = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
    t_all = time.perf_counter()
    print("=== VW-159 Compilation & Quantization Report ===")
    for comp in catalog["components"]:
        if comp["geometry_mode"] == "vector_structure_shape":
            m = _compile_component_metrics(comp)
            print(
                f"{m['classification']}  {m['id']}: cells={m['occupied_cells']} "
                f"target={m['target_m']} actual={m['actual_m']} err={m['lattice_err_m']} "
                f"vec1_byte={m['vec1_byte']}({m['vec1_decoded_m']}m,err={m['vec1_err_m']}m) "
                f"wire_outer={m['wire_outer_m']} wire_clear={m['wire_clear_m']} tier={m['nearest_tier_m']}m {m['compile_ms']} ms"
            )
        else:
            print(f"SKIP {comp['id']}: mode={comp['geometry_mode']} status={comp['runtime_status']}")
    print(f"Total report time: {(time.perf_counter() - t_all) * 1000.0:.4f} ms")


if __name__ == "__main__":
    if "--report" in sys.argv:
        sys.argv.remove("--report")
        _print_report()
    unittest.main(verbosity=2)
