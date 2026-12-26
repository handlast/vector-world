# REWORK REPORT: `b03_geometry_sym` (`VW-375`, `VW-379`)

- Baseline commit: `149ce7a9807f399219a0905b68eff081053c9367`
- Baseline tree: `7b2d188dda9ddd9ed443ca1107b7d92a039ab3e1`
- Environment: Linux VM, Node `v22.23.5`, Python `3.12.16`
- Scope note: Prior email `.patch` attachments are NOT present here; both deliverables are clean, self-contained, standalone pure-UTF-8 replacement offline patches created directly on `149ce7a9807f399219a0905b68eff081053c9367` (`existing_files_modified: 0`). Neither task imports the other; no production files were touched; no push/PR/subagent actions were performed.

## Patch Artifacts & Integrity

| Task | Patch | Patch Bytes | Patch SHA-256 | Candidate Tree | `git apply --check` / Tree Match | Existing Files Modified |
| --- | --- | --- | --- | --- | --- | --- |
| VW-375 | `VW-375.patch` | `124562` | `f1f26b54b3ef9a6adea23b53a9efe2e2cbb058265e262955cf3701d07a851e37` | `5b39908e0eef9ae9e8ebb618ba490b30f8d004cb` | `PASS` / `true` | `0` |
| VW-379 | `VW-379.patch` | `77306` | `871acea2d89801ae9d574ca3e29c8073434cb39fe7bb2b1153e779b69df0fc2b` | `81eea6acc2fbd4b9379c3a2da056c12b68a0f02d` | `PASS` / `true` | `0` |

Sidecar manifests: `VW-375.manifest.json`, `VW-379.manifest.json`. Raw CLI evidence outputs: `VW-375-run.json`, `VW-379-run.json`.

### VW-375 Included Files (7 new files)
- `docs/research/VW-375-GEOMETRY-SYMMETRY.md` (`7006 B`, `b7d7021cfc360bdeaf3a3825120cc77f97872c5875669d3babebba3cf6c29d41`)
- `tests/test_vw_geometry_symmetry_375.py` (`12955 B`, `b26a8f32143324eedec42b8e605e15416b812025e4b7a706ac10a22b0dcd9089`)
- `tools/vw_geometry_symmetry_375/__init__.py` (`475 B`, `f4019fa983984931711133e90b39d7278aecb5d7e4084543eca685a12b929c39`)
- `tools/vw_geometry_symmetry_375/__main__.py` (`125 B`, `928928102758785113d279f8e231610d62e910718766dbfe9feb74c0074dadeb`)
- `tools/vw_geometry_symmetry_375/capture.mjs` (`8576 B`, `852d5bf3f538cfef6b3630ad71f4bfc447b5bba482a699dd34770698ab7423df`)
- `tools/vw_geometry_symmetry_375/cli.py` (`29950 B`, `7b91ec39dc1b0fc9d001c1d425455ce0fddc5419b95db6395ae25b864e35217a`)
- `tools/vw_geometry_symmetry_375/matcher.py` (`61198 B`, `76797c29a1f657ea4bbf124b59b50e0768d64a319757eb886b7f87809bac1b3e`)

### VW-379 Included Files (8 new files)
- `docs/research/VW-379-GEOMETRY-SYMMETRY.md` (`7641 B`, `6ce30756831c70121e85e45d7b10c13cd1262e49e59672647c787bdde19cae50`)
- `tests/test_vw_geometry_symmetry_379.py` (`5464 B`, `02c728b5730832f36bc73e48f6b1f449fac409833c338cd3818533f89b497fb8`)
- `tools/vw_geometry_symmetry_379/__init__.py` (`847 B`, `034cd5acbe5283dde7a09e274931355981ea9cb5159bde1dc4cf32b0cf25f63a`)
- `tools/vw_geometry_symmetry_379/__main__.py` (`125 B`, `69a2d411c4ed00cea8be93402b3461c3ce2784da2af688c72207b217563c758b`)
- `tools/vw_geometry_symmetry_379/capture.mjs` (`8943 B`, `b8e3298af69f0179153bbd8a1f21445884598c9edcc4c6468b688b8ec7005d8c`)
- `tools/vw_geometry_symmetry_379/cli.py` (`2632 B`, `5ed8790940a78d77d576553a40cbecc7675c9c99ead6dfdd60461e4eb7f10d49`)
- `tools/vw_geometry_symmetry_379/gate.py` (`36701 B`, `4ab763d31334b4d5ee97c4f981d2d75b97d50b1b2534d689bab26c8130b958f7`)
- `tools/vw_geometry_symmetry_379/rebake.py` (`11480 B`, `c5bf7cc1be7d1abeb35ea9d47e8683c61fa87395cbb991ce5533de7abe5205a9`)

