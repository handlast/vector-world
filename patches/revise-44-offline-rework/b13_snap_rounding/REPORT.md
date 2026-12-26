# REVISE Batch Report: `b13_snap_rounding` (VW-492, VW-493, VW-494, VW-496)

- **Baseline commit**: `9b03fe4767bcee809bf2a7d79878bca23d84a215` (`handlast/vector-world`)
- **Baseline tree**: `0738805e6b949020a3b9575502c6ccff714609ed`
- **Source bundle SHA-256 (R3 capture inputs, 8 files)**: `2f1341e4ac6e6bbb15a0a94b0d62c11138b11c6f1fd08bdb3ab033ec548a7bb0`
- **Host environment**: Linux x86_64, `Intel(R) Xeon(R) CPU @ 2.30GHz` (4 vCPU), Python `3.12.16`, Node `v22.23.5`
- **Prior attachment note**: Prior email `.patch` attachments are NOT present in this workspace; all 4 deliverables are **clean standalone pure-text replacement offline patches** built directly from baseline `9b03fe4767bcee809bf2a7d79878bca23d84a215`.
- **Isolation**: `existing_files_modified = 0` for every patch; zero cross-imports between `vw_snap_rounding_{492,493,494,496}`; zero writes to `/home/antigravity/handlast/vector-world`, `agent-briefs`, remote Git, or authoritative runtime geometry.
- **Paper scope**: Goodrich, Guibas, Hershberger, Tanenbaum (1997), SoCG '97, pp. 284–293, DOI `10.1145/262839.262985` — 2D planar case only; original exact rational (`fractions.Fraction`) offline research implementations. Mathematical snap grid is NOT a display mesh or player build grid.

## Patch Artifacts Summary

| Task | Patch File | Patch Bytes | Patch SHA-256 | Candidate Tree | `apply_check` | `applied_tree_match` |
| --- | --- | ---: | --- | --- | --- | --- |
| VW-492 | `VW-492.patch` | 79670 | `45c16704d3748bca3efd9b849bed4c0b31efe5b037ce0a76ca3e17e56eb5e99b` | `2455c3eca5c37ea48426e6898d39beabaf3ebc74` | `PASS` | `true` |
| VW-493 | `VW-493.patch` | 75053 | `6bbfb84d66dd3902bc88fedaea2de44af666cf0e6ac09cbcd7ce7b9b73e7a6ed` | `986dca41a1d2577d11fd7b45e6d6ecfc8c19e673` | `PASS` | `true` |
| VW-494 | `VW-494.patch` | 63010 | `b58f9d7318fd43e8a45cae0ee4e6c477c5a32b8d5399daa6690abafe806c8142` | `9c67f51140add67915fc0010304bf60d06e854b6` | `PASS` | `true` |
| VW-496 | `VW-496.patch` | 86075 | `4e794c883ff6f20e4c52d271323be0823e71da9424fa146c8ef1363021243267` | `e31a0cda799e2a0e28023b9c6117129e00ad1965` | `PASS` | `true` |

Corresponding manifests: `VW-492.manifest.json`, `VW-493.manifest.json`, `VW-494.manifest.json`, `VW-496.manifest.json` (1318 bytes each).

## Test Suite Results (19/19 PASS)

- `tests/test_vw_snap_rounding_492.py` + `tests/test_vw_snap_rounding_493.py` + `tests/test_vw_snap_rounding_494.py`: **15 tests in 96.877s — OK**
  - VW-492: 6/6 OK
  - VW-493: 5/5 OK (fixed `hole_small` to center on `(10.50, 0.50)` with `0.035m` width so it truly collapses at `h=0.05`, and updated two-building crossing assertion to exact snap-rounding result `414 -> 0`, `new_proper_crossings=0`, `new_merges=214`)
  - VW-494: 4/4 OK
- `tests/test_vw_snap_rounding_496.py`: **4 tests in 59.969s — OK** (includes 18 re-signed tamper subtests + 2 full independent real R3 A1 -> B -> A2 scales)

## Per-Task REVISE Closure & Exact CLI Metrics

