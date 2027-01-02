# VW-395 REWORK REPORT (`b04_lscm_uv`)

- **Task**: `VW-395` — 真实建筑 UV 连续性与成本独立对照（LSCM 离线原型）
- **Prior Patch Note**: Prior email `.patch` attachments are **NOT** present in this rework environment. This deliverable is a **clean, self-contained replacement offline patch** built directly against baseline `10a9fb36c11c9680e0d15a9a3065eeae7227d437`.
- **Baseline Commit**: `10a9fb36c11c9680e0d15a9a3065eeae7227d437`
- **Baseline Tree**: `77e8153db50ebd29e1e8df15560552b031bc1dcd`
- **Candidate Tree**: `8ecb2415d6a698f25c9a554f5cd15eed320e3588`
- **Patch File**: `VW-395.patch` (pure UTF-8 text)
- **Patch Bytes**: `151458`
- **Patch SHA-256**: `fb23610471d07bbcdee44a0312b0c6748bebcfbfe01f9714edc65c447a0b0127`
- **Manifest File**: `VW-395.manifest.json`
- **Clean-Worktree Apply Check**: `PASS` (`applied_tree_match: true`, `existing_files_modified: 0`)
- **Pinned Source Tree Hash**: `afece541285230d78ee1d089e82deadf380cd8e1179adea5d232be79adbb0563` (19 files, verified by bytes + SHA-256 + Git Blob SHA-1)

## Added Files (Strictly Scoped)

| Path | Bytes | SHA-256 |
| --- | ---: | --- |
| `docs/research/VW-395-LSCM.md` | 14070 | `915aa236f4e2c0718ccd5a106e763a2ee4cae2235bc0f86534da448ab26c9352` |
| `tests/test_vw_lscm_395.py` | 20436 | `29a1559f8d1de371c33c7bb000926d8b768815563df86356966b40a5fe7f9e04` |
| `tools/vw_lscm_395/__init__.py` | 80 | `799ede3a192c949176ecb3d63cf675ea24d1e074a1c486a016ba537a844f3de2` |
| `tools/vw_lscm_395/capture.mjs` | 15439 | `82b2fb01689e016a384fac9544b2dbbefeb1a762bf01f3529580aca4478d477c` |
| `tools/vw_lscm_395/furniture_source.py` | 7788 | `24f841bbc4597bd49938cb950c19cee83634004a495004694ac1a93dc6d9b3fb` |
| `tools/vw_lscm_395/lscm.py` | 18075 | `f435a7bfd2a5f8eba798cad9ad645708189fadbc22947d2cf147194252991b01` |
| `tools/vw_lscm_395/pipeline.py` | 29192 | `120527ab6ff5fac0f55611d65029f95a6f04692b9d1b7809c14c2e7784651a98` |
| `tools/vw_lscm_395/source_pins.json` | 4400 | `54975286ab07d3b9ba868b0e027444008560b1378c04b49f7a28958b6da005a3` |
| `tools/vw_lscm_395/verify.py` | 37080 | `271627d10feb584b1d138adc21e3b301f14f45c9d857c93097e4077608961416` |

## Review-Round Failure Closure Summary

1. **No default 1x1x1 boxes**: Executed real `10a9fb3` `bakeSector` (5 urban archetypes `nw_01`/`ne_01`/`nw_02`/`nw_03`/`nw_04` + `streetscape`), real `bakeFinish` (`finish_gable_inn_2f`, `finish_lakeside_cottage`), and real Ward interior furniture profiles (`qfront_lobby.json`, `magnet_street_shop.json`, `koen_dori_arcade.json` + `engine/ward_interiors.py` 0.4 m cell occupancy rules). Added automated uniform-bbox guard.
2. **LOD tier-local vs combined index bug fixed (Round 2)**: Resolved cumulative `tier_base` (`macro`/`detail` and `base`/`geo`/`props`), cross-checked `index[tier_base+start : tier_base+end] == lists[tier][start : end]` and `baked.memberAt({faceIndex}) == member.id`, verified single-visit triangle coverage (`missed_triangles = 0`, `duplicate_triangles = 0`, `sem_mismatches = 0` across all 38,440 triangles). Added explicit Round-2 regression unit test.
3. **Genuine independent A1 -> B -> A2**: A1 (`pid=29861`, `nonce=f79ffee4a0a110843bb7080df438cfbb`, 669.01 ms wall / 915.06 ms CPU) and A2 (`pid=30876`, `nonce=6ff05e665a49f5900936bfc92ab1fc83`, 610.95 ms wall / 861.02 ms CPU) ran as two separate Node OS subprocesses with bit-for-bit identical buffer/member/attribute digests. Float32 `-0.0` canonicalized to `+0.0` when hashing across JS/Python JSON boundary.
4. **Zero defects introduced by B (after IEEE-754 Float32 quantization)**:
   - `introduced_zero_area`: `0` (across all 38,440 triangles)
   - `relative_winding_flips`: `0`
   - `negative_area_b_packed`: `0` (preserved `up` faces with baseline A negative winding remain untouched at A: 5,104 + 274 + 546 + 348)
   - `out_of_unit_bounds_packed_verts`: `0`
   - `atlas_overlap_pairs_b`: `0` (vs same-subset A: `>=50,000` truncated in `city_5arch`, `28,332` in `finish_gable_inn_2f`, `18,323` in `finish_lakeside_cottage`)
   - `broken_continuous_edges`: `0` (out of 16,512 + 842 + 2,142 + 1,466 continuous same-role/same-normal edges in A)
   - `source_immutable_verified`: `true` (`position`, `normal`, `aCol`, `aSem`, `index` SHA-256 unchanged)
