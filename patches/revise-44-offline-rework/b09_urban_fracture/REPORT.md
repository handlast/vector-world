# Batch `b09_urban_fracture` REVISE Rework Report (VW-452, VW-453, VW-456)

- **Baseline Commit**: `9b03fe4767bcee809bf2a7d79878bca23d84a215`
- **Baseline Tree**: `0738805e6b949020a3b9575502c6ccff714609ed`
- **Isolated Clone**: `/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/c4b17d83-bc30-4419-a304-bd77916dd605/scratch/clones/b09_urban_fracture`
- **Runtime**: Node.js `v22.23.5`, Python `3.12.16` (CPU-only offline verification; timings in `ms`, NOT FPS)
- **Prior Attachments Note**: Prior email `.patch` attachments are NOT present in this workspace. All three patches are clean, standalone, self-contained replacement offline patches generated directly against baseline `9b03fe4767bcee809bf2a7d79878bca23d84a215`, modifying **0** existing baseline files and containing **0** cross-imports among `vw_urban_components_452`, `vw_urban_components_453`, and `vw_urban_components_456`. Note also that `VW-156` referenced in the VW-456 brief is absent from baseline `9b03fe4767bcee809bf2a7d79878bca23d84a215`.

## 1. Packaged Patches & Integrity Manifest

| Task | Patch File | Bytes | Patch SHA256 | Candidate Tree | `apply --check` | `applied_tree_match` | Existing Modified |
| --- | --- | ---: | --- | --- | --- | --- | ---: |
| `VW-452` | `VW-452.patch` | `86495` | `165f3b37a17dfabb91e93c976b9277f10c7cdc6e8d25ae4cd62eb7c877aba123` | `9a5afbe29ad6233b0719bebd2b574cb654c9e66f` | `PASS` | `true` | `0` |
| `VW-453` | `VW-453.patch` | `74747` | `2a0d3f9be464d059822c09e66a2d3e9ee7bac2b00a9496612e05c3c5a74cb503` | `e9e54a5274a78a2e16b51092a049866976dee88f` | `PASS` | `true` | `0` |
| `VW-456` | `VW-456.patch` | `62071` | `f17784c9a618eb409fc27fa857dea762e009027cedb761bcdb51b14b0aa936ae` | `4270d9902a2fb9f794d73a4750d51c185bae807d` | `PASS` | `true` | `0` |

Corresponding manifests: `VW-452.manifest.json`, `VW-453.manifest.json`, `VW-456.manifest.json` (each containing 5 newly added text files under `tools/`, `tests/`, and `docs/research/`).

## 2. Real R3 Source Captures Used (Reusing Baseline `tools/vw_toolchain/`)

- **Shared `source_bundle_sha256`**: `2f1341e4ac6e6bbb15a0a94b0d62c11138b11c6f1fd08bdb3ab033ec548a7bb0`
- **`nw_01` `seed=11`**: `387` members (`macro=205`, `detail=182`), `9288` vertices, `4644` triangles, `14` roles, total volume `5312.103123 m³`, `record.json` = `697900` B (`3bb9c72c22e633b39abfba5e4626b2fdffb0bf48bab9dfd6eb56386a08991b0c`), 7 binary buffers = `631584` B:
  - `position.f32`: `111456` B (`72c2a4664aa303f1c704fe167d9bc90f3ffd3b8cac238c3584ef9c92e266e0fe`)
  - `normal.f32`: `111456` B (`c291db5acbe6018e3d7466ad46a59de99b2f82e88bd7dafceac9ef4c08745e3b`)
  - `aCol.f32`: `111456` B (`c99c7be38e05d056302dc0a3d4f9c899bb58984303c6dd5b32339eef0f132a14`)
  - `aUv.f32`: `74304` B (`dbfdd07d894abba74c5a5dc80a7e6490a7c0b6b4614826ba47aac75b6426bb07`)
  - `aSem.f32`: `148608` B (`84e099ceff91415c9d4799fecf38a52c7c1a8d4bfcdf0e31ce1ec137f45cb2be`)
  - `index.u32`: `55728` B (`10a055963f18c390184056e5703701c8e95f7f44c00f86906026ff9c9332dbb8`)
  - `triangle_member.u32`: `18576` B (`f19cf1f13ed39cf4fe5328f9fc0f9b8768981852dac946edcfe7ef22be0fc79b`)
- **`nw_01` `seed=17`**: `578` members (`macro=289`, `detail=289`), `13872` vertices, `6936` triangles, `14` roles, total volume `7767.763942 m³`, `record.json` = `1041319` B (`c4de17d0e8e51fbad7f1da771a8acc64611fca6b77ad0d8af3d4489d72b4f410`), 7 binary buffers = `943296` B (`position`: `166464`, `normal`: `166464`, `aCol`: `166464`, `aUv`: `110976`, `aSem`: `221952`, `index`: `83232`, `triangle_member`: `27744`).

## 3. Verification Results & Measured CPU Metrics

Full combined test run (`python3 -B -m unittest tests/test_vw_urban_components_452.py tests/test_vw_urban_components_453.py tests/test_vw_urban_components_456.py -v`):
- **Result**: `20/20` tests `OK` in `56.916 s` (including fresh Node captures + full `ir_validator` generator binding + all negative counterexamples).
- **Isolation check**: `rg` confirmed zero cross-imports among `vw_urban_components_452`, `vw_urban_components_453`, and `vw_urban_components_456`; `git diff` on baseline returned empty.