### VW-492 (Ordered Polyline Provenance)
- **REVISE fixes**: Full per-edge, per-visited-pixel (independent no-bbox brute-force scan), per-subedge, plane, role/sem, material, source_bundle_sha256, and deviation bound verification; rejects empty input/polylines/visited_pixels/subedges, deleted/extra/dup subedges, missing intermediate pixels, reversed/disjoint/gapped chains, zero-length/repeated pixel centers, forged coords/role/source IDs (even re-signed), NaN/Inf/bool, mixed planes, opening collapse, and authority writeback. Hardened `input_bytes` check, strict-int pixel checks, safe `t_interval` checks, and unique `collapse_events` IDs.
- **CLI run** (`nw_01`, seed=11, count=1, 80 edges, `grid_h=0.05`, `/tmp/vw492_s11_h005.json`):
  - Output: 684,862 bytes, SHA-256 `3454e5d4ee439482ea2aacb0fea4916e44267d7090e50c4431752eb36c5e6d74`
  - Input canon: 56,105 bytes, SHA-256 `5696cef218cbfdff1b61e06e021edaba947f29d3d376225b52cada338c2de323`
  - Facts canon: 356,167 bytes, SHA-256 `f7f54a5810e4065a526b819e1315fe9724667c1828038e4d9352870c34a2d3c9`
  - Verified: `PASS`, 80 edges, 92 hot pixels, 248 subedges, 0 collapsed, `cpu_ms=142.354`, `wall_ms=144.645`
- **Hardening edits**: Added `input_bytes`, strict-int pixel tuple guards, safe `t_interval` structure checks, and duplicate `collapse_events` rejection.

### VW-493 (Arrangement Topology Comparison)
- **REVISE fixes**: Replaced count-only comparisons with exact planar arrangement equality (`pair_relations` with exact intersection points, per-node degree/incident source & elem edges/layers/buildings, per-edge ordered events, connected components, BFS fundamental cycle basis & `cycle_rank`, ring winding & `area2` & hole containment); swapped crossing pairs keeping identical totals fail with `CROSSING_PAIR_SWAP` on both synthetic and real `nw_01`. Hardened lowercase hex SHA-256 check, hole parent must be `outer`, and string-type guards before tuple conversion.
- **CLI run** (`nw_01` 80 edges + `ne_01` 116 edges = 196 real edges, 49 rings, seed=11, count=2, `grid_h=0.05`, `/tmp/vw493_s11_h005.json`):
  - Output: 7,658,367 bytes, SHA-256 `0a3a3f7b7eb2818611e331dacdd36da3591e4ba1f6cfb4b80bfb0f6cea2fe09c`
  - Facts canon: 3,922,010 bytes, SHA-256 `fe42572bfd926ad5391564787246e3abbb1e43324eb71c5e60513895e7706ee9`
  - Before: 455 nodes, 795 elem edges, 1 component, `cycle_rank=341`, relations `{COLLINEAR_OVERLAP: 120, ENDPOINT_TOUCH: 250, PROPER_CROSS: 414, T_JUNCTION: 222}`
  - After: 348 nodes, 608 elem edges, 1 component, `cycle_rank=261`, relations `{COLLINEAR_OVERLAP: 576, ENDPOINT_TOUCH: 3460}`, `collapsed_source_edges=[]`
  - Diff: `before_proper_crossings=414`, `after_proper_crossings=0`, `lost=414`, `new=0`, `new_merges=214`, `policy_status=FAIL_POLICY` (`['UNAPPROVED_MERGE']`), `verification=PASS`, `cpu_ms=4017.31`, `wall_ms=4063.946`

### VW-494 (Opening & Narrow-Member Clearance Gate)
- **REVISE fixes**: Project-owned diagnostic gate checking exact rational polygon/opening min distance (never masked by average area); `0.035m -> 0` slit (with or without explicit opening, including 10m×10m panels) MUST be `UNSAFE` (`CLEARANCE_COLLAPSED`) at `h=0.05` and `SAFE` at `h=0.01`, and forging `SAFE` fails with `CLEARANCE_COLLAPSED`. Mixed floor (`MIXED_FLOOR`), mixed building (`MIXED_BUILDING`), non-coplanar/skewed (`NON_COPLANAR`), curved (`CURVED_UNSUPPORTED`) yield `UNSUPPORTED_DOMAIN` and reject forged `SAFE`. Added hex SHA-256 check and optional `expected_source_bundle_sha256` binding.
- **CLI run — `nw_01` seed=11** (387 total members, 220 narrow `<=0.1m`, 30 groups, `/tmp/vw494_s11.json`, 2,817 bytes, SHA-256 `5b68725a6bd1030610e82c88f7b0cb02fcbe25a78976e371137ba60e0996ba65`):
  - `h=0.05`: 128 SAFE / 92 UNSAFE (57 poly_dim, 57 z_thickness, 0 collapsed_members, 14 collapsed_clearances)
  - `h=0.025`: 200 SAFE / 20 UNSAFE (20 poly_dim, 0 z_thickness, 4 collapsed_clearances)
  - `h=0.01` & `0.005`: 220 SAFE / 0 UNSAFE
  - Sample plane `nw_01/f1/front` (15 members) recommends `1/100` (0.01m); `0.035m` slit: `h=0.05 -> UNSAFE`, `h=0.01 -> SAFE`
