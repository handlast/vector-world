# REVISE Rework Batch `b12_feature_naming` Report (VW-486, VW-487, VW-488)

- **Status**: `OFFLINE_PREP_PASS` (all 3 tasks pass 100% offline tests & clean standalone patch apply checks; GPU/browser/editor/live gameplay are `WAIT_INPUT`)
- **Baseline commit**: `9b03fe4767bcee809bf2a7d79878bca23d84a215` (`handlast/vector-world`)
- **Baseline tree**: `0738805e6b949020a3b9575502c6ccff714609ed`
- **Source bundle SHA-256** (8 baseline generator files): `2f1341e4ac6e6bbb15a0a94b0d62c11138b11c6f1fd08bdb3ab033ec548a7bb0`
- **Environment**: `Linux 6.18.65 x86_64`, `Intel(R) Xeon(R) CPU @ 2.30GHz`, `Python 3.12.16`, `Node v22.23.5`
- **Prior `.patch` attachments**: NOT present in this environment; all 3 outputs are clean standalone replacement offline patches generated directly from baseline `9b03fe4767bcee809bf2a7d79878bca23d84a215`.
- **Isolation & hygiene**:
  - `existing_files_modified = 0` for all 3 patches.
  - Zero cross-imports between `tools/vw_feature_naming_486`, `tools/vw_feature_naming_487`, and `tools/vw_feature_naming_488`.
  - No edits to `/home/antigravity/handlast/vector-world`, `agent-briefs`, or any baseline files; no `git push` / `gh`.

## 1. Packaged Artifacts Summary

| Task | Patch File | Bytes | Patch SHA-256 | Candidate Tree | Files | Apply Check |
| --- | --- | ---: | --- | --- | ---: | --- |
| VW-486 | `VW-486.patch` | 97,372 | `32998c030219cc51a6fd1e7bbb2630ce0cc1cdef84688c51da08e69230d2edc7` | `e2c5851178319d319d9e1f543af27c21d549147e` | 7 | PASS (`applied_tree_match: true`) |
| VW-487 | `VW-487.patch` | 82,142 | `3463c32b0ac8a5a8525e00b0f7b0fe10c397ff59488c6eda68f1b7f2969d116c` | `cf97be19aff7cdbd4731698d5483e998bf41cd46` | 7 | PASS (`applied_tree_match: true`) |
| VW-488 | `VW-488.patch` | 88,279 | `71af1a6231cbdea9ae36c8b6bbeba47bbb09c28c3c4d20bbc3f9ba04f7b2aa02` | `578f06b912b033b936518ed7a354715b68dd8d79` | 9 | PASS (`applied_tree_match: true`) |

Manifests: `VW-486.manifest.json`, `VW-487.manifest.json`, `VW-488.manifest.json`.

## 2. Verification & Fixes Applied in This Resume

1. **VW-486** (`tools/vw_feature_naming_486/face_model.py`, `tests/test_vw_feature_naming_486.py`, `docs/research/VW-486-FEATURE-NAMING.md`):
   - Fixed float32 diagonal rounding false double-hits on `nw_01` seed 17 `roof` (`side:2`/`side:0`, where centroid/grid point sat `1.038e-6 m` from the baked diagonal) by switching coverage sampling from mixed area-scaled vs `1e-6 m` tolerance to uniform Euclidean signed-edge distance tolerance `diag_tol = 2e-5 m` (still catching sub-millimeter holes and overlaps).
   - Moved `ORPHAN_VERTICES` check after per-face topology checks so duplicated half-faces report `DUPLICATE_HALF_EDGE` (even with cloned vertices) and deleted faces report `MISSING_PARAMETRIC_FACE` directly; tightened assertions in `test_vw_feature_naming_486.py`.
   - CLI metrics: `positive_variant_checks = 60` (2 seeds × 5 representative members × 6 transforms), `samples_checked_total = 11,520`, `negative_cases = 34/34` rejected (`translate_100m`, `same_sem_color_swap`, `duplicate_half_delete_other_half`, `flipped_normal`, `deleted_face`, `material_seam_sem_swap`, `uv_shift`, `bad_index_oob`, `wrong_triangle_member`, `forged/missing` provenance, `writeback_authority_true`, `nan/inf/bool`, `subtle_5cm_geometry_shift`). Max errors: plane `≤ 8.970e-07 m`, normal `0.0`, albedo `≤ 1.398e-08`, UV `0.0`, centroid `≤ 1.035e-06 m`, area `≤ 2.983e-05 m²`, AABB `≤ 8.970e-07 m`.
   - Report JSON (`vw486_report.json`): 53,841 B, SHA-256 `2d5b1798c47a9c300ee90df74c7398a0d121c526cabcd4f0701b9dd7f3a042f5`, `wall_ms = 3260.444`, `cpu_ms = 2515.521`.

