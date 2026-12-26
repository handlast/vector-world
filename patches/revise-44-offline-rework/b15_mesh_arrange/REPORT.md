# Rework Batch `b15_mesh_arrange` Report (VW-509, VW-511, VW-512)

- **Baseline commit**: `9b03fe4767bcee809bf2a7d79878bca23d84a215`
- **Baseline tree**: `0738805e6b949020a3b9575502c6ccff714609ed`
- **Authority**: Offline Prep/Display derived only (`may_write_authoritative = False`). Zero production/baseline files modified (`existing_files_modified = 0`). Zero cross-imports between sibling packages (`CROSS_IMPORT_CHECK=PASS`).
- **Prior Patch Note**: Prior email `.patch` attachments are NOT present in this workspace; all three patches below are clean standalone replacement offline patches generated directly from baseline `9b03fe4767bcee809bf2a7d79878bca23d84a215`.

## Packaged Patches

| Task | Patch | Bytes | SHA256 | Candidate Tree | `apply_check` | `applied_tree_match` | Tests |
|---|---|---:|---|---|---|---|---|
| VW-509 | `VW-509.patch` | 88069 | `e88f954b457af5ddfa1ad40ce393fc0659baf6aa9171ea0f98dbb4e93af91756` | `075bf8223ce6e4e944c3a4bd3eddda3e4a7fe97a` | `PASS` | `true` | 10/10 OK (6.870s) |
| VW-511 | `VW-511.patch` | 58059 | `556eae174dbb33235891cd86b370804cb59e036b9e5698503d7b39cfefc4696a` | `9cedd212f599febbbeb3e19fd40ff21b9af8e09f` | `PASS` | `true` | 7/7 OK (1.207s) |
| VW-512 | `VW-512.patch` | 35719 | `9a21fe22aad5a1e1dadf0ac07ef72390ad8e547e15031ec05c71c4782c7b9fda` | `ce2b162dbcfaaf53877122d91d47c10dd2c4981a` | `PASS` | `true` | 5/5 OK (8.162s) |

## Key Rework Verification Metrics

### VW-509 (`tools/vw_mesh_arrangements_509/`)
- Capture: `nw_01`, `seed=11`, `district_count=30`, `record_bytes=697901`, `record_sha256=0ae490232976a602b988c7c81f633e75871db3b9be0d95d0657e931070403d50`, 387 members, 4644 triangles.
- **11 pairs × 3 ops = 33/33** closed watertight 2-manifold (`open_edges=0`, `non_manifold_edges=0`, `pinch_vertices=0`, `zero_area_triangles=0`, `duplicate_triangles=0`, `max_volume_error_f64=0.0`).
- **3/3 three-member compositions** closed watertight 2-manifold with exact volume match & Euler characteristic `V - E + F = 2 - 2g`:
  - `double_window_genus2` (g=2, χ=-2, exact match)
  - `framed_mullion_double_hole_genus2` (g=2, χ=-2, exact match)
  - `window_with_protruding_sill_genus1` (g=1, χ=0, exact match)
- Note: Fixed analytic volume constants in `_build_three_member_suite` (wall volume was 25, not 50; analytic refs now use exact binary64-decoded solid bounds via `_exact_aabb_overlap_vol`).
- Negative probes: `edge_kiss_union_status = WAIT_UNSUPPORTED_NON_MANIFOLD`, `non_convex_rejection_code = WAIT_UNSUPPORTED_SHAPE`.
- Runtime: wall `6171.985 ms`, CPU `5641.413 ms`.

### VW-511 (`tools/vw_mesh_arrangements_511/`)
- Capture: `nw_01`, `seed=11`, `record_bytes=697901`, `record_sha256=0ae490232976a602b988c7c81f633e75871db3b9be0d95d0657e931070403d50`, 387 members.
- **4/4 positives PASSED**: `single_box_valid`, `thin_gap_disjoint_union`, `nested_hollow_cavity_valid`, `real_nw01_core_main`.
- **12/12 adversarial negatives REJECTED**: `missing_face`, `inverted_shell`, `single_flipped_triangle`, `overlapping_shells` (caught even coplanar-aligned overlapping boxes via overlap-AABB midpoint & triangle-centroid ray checks), `duplicate_shell`, `missing_identity`, `forged_identity`, `filled_hole`, `same_area_volume_wrong_geometry`, `zero_length_ray`, `nan_coord`, `non_convex_domain`.
- Runtime: wall `1187.962 ms`, CPU `828.288 ms`.

### VW-512 (`tools/vw_mesh_arrangements_512/`)
- Real scale matrix (2 independent seeds, `nw_01`, `district_count=30`, 60-member bounded subset each):
  - `seed=11`: 387 total members, `1770` checks, `136` overlapping pairs, `34.257 ms` CPU, `64332` peak bytes.
  - `seed=23`: 795 total members, `1770` checks, `161` overlapping pairs, `35.170 ms` CPU, `70177` peak bytes.
- Local incremental update vs fresh full rebuild (2 dirty members):
  - Checks: **117 vs 1770** (15.1× fewer)
  - CPU: **2.647 ms vs 34.692 ms** (13.1× faster)
  - Peak traced mem: **39738 vs 66332 bytes**
  - Exact full-state SHA256 parity: `e005f5cdb030f11d326dec3f683cae927c28ba9724f5f4b2bdeea6ce67cb8843` (`parity=True`).
- Independent A1 → B → A2 (fresh `node capture_building.mjs` + `validate_record_dir(..., verify_generator=True)` in isolated temp dirs; zero `deepcopy`):
  - A1 (`seed=11`) → B (fresh `seed=23`, distinct `record_sha256` & `state_sha256`) → A2 (fresh `seed=11`, distinct `run_id`, exact `record_sha256` & `state_sha256` match with A1).
- Negative gates: **7/7 rejected** (`EMPTY_INPUT`, `DUPLICATE_IDENTITY`, `GHOST_IDENTITY`, `BUDGET_EXCEEDED` ×2, `FAKE_A2_DETECTED`, `AUTHORITATIVE_WRITE_FORBIDDEN`).
- Runtime: wall `8004.771 ms`, CPU `5376.422 ms`.

## Honest `WAIT_INPUT` Boundaries
- `native_gpu_rendering`: `WAIT_INPUT` (offline CPU only).
- `browser_webgl_display`: `WAIT_INPUT` (no browser/WebGL framebuffer readback).
- `live_playtest_and_multiplayer` / `live_playtest_and_collision`: `WAIT_INPUT` (no production engine or collision integration).