5. **Exact mutually exclusive accounting (unchanged never marked adopted)**:
   - Three.js baked totals: `3,206` members (`833` adopted [`756` clean non-up + `77` partial chart fallback], `2,373` `fallback_unsupported_role`, `0` `fallback_unchanged`, `0` `fallback_gate_rejected`).
   - Exact triangle totals: `38,440` (`8,124` `adopted_lscm_packed` == `changed_tris`, `1,542` `fallback_preserved_up_face_winding`, `314` `fallback_gate_rejected`, `28,460` `fallback_unsupported_role`).
   - Real Ward interior furniture (`10` items, `3,256` exposed verts, `1,628` tris): `source_uv_present: false`, `0` adopted / `10` `fallback_unsupported_no_source_uv` in A->B table; separate read-only exposed-quad LSCM probe `814/814` pass (`max_angle_err_deg = 6.11e-12`, `max_conformal_energy = 2.07e-27`).
6. **Complete byte accounting (including `aCol`)**:
   - Total vertex bytes: `4,613,760` (`position`: `922,752`, `normal`: `922,752`, `aCol`: `922,752`, `aUv`: `615,168`, `aSem`: `1,230,336`)
   - Total index bytes: `461,280`
   - Extra UV array bytes if coexisting alongside A: `+615,168 B` (`city_5arch`: `+489,984`, `streetscape`: `+26,304`, `finish_gable_inn_2f`: `+59,904`, `finish_lakeside_cottage`: `+38,976`)
   - Extra UV array bytes if replacing A in-place: `0 B`
   - CPU chart metadata bytes: `421,829 B`
   - Total B CPU/wall time: `25,524.42 ms` CPU / `25,867.09 ms` wall (`city_5arch`: `19,983.92 ms` / `tracemalloc` peak `18,672,796 B`)

## Notable Real Findings on `10a9fb3`

- **Door arch stone distortion in `bakeFinish`**: `inn_door_main/arch/0` (`sill`, `|n.y| = 0.901`) crosses `web/tw-buildings/finish/bake.mjs:14`'s `Math.abs(n[1]) > 0.9` threshold, causing flat XZ projection (`2.8395°` max angle error, `1.1099` conformal ratio, `0.01498` energy on `finish_gable_inn_2f`; `2.8395°` / `1.1099` / `0.01259` on `finish_lakeside_cottage`). LSCM tangent-plane unfolding reduced these to `0.0080° / 1.0002 / 2.38e-8` and `0.0041° / 1.0001 / 2.26e-8` respectively (with `sparse_pcg` solving the largest 28-tri and 20-tri wall charts).
- **Coplanar corner column overlap caught & reverted**: `intra_chart_overlap` rejected `56` city charts (`224` tris, e.g. `nw_01/main/front/cornerL` overlapping `nw_01/main/left/cornerR` on `x = -11.4`), `14` `finish_gable_inn_2f` charts (`60` tris), and `7` `finish_lakeside_cottage` charts (`30` tris), automatically reverting them to A.

## Per-Domain Breakdown

| Domain | Members | Verts | Tris | Packed Tris | Adopted (clean/partial) | Angle Err A->B (deg) | Overlap B / A | Broken Edges | B CPU ms | Peak Alloc B |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | ---: | ---: | ---: |
| `city_5arch` | 2552 | 61248 | 30624 | 6336 | 656 (600/56) | `3.72e-13 -> 0.000854` | `0 / >=50000 (trunc)` | 0 | 19983.92 | 18672796 |
| `streetscape` | 137 | 3288 | 1644 | 0 | 0 (0/0) | `0.0 -> 0.0` | `0 / N/A` | 0 | 7.91 | 342877 |
| `finish_gable_inn_2f` | 313 | 7488 | 3740 | 1144 | 114 (100/14) | `2.8395 -> 0.0080` | `0 / 28332` | 0 | 3573.86 | 2877949 |
| `finish_lakeside_cottage` | 204 | 4872 | 2432 | 644 | 63 (56/7) | `2.8395 -> 0.0041` | `0 / 18323` | 0 | 1958.26 | 1579335 |

## Verification Result

- `python3 -B -m tools.vw_lscm_395.pipeline --root . --seed 11 --out .../benchmark_report.json`: **EXIT 0**
- `python3 -B -m unittest discover -s tests -p test_vw_lscm_395.py -v`: **Ran 19 tests in 45.059s — OK** (3 synthetic LSCM math, 3 real A1->B->A2 + furniture positive tests, 13 negative counterexamples including Round-2 LOD offset regression, missing `aCol`, fake hashes, reused A1/A2, empty, NaN/Inf, identical/zero UV, unchanged-marked-adopted, source mutation, zero-area, winding flip, broken edge, default 1x1x1 box guard).
- `package_patch.py`: **EXIT 0** (`apply_check: PASS`, `applied_tree_match: true`, `existing_files_modified: 0`).

## Honest External Gates

- **Offline CPU geometry/UV/cost/counterexample pre-acceptance**: `PASS`
- **Real browser same-camera A/B/A pixel inspection**: `WAIT_INPUT`
- **Native GPU timers & VRAM delta**: `WAIT_INPUT`
- **Live deathmatch playtest**: `WAIT_INPUT`
- **Production code / authoritative state / git push**: `NOT_MODIFIED` / `NOT_PUSHED`