2. **VW-487** (`tools/vw_feature_naming_487/eye_bridge.py`, `tools/vw_feature_naming_487/contracts.py`, `docs/research/VW-487-FEATURE-NAMING.md`):
   - Fixed `eye_bridge.py` test harness to apply `Math.fround` to `instancePos` matching Three.js `Float32BufferAttribute` and `web/arena/typed_shape_eye.js` line 46 validation (`mismatch_invalid_count` went from bogus `4` to exact `1`).
   - Hardened `selector.plane_tol` type checking in `contracts.py` before `float()` conversion so invalid types emit `ContractError("INVALID_SELECTOR", ...)`.
   - CLI metrics: `negative_cases = 32/32` rejected (`cap_z0_on_last_triangle_wrong_face` tri 203=`side:3`, `wrong_member_triangle`, bool serial/tri/rev/midx, missing/NaN/Inf/bool anchors, off-triangle anchor, wrong normal, stale rev exact & feature, expired capture serial, `expected_member_id_bypass_ambiguity` 50 candidates with `bypass_blocked=true`, coplanar 129 candidates, moved anchor 0.25 m, seed mismatch, cross-world/cross-owner, duplicate IDs, forged source hash, writeback/origin/auth violations). `eye_bridge_ok = true`.
   - Report JSON (`vw487_report.json`): 12,325 B, SHA-256 `9eb613c18e884e514d38bdb679bfb531734d11d9ff8061e4375129ce15fd245d`, `wall_ms = 4365.264`, `cpu_ms = 3273.876`.

3. **VW-488** (`docs/research/VW-488-FEATURE-NAMING.md`; existing code passed 100% unchanged):
   - Independent subprocess captures verified with distinct PIDs, nonces, dirs, inodes: `A1_nw_01_s11` (PID 77674, 387 members / 2322 faces / 4644 finite edges / 4644 tris, `record.json` 697,900 B, `8f37aaa1...fcbf57`), `B_nw_01_s17` (PID 77734, 578 members), `B_ne_01_s11` (PID 77768, 1081 members / 6486 faces / 12972 edges / 12972 tris), `A2_nw_01_s11_fresh` (PID 77819, exact byte match to `A1`).
   - Full `content_state_sha256` (`53730826af03c7c0ff467d63e295fb7afe124723e23f77b5f35403dbfa6ca112` for A1 & A2) covers member `origin`/`yaw`/`poly`/`z`/materials and ALL 7 binary buffers. Changed real buffers per B mutation:
     - `seed_swap` (11→17): all 7 buffers (`aCol`, `aSem`, `aUv`, `index`, `normal`, `position`, `triangle_member`)
     - `origin_shift` (+0.5 m): `aUv`, `position` (centroid shift 0.5 m, overlaps 7→1)
     - `yaw_rotate` (+0.08 rad): `aUv`, `normal`, `position` (centroid shift 0.722649 m, overlaps 7→6)
     - `poly_width` (+0.35 m): `aUv`, `position` (area 9.403748→10.254892, edge 3.866928→4.216928)
     - `tri_reorder` (seed 4889): `index`, `triangle_member` (area/centroid unchanged; old tri ref fails)
     - Note: pure geometric edits (`origin_shift`, `poly_width`) honestly leave normals/colors/sem/index unchanged in baseline `bakeSector`; all 7 buffers are hashed into the state digest.
   - Dynamic ambiguity transition: `role=roof, face_name=cap:z1` `AMBIGUOUS` (2 candidates, `bypass_blocked=true`) → `UNIQUE` (`B_removed_second_roof`) → `AMBIGUOUS` (`A2_restored`).
   - Negative cases: `11/11` rejected via real validators (`deleted_face_real_buffers`, `same_face_different_material`, `forged_source_bundle`, `cross_world_reference`, `cross_building_reference`, `a2_reuses_a1_dir`, `a2_reuses_a1_nonce`, `stale_exact_ref_after_reorder`, `exact_ref_wrong_triangle_after_reorder`, `nan_origin_in_record`, `bool_sem_id_in_record`).
   - Report JSON (`vw488_report.json`): 16,154 B, SHA-256 `e9c4c7de4830f832a5d625c783d19d598823953ccd2a28f037caeac2cc59170e`, `wall_ms = 20038.966`, `cpu_ms = 16834.456`.

## 3. Unified Test Results

```sh
python3 -B -m unittest -v tests/test_vw_feature_naming_486.py tests/test_vw_feature_naming_487.py tests/test_vw_feature_naming_488.py
# Ran 24 tests in 52.013s — OK (11 VW-486 + 7 VW-487 + 6 VW-488)
```

## 4. Honest `WAIT_INPUT` Boundaries

For all three tasks (VW-486, VW-487, VW-488):
- `live_browser_eye_capture`: `WAIT_INPUT` (no live browser user-click / eye frame capture executed)
- `native_gpu_and_pixels`: `WAIT_INPUT` (CPU-only; no WebGL/GPU rasterization, pixel readback, or occlusion proof)
- `production_editor_integration`: `WAIT_INPUT` (offline dry-run candidates only; no production write path modified)
- `live_gameplay_and_multiplayer`: `WAIT_INPUT` (no live gameplay, physics, or multiplayer verification)