- **CLI run — `nw_01` seed=17** (578 total members, 358 narrow `<=0.1m`, 36 groups, `/tmp/vw494_s17.json`, 2,821 bytes, SHA-256 `1bb0a56aaabcb82dc18a935f7cacba9533ec513668116c11b0385312ce157c18`):
  - `h=0.05`: 204 SAFE / 154 UNSAFE (120 poly_dim, 40 z_thickness, 2 collapsed_members, 16 collapsed_clearances)
  - `h=0.025`: 314 SAFE / 44 UNSAFE (30 poly_dim, 14 z_thickness, 15 collapsed_clearances)
  - `h=0.01` & `0.005`: 358 SAFE / 0 UNSAFE

### VW-496 (Independent A1 -> B -> A2 Consistency Gate)
- **REVISE fixes**: Implemented standalone `tools/vw_snap_rounding_496/` from scratch. A1 spawns fresh `node capture_building.mjs` + `fast_bbox` worker subprocess (`h_a=0.005`); B spawns independent worker subprocess (`h_b=0.25` actual snap rounding + repeated same-h pass recording non-idempotence); A2 spawns brand-new `node capture_building.mjs` into separate temp dir + `slow_exact_reference` worker subprocess (`h_a=0.005`, no bbox culling + integer-scaled cross-product check). Verifier regenerates true R3 geometry itself and rejects re-signed forged `99999` coords/pixels, forged `seed`/`count`/`building_id`/`member_id`/`role`/`source_bundle_sha256`/`buffer_digests`, reused A2 (`run_id`/`worker_pid`/`capture_nonce`/`capture_dir_tag`/`capture_pid`/ordering), omitted slits, forged iterated rounding, excessive `h`, identical `h_a==h_b`, bad numbers/layers/planes/rings, and authority/walkable claims.
- **Scale 1 — `nw_01` seed=11, count=1** (80 edges, 20 rings, `h_a=0.005`, `h_b=0.25`, `/tmp/vw496_s11_025.json`, 1,598,560 bytes, SHA-256 `79d4224df8c14655ce4985f778e2f1b81d483a3c6f93072ef57be5b47d73f774`):
  - `A1`: 0/0 collapsed, `SAFE` slit, `cpu_ms=1643.469`, `peak_tracemalloc=1,942,866 B`, `peak_rss=21,108 KB`
  - `B`: 20 collapsed edges / 10 collapsed rings, `hot_pixel_delta=-68`, `subedge_delta=-98`, `new_merge_delta=+120`, `UNSAFE` slit, `cpu_ms=2165.208`, `peak_tracemalloc=2,170,144 B`, `peak_rss=21,840 KB`, `iterated_changed_on_repeat=true` (142 -> 142 subedges, 20 -> 0 collapsed)
  - `A2`: exact match to `A1` (`03766adbd6036c54e064c11cd12d48e46b3b567e6c3778b92e4fae18aae753f4`), `cpu_ms=5009.12`, `peak_tracemalloc=1,942,725 B`, `peak_rss=23,544 KB`
  - `bundle`: 707,547 bytes, SHA-256 `ccebdd4aaffbbad2eaf029a61c1fe41a45346ee057d8093524143b47b3fb9bb9`
- **Scale 2 — `nw_01` seed=17, count=1** (104 edges, 26 rings, `h_a=0.005`, `h_b=0.25`, `/tmp/vw496_s17_025.json`, 2,095,280 bytes, SHA-256 `6776caae8ebf0c041ee3a86fc644c15a586567886225b1dfdce709df9b853614`):
  - `A1 == A2`: 0/0 collapsed (`694d171d7242e81d07578931c7509c1fa331e883f0a0f43a67fa7604dd8cb466`); `A1` `cpu_ms=2472.287` / `peak_rss=22,316 KB`; `A2` `cpu_ms=8014.765` / `peak_rss=25,108 KB`
  - `B`: 20 collapsed edges / 10 collapsed rings, `hot_pixel_delta=-86`, `subedge_delta=-136`, `new_merge_delta=+109`, `cpu_ms=2912.64` / `peak_rss=23,572 KB`, `iterated_changed_on_repeat=true` (182 -> 182)
  - `bundle`: 927,934 bytes, SHA-256 `54ccd19f08abac4e85a9ee3c9a281197e6945468be024065b10d3d3f81d9cd32`

## Honest `WAIT_INPUT` Boundaries

- `display_mesh`: `WAIT_INPUT` (mathematical snap grid is NOT integrated into display meshes or visual rendering)
- `native_gpu`: `WAIT_INPUT` (CPU-only Python/Node offline research; no browser/WebGL/native GPU test run)
- `gameplay_multiplayer`: `WAIT_INPUT` (no live match, hitreg, destruction, or networking run)
- `physical_walkability`: `WAIT_INPUT` (VW-494 / VW-496 clearances do NOT certify real character walkability or physics/collision safety)