## Exact Verification Metrics

### VW-375 (`PASS_OFFLINE`)
- Source bundle SHA-256 (8 files): `6632a2002df3bcc2eaaedf0bd5cbd2763254523fa92a078a2c07ecf86a918386`
- Unit tests: `14/14 OK` (`16.713s`) via `python3 -B -m unittest tests/test_vw_geometry_symmetry_375.py -v`
- Real TW city capture (`seed=11, count=30` -> 24 members across 5 archetypes & 19 roles; `38,016 B` `CPU_BYTES_NOT_VRAM`):
  - Raw IEEE-754 Float32/Uint32 SHA-256 (with `-0.0` restoration): `24/24` verified bit-exact
  - `self_exact`: `24/24 pass`
  - `rotation_permuted_exact`: `24/24 pass`
  - `reflection_reversed_winding`: `24/24 pass` (`RIGID_REFLECTION`, `exact_template_eligible=False`)
  - `dropped_tri_keep_verts_rejected`: `24/24 pass` (`MISMATCH`)
  - `rewired_coincident_uv_nor_rejected`: `24/24 pass` (`INVALID` on orthogonal-face rewiring; plus dedicated `test_14` coplanar same-normal different-UV seam rewiring -> `MISMATCH` via index-bound topology bijection)
  - `two_sided_dup_face_rejected`: `24/24 pass` (`INVALID`)
  - `min_cov_0_inverted_normals_rejected`: `24/24 pass` (`INVALID`)
  - `nan_translation_rejected`: `24/24 pass` (`INVALID`)
  - `scale_1_00001_rejected`: `24/24 pass` (`MISMATCH`, `NON_RIGID`)
  - `scale_2x_rigid_tol_8_rejected`: `24/24 pass` (`INVALID`, policy cap violated & `NON_RIGID`)
  - `zero_pct_normal_rejected`: `24/24 pass` (`INVALID`, `dst_normal_valid_ratio=0.0`)
  - Real suite timing: `wall_ms=1958.998`, `cpu_ms=1932.911`
- Synthetic independent ground-truth suite (separated from real data, `seed=375`): `1,200/1,200 pass`, `0 fail`, `wall_ms=13329.874`, `cpu_ms=13168.578`.
- Policy hard caps immutable (`min_coverage=1.0`, `rigid_tol<=1e-6`, `pos_tol<=1e-5`, `uv_tol<=1e-5`, `color_tol<=1e-5`, `sem_tol<=1e-5`, `normal_angle_rad<=1e-3`, `unit_normal_tol<=1e-4`).

### VW-379 (`PASS_OFFLINE`)
- Source bundle SHA-256 (19 files covering `three`, `web/tw-buildings/city/`, `web/tw-buildings/finish/`): `8af5082e898dc2b4a74631f1720cb0abe0b12701ed612b9df2518e20fe6c570a`
- Run `manifest_sha256`: `deb2ca8f87e7cd470fdeee1d9645189e7dd0de2a1f82ef56c0871c3dbbbf88fe`
- Unit tests: `7/7 OK` (`8.224s`) via `python3 -B -m unittest tests/test_vw_geometry_symmetry_379.py -v`
- Real TW city full district (`seed=11, count=30`): **30 buildings, 12,641 parts, 303,384 vertices, 455,076 indices, 151,692 triangles** (`department: 4, curtain_wall: 5, office: 8, shopfront: 5, mansion: 8`).
- Independent Python `rebake.py` vs Three.js `bakeSector` across ALL 4 blocks (`NE`, `NW`, `SW`, `SE`):
  - `position`, `normal`, `aCol`, `aUv`, `aSem`, `index`: **100% `exact_bytes: true`, `max_abs_diff: 0.0`, `max_ulp_diff: 0`, `signed_zero_diffs: 0`**.
  - Preserved real attributes: `nonzero_emis_parts=944`, `nonzero_room_parts=2189` (includes `0.85`), `explicit_seedVal_parts=2189`.
  - Float32 collision evidence: `unique_f32_seed01_values=12632` (9 collisions), and 1 Float32 `(aSem, aCol)` collision: `nw_02/gf/front/doorTransom` vs `nw_02/main/f3/front/head0`.