### VW-452 (`8/8` tests OK)
- Selected `seed=11` core members: `glass` (`nw_01/main/f1/front/win0` → `cut_glass_edge`, `cut_sem_id=103`), `concrete` (`nw_01/roof/penthouse` → `cut_concrete`, `cut_sem_id=100`), `metal` (`nw_01/gf/front/canopy` → `cut_metal`, `cut_sem_id=102`).
- Split into `6` uniquely identified opposing shard entries (`72` original tris, `12` interior cut tris); contract SHA256 `559d75efe9f39bd5ae6cecec813d8936549331079bc4f911c7c96c22a9931426`; contract build `wall_ms=9.675 ms`, `cpu_ms=9.515 ms`; rigid display transform/reset max error `≤ 1e-9 m`.
- Negative counterexamples rejected: fake member ID, wrong role, LOD tier masquerading as role, unknown role, fake LOD tier, `NaN`/`Inf`/negative/`>1`/mismatched albedo, wrong `world_id`/`scene_revision`, forged `aUv`/`normals`/`index`, empty geometry, duplicate un-keyed source entry, duplicate `output_surface_id`, exterior glass texture on cut face, stale LOD graphic when fractured, authoritative writeback, re-signed disk `index=UINT32_MAX`, tampered cut-face `aUv` `NaN`.

### VW-453 (`7/7` tests OK)
- `6` distinct virtual modes (`point`, `sphere`, `box`, `capsule`, `plane_slab`, `cone`); `point` is strictly zero-volume and never aliased to `box`/`volume`.
- Broadphase (`BROADPHASE_AABB_CANDIDATE`) explicitly separated from narrowphase (`NARROWPHASE_DISPLAY_MESH_HIT`) and `broadphase_only_false_positives`.
- Post-edit CLI run across both real seeds (`5790` member queries total, **0** discrepancies against independent oracle using separate barycentric/quadratic/tangent formulations):
  - `cpu_query_ms`: `p50=4.3165 ms`, `max=358.2541 ms` (unaccelerated pure-Python exact triangle queries; offline-only).
  - `seed=11` (`aabb` / `mesh_hit` / `fp_only` / `wall_ms`): `point` `1/1/0/1.4392`, `sphere` `56/56/0/3.051`, `box` `1/0/1/2.0686`, `capsule` `3/3/0/114.4104`, `plane_slab` `62/62/0/4.8124`, `cone` `11/11/0/167.8187`.
  - `seed=17` (`aabb` / `mesh_hit` / `fp_only` / `wall_ms`): `point` `1/1/0/2.19`, `sphere` `52/52/0/3.8206`, `box` `1/0/1/3.1094`, `capsule` `6/6/0/167.3556`, `plane_slab` `60/60/0/5.54`, `cone` `15/15/0/358.2541`.
- Negative counterexamples rejected: `NaN` `half_width`, `Inf` `thickness`, inverted & zero-thick boxes, unsupported modes (`volume`, `default`, `magic_slash`, `""`, `None`), `bool` as numeric, zero/negative radius/length/normal/segment, invalid cone angle, `NaN` `duration_s`, invalid `material_weights`, `point` with volume params, empty input, duplicate IDs, cross-source/cross-world/cross-revision mixed records, missing provenance.

### VW-456 (`5/5` tests OK)
- Real independent `A1` (`seed=11`, `wall_ms=255.757 ms`, `node_cpu_ms=175.107 ms`) → `B` (`seed=17`, `wall_ms=241.28 ms`, `node_cpu_ms=197.263 ms`, all `7` binary buffers differ from `A1`) → `A2` (fresh independent `seed=11`, `wall_ms=217.504 ms`, `node_cpu_ms=178.491 ms`).
- All 3 verified through real R3 `ir_validator.validate_record_dir(..., verify_generator=True)` + positive member prism volumes + distinct `run_token`/directory/label/disjoint file inodes + exact byte-for-byte & member-by-member `A1 == A2`.
- Local demolition stage: `4` affected (`concrete`, `glass`, `metal` across `point`, `line_band`, `plane_cut`, `box_volume`), `383` unaffected, `12` unique child IDs, max volume conservation error `0.0 m³`.
- Negative counterexamples rejected: reused A1 directory as A2, copied A1 `run_token`, hardlinked buffer files sharing inode, copied stale receipt `label`, re-signed `index=UINT32_MAX`, re-signed tampered `role`/`world_id`/`scene_revision`/`position`, fake empty `A1`, empty `B`, wrong-source `B`, identical `B` (same seed=11), different IDs with equal totals, negative volume, duplicate shard ID, blank member ID, collateral edit to unaffected member, forbidden `slot_index` persistence (VW-141), far LOD resurrection (VW-143), cross-frame/cross-zone mismatch, authoritative writeback, mismatched `cut_role`.

## 4. Honest `WAIT_INPUT` Boundaries

All three tasks remain strictly **`OFFLINE_PREP` / `DISPLAY_ONLY`** read-only contracts. The following are explicitly **`WAIT_INPUT`**:
- Production `engine/world_game.py` integration
- Live physics destruction, debris collision, and player traversal through breaches
- Native GPU timing, VRAM footprint, and real WebGL2 / presented browser pixel readback
- External hardware/cryptographic attestation of local capture receipts against an attacker with full directory write access (same boundary documented in baseline R3 `docs/VW_SINGLE_BUILDING_TOOLCHAIN.md`)
