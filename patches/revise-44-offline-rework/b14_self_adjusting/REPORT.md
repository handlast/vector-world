# REVISE Rework Batch Report — `b14_self_adjusting` (`VW-503`, `VW-504`)

- **Baseline commit**: `9b03fe4767bcee809bf2a7d79878bca23d84a215`
- **Baseline tree**: `0738805e6b949020a3b9575502c6ccff714609ed`
- **Runtime**: Node `v22.23.5`, Python `3.12.16` (offline CPU only)
- **Loader**: repository's own `tools/vw138_three_loader.mjs` (zero hardcoded external paths)
- **Source bundle SHA-256**: `2f1341e4ac6e6bbb15a0a94b0d62c11138b11c6f1fd08bdb3ab033ec548a7bb0`
- **Prior email `.patch` attachments**: NOT present in this workspace; both deliverables are clean standalone replacement offline patches generated directly from baseline `9b03fe4767bcee809bf2a7d79878bca23d84a215`.
- **Cross-imports**: Zero cross-imports between `tools/vw_self_adjusting_503/` and `tools/vw_self_adjusting_504/`.
- **Existing files modified**: `0` for both tasks.

## Packaged Deliverables

| Task | Patch File | Bytes | Patch SHA-256 | Candidate Tree | `apply_check` | `applied_tree_match` | Tests |
| --- | --- | ---: | --- | --- | :---: | :---: | :---: |
| `VW-503` | `VW-503.patch` | 129,271 | `13b64ec8dd3910c83a03ff3033e5968850caff1c5c3da8073e556821b4d9d5f6` | `0d3e1668f0484fc0feb937bf3a844de7f1794b69` | `PASS` | `true` | **11/11 OK** (266.226s) |
| `VW-504` | `VW-504.patch` | 41,274 | `c49b024337abe288ef6dba7ade1497c96c80f8b09d0d1ce23d2f08b0ac43791f` | `00b80c873ba68072605e1ccfc0f01ece23e45f01` | `PASS` | `true` | **12/12 OK** (56.397s) |

Additional raw output JSONs saved in this directory:
- `VW-503.manifest.json`
- `VW-503.benchmark_report.json`
- `VW-504.manifest.json`
- `VW-504.gate_report.json`

## VW-503 Summary (Real Granularity Benchmark, 20 rounds/scenario, seeds `101` & `202`)

- Bugs fixed in resumed `tools/vw_self_adjusting_503/self_adjusting_engine.mjs`:
  - `SelfAdjustingBuilding.update()` now applies `applyLotEdit(baseLot, edit)` (fixing skipped `cx_delta`/`baseY_delta` edits) and `generateBuildingWithSpecPatch` passes only spec-level patch keys to avoid double-applying lot deltas.
  - Added exact float64 associativity expressions (`floorPlus2`, `gfLintelPlus2`, `roofPlus3`, `mid`) matching `web/tw-buildings/city/grammar.mjs` bit-for-bit.
  - Fixed `fixedYaw: 0` on roof beacons.
  - Fixed `_incrementalBake` AABB computation to use float64 part vertices matching `bakeSector` bit-for-bit.
  - Exactness audit: **240/240 (0 diffs)** across 60 buildings (seeds `101`, `202` × 30 lots) × 4 edits (`initial`, `cx+3/baseY+1`, `frontageW+1.5`, `signColor0_set`).
- Key p50 timings (ms) & speedups vs `full_rebuild`:
  - `single_sign_color`: seed 101 `ddg=11.13ms (3.87x, 54/57 reused)`; seed 202 `ddg=6.79ms (3.78x, 46/52 reused)`
  - `single_move_elevate`: seed 101 `ddg=16.05ms (1.54x, 56/57 reused)`; seed 202 `ddg=10.11ms (1.29x, 51/52 reused)`
  - `single_topology` (**honestly slower**): seed 101 `ddg=23.00ms (0.85x, 1/55 reused)`; seed 202 `ddg=14.52ms (0.78x, 1/49 reused)`
  - `district_single_move` (`per_building` wins): seed 101 `per_bld=24.74ms (17.14x)` vs `ddg=145.82ms (2.91x)`; seed 202 `per_bld=13.97ms (28.69x)` vs `ddg=140.11ms (2.86x)`
  - `district_half_dirty`: seed 101 `ddg=190.90ms (2.71x)`; seed 202 `ddg=188.26ms (2.51x)`
  - `district_all_dirty`: seed 101 `ddg=277.83ms (1.90x)` vs `per_bld=553.88ms (0.95x)`; seed 202 `ddg=307.47ms (1.66x)` vs `per_bld=514.28ms (0.99x)`
- Peak RSS range: `136 MB` – `515 MB`.
- Strict validator blocks `NaN`, `Inf`, `bool`, negative costs, negative/forged speedup ratios, empty edit sets, external loader paths, fake subcalls, missing move buffer deltas, and insufficient rounds/seeds.

## VW-504 Summary (Independent Fresh-Run Equivalence Gate, seed `101`, 30-building district)

- Independent oracle (`fresh_oracle.mjs`) runs in a **separate fresh Node.js OS subprocess per revision** (`A1` PID `92087`, `B` PID `92099`, `C` PID `92111`, `A2` PID `92134`) vs incremental candidate (`candidate_runner.mjs`, PID `92146`).
- Verifies exact lot set, `member_count`, `vertex_count`, `triangle_count`, `member_sha256`, `aabb`, `emitters_sha256`, `instances_sha256`, `occluders_sha256`, all **7 binary buffers** (`position`, `normal`, `aCol`, `aUv`, `aSem`, `index`, `triangle_member`), recomputed `source_bundle_sha256` from disk, and recomputed `district_sha256`.
- Revision summary:
  - `A1`: 30 rebuilt / 0 reused, 12,454 members, 298,896 verts, 149,448 tris, 20,324,928 bytes (`e302afcbc7d325b3...`)
  - `B` (`ne_01` `cx+3, baseY+1`): 1 rebuilt / 29 reused, 12,454 members, 298,896 verts, 149,448 tris, 20,324,928 bytes (`1aafce0666a4696a...`)
  - `C` (`ne_01` `frontageW+1.5, cornerYaw=0`, `nw_01` `lotDepth+2.0`): 2 rebuilt / 28 reused, 12,580 members, 301,920 verts, 150,960 tris, 20,530,560 bytes (`1777d11545ae8afb...`)
  - `A2` (restore to `A1`): 2 rebuilt / 28 reused, 12,454 members, 298,896 verts, 149,448 tris, 20,324,928 bytes (`e302afcbc7d325b3...`)
- All **11 fault-injection counterexamples** rejected: `stale_cache_leak`, `missing_invalidation`, `skipped_dependency`, `order_mismatch`, `fake_hash`, `reuse_a1_as_a2`, `wrong_source_bundle`, `ghost_lot`, `wrong_seed`, `zero_member_count`, `negative_buffer_bytes`.

## Explicit `WAIT_INPUT` Boundaries

- **Browser runtime**: `WAIT_INPUT` (offline CPU only)
- **Native GPU / WebGL**: `WAIT_INPUT`
- **Live game playtest / FPS**: `WAIT_INPUT`
- **Multiplayer sync**: `WAIT_INPUT`