- Honest exact template sharing result:
  - `unique_full_attribute_templates=12641`, `exact_shared_members_saved=0`, `net_raw_buffer_bytes_saved=0`, `conclusion=NO_REAL_SHARING_GAIN`.
  - Geometric-only diagnostic (NEVER applied as sharing): `2,047` unique sorted-dim groups (`10,594` extra members, `12,017` members in repeated groups); with `role+color+lod`: `10,581` extra; with `emis+room`: `8,701` extra. Differing fields include `world_local_poly_or_z_offset_and_uv` and `aSem_seed01_from_unit_id`.
- Exact CPU Byte Budgets (`CPU_BYTES_NOT_VRAM`, never reported as VRAM):
  - `raw` baked buffers: `20,023,344 B`
  - `exact_template_sharing` binary + 32 B/instance table: `20,427,856 B` (`+404,512 B`, `+2.02%`)
  - `raw` canonical JSON records: `4,855,174 B`
  - `relation_only` JSON: `5,326,840 B` (`+471,666 B`, `+9.71%`)
  - `exact_template_sharing` JSON (templates + instances + fallback records): `8,216,911 B` (`+3,361,737 B`, `+69.24%`)
- Baseline already-instanced props & static streetscape reported separately (not claimed as VW-379 savings):
  - `city-streetscape`: `3,288` verts, `4,932` indices, `1,644` tris, `217,008 B` CPU buffer
  - 10 existing `InstancedBufferGeometry` prop batches (`streetlights: 20×5`, `signals: 4×6`, `vehicles: 17×12`, `vending: 8×3`, `bollards: 32×2`, `treeTrunks: 16×3`, `acUnits: 186×2`, `hvacUnits: 65×2`, `beacons: 9×1`, `city-tree-canopies: 64`).
- Negative fixtures (`24/24` passed): `nan_in_extra_rejected`, `inf_json_token_rejected`, `negative_count_rejected`, `zero_count_rejected`, `bool_count_rejected`, `float_count_rejected`, `mismatch_count_rejected`, `empty_id_rejected`, `invalid_origin_rejected`, `fake_role_rejected`, `missing_emis_rejected`, `missing_room_rejected`, `missing_seedVal_rejected`, `tampered_color_reused_hash_rejected`, `fake_sources_hash_rejected`, `empty_buildings_rejected`, `duplicate_part_id_rejected`, `negative_error_rejected`, `negative_cpu_ms_rejected`, `negative_saved_bytes_rejected`, `self_attestation_rejected`, `damaged_window_not_shareable`, `mixed_material_not_shareable`, `occluded_member_not_merged_or_culled` (+ tampered binary `.f32` buffer & source hash drift tests).
- Isolated synthetic counterfactual (`SYNTHETIC_FIXTURE_NOT_REAL_CITY_DATA`): 4 identical clones -> 1 template (`6,336 B -> 1,712 B`, `4,624 B` CPU saved, `lossless_bit_exact_reconstruction=true`).
- Timing: `node_build_wall_ms=822.266`, `node_build_cpu_ms=1230.077`, `python_verify_wall_ms=4201.011`, `python_verify_cpu_ms=4137.178`.

## Honest `WAIT_INPUT` Boundaries

- `GPU_HARDWARE_TIMING`: not executed (no target GPU hardware/driver timing environment).
- `REAL_VRAM_USAGE`: not measured (all bytes reported are strictly `CPU_BYTES_NOT_VRAM`).
- `PRESENTED_PIXELS`: `authority=DISPLAY_ONLY`, `presentedPixels=UNKNOWN` (named camera presets from `web/tw-buildings/city/app.mjs` recorded as reference specs only; no rendered pixel comparison).
- `LIVE_GAMEPLAY_AUTHORITY`: out of scope and forbidden by task constraints (no production integration).
