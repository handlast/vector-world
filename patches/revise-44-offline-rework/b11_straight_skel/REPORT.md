# REVISE Batch `b11_straight_skel` Report (VW-475 / VW-478 / VW-479 / VW-480)

- **Status**: `OFFLINE_PREP` (all 4 tasks reworked, independently tested, and packaged as standalone pure-text offline patches; prohibited from direct merge to production)
- **Fixed baseline**: `9b03fe4767bcee809bf2a7d79878bca23d84a215` (`handlast/vector-world`), baseline tree `0738805e6b949020a3b9575502c6ccff714609ed`
- **Prior attachment notice**: Prior email `.patch` attachments are NOT present in this environment. All four deliverables are clean, standalone replacement pure-text offline patches generated directly from baseline `9b03fe4767bcee809bf2a7d79878bca23d84a215`.
- **Isolation verification**:
  - `CROSS_IMPORT_CHECK=PASS` (zero imports between `vw_straight_skeleton_{475,478,479,480}`)
  - `TRACKED_FILES_CLEAN=PASS` (`existing_files_modified: 0` for all 4 patches)
  - All 4 patches passed `git apply --check`, `git apply`, and `applied_tree_match == true` on clean detached worktrees in `package_patch.py`.
  - No edits made to `/home/antigravity/handlast/vector-world` or `agent-briefs`; no `git push` / `gh` / subagent spawning.

## 1. Packaged Artifacts (SHA-256, Bytes, Candidate Trees)

| Task | Patch File | Bytes | Patch SHA-256 | Candidate Tree | Files | Apply Check | Existing Modified |
| --- | --- | ---: | --- | --- | ---: | --- | ---: |
| `VW-475` | `VW-475.patch` | `80353` | `ebb35f7794696c500d45e27e38c676375a9424115043f8ef4475c1d6381c9872` | `4f3d3d439375774913a7876349f86d3aaa9d5c49` | 7 | `PASS` | `0` |
| `VW-478` | `VW-478.patch` | `68753` | `fc75324a90f9664dfb9ce14ca6dafca52762054a37508c9a9ff451b7fcd1f967` | `839b3032994f132be84f54147fc0fa57f556e7a3` | 7 | `PASS` | `0` |
| `VW-479` | `VW-479.patch` | `53248` | `4a5149b2458558286059298c4ff32ae4fe2d3550f66eadec99aca01751b3e4e0` | `b624ed36363b7bcf0c93a03807dccf239cdc5c87` | 5 | `PASS` | `0` |
| `VW-480` | `VW-480.patch` | `95362` | `378affc78db923b2c28705f4ac60c3c6dbc55df6d0d90902f02f7acd6c816657` | `843c749f2d55eddf284cb1a710df0105f74ca644` | 6 | `PASS` | `0` |

Corresponding manifests (`VW-475.manifest.json`, `VW-478.manifest.json`, `VW-479.manifest.json`, `VW-480.manifest.json`) are saved alongside the patches in this directory.

## 2. Combined Test Suite Result

Command:
```bash
python3 -B -m unittest tests/test_vw_straight_skeleton_475.py tests/test_vw_straight_skeleton_478.py tests/test_vw_straight_skeleton_479.py tests/test_vw_straight_skeleton_480.py -v
```
Result: **`Ran 37 tests in 8.040s — OK`** (100% pass: 11 in VW-475, 8 in VW-478, 8 in VW-479, 10 in VW-480).

## 3. Per-Task Rework Summary & Exact Offline CPU Metrics

### VW-475 — Reflex Split Events & Connected Straight Skeleton
- **2026-12-25 REVISE defects fixed**: L/T/U disconnected skeletons (`V−E = 3/4/4`), empty events, negative/non-monotonic times, invalid provenance, outside vertices, and crossing edges are now all rejected fail-closed by `tools/vw_straight_skeleton_475/verifier.py`.
- **Fresh CLI run** (`python3 -B -m tools.vw_straight_skeleton_475 .`, 25 repeats, `mean_solve_p50_ms = 0.6299`):
  - All 13 cases (`rect_10x6`, `square_6x6`, `L_symmetric`, `L_asymmetric`, `T_symmetric`, `T_asymmetric`, `U_symmetric`, `U_asymmetric`, `narrow_slot`, `slanted_concave`, plus real `9b03fe4` footprints `lakeside_cottage`, `gable_inn_2f`, `nw_01_flat_roof_seed11`) return `status=PASS`, `connected_components=1`, `euler_v_minus_e=1`.
  - Key timings (p50 / p95 / verify ms): `L_symmetric` `0.4935 / 2.8574 / 1.1916`, `L_asymmetric` `0.6034 / 0.9080 / 1.6002` (1 split), `T_symmetric` `0.8375 / 2.3757 / 1.8634` (1 split), `T_asymmetric` `1.0721 / 1.9236 / 2.4297` (2 splits), `U_symmetric` `0.7597 / 1.5576 / 2.0376`, `U_asymmetric` `1.1771 / 2.5256 / 3.1280` (2 splits), `narrow_slot` `1.2247 / 4.6107 / 2.7896` (2 splits), `slanted_concave` `0.8337 / 1.0194 / 1.6098` (1 split).
  - Max area error: `2.842170943040401e-14` (`nw_01_flat_roof_seed11`); `0.0` on all synthetic L/T/U cases.

### VW-478 — Face/Material/Member Contract & 7-Buffer Validator
- **2026-12-25 REVISE defects fixed**: `tools/vw_straight_skeleton_478/validator.py` rejects NaN/Inf/bool positions & normals, non-unit/flipped normals, out-of-bounds/negative/fractional indices & `triangle_member` & `index_range`, fractional/unknown `aSem.x` semantics, role/semantic mismatch, degenerate/duplicate/LOD-overlapping/dropped triangles, non-manifold shells, wrong/out-of-range UVs & colors, fake source/bundle hashes, fake IDs, tampered `aSem.y` seed, and illegal authoritative/physics write claims.
- **Fresh CLI run** (`python3 -B -m tools.vw_straight_skeleton_478 .`):
  - `real_city_nw01_roof_7buf`: 20 members, 0 oblique, 480v / 240t, `258.621 ms`, PASS, `lattice_adapter=UNSUPPORTED`.
  - `real_rural_lakeside_cottage`: 7 members, 2 oblique, 156v / 76t, `160.918 ms`, PASS, `lattice_adapter=UNSUPPORTED`.
  - `real_rural_gable_inn_2f`: 7 members, 2 oblique, 156v / 76t, `175.820 ms`, PASS, `lattice_adapter=UNSUPPORTED`.
  - `generated_hipped_lakeside_footprint`: 7 members, 4 oblique, 156v / 76t, `39.717 ms`, PASS (`rotated_0_73rad_ok=true`), `lattice_adapter=UNSUPPORTED`.
  - Source bundle SHA-256: `city=8b6f73a5e31ad2b040e5e922d6941f9fabcbfb9982962890a9d9b1fae73019fb`, `rural=aa4f8548a17c7f66b92a18698e245c6bd402b3f48e33a1e2f0a57468fbc45622`.

### VW-479 — Roof Edits, Full 3D Change Detection & Persistent Identity
- **2026-12-25 REVISE defects fixed**: `tools/vw_straight_skeleton_479/roof_editor.py` binds `pitch`, `eave_y`, `tile_pitch_m`, canonicalized wall loop, 3D vertices, 3D normals, `area_3d`, `max_rise`, `slope_length`, `tile_course_count`, cover member IDs, and 3D skeleton edges into every face hash and `state_hash`. Changing pitch `0.5 -> 0.8` updates `state_hash`, marks all 4 faces modified (`0` preserved), and flags all 8 cover members for rebind.
- **Fresh CLI run** (`python3 -B -m tools.vw_straight_skeleton_479 .`, 20 repeats):
  - `cottage_pitch_0.5_to_0.8`: `state_hash_changed=true`, `preserved=0`, `modified=4`, `rebind_covers=8`, `member_count_next=13`, `full_rebuild p50/p95 = 0.5326 / 0.6382 ms`, `diff_check p50/p95 = 0.0186 / 0.0347 ms`.
  - `L_wing_drag_east_12_to_16`: `state_hash_changed=true`, `preserved=3`, `modified=3`, `rebind_covers=6`, `member_count_next=20`, `full_rebuild p50/p95 = 0.9805 / 1.2023 ms`, `diff_check p50/p95 = 0.0201 / 0.0231 ms`.

### VW-480 — Independent Geometric A1 → B → A2 Acceptance
- **Completed in this resumption**: Strengthened `tools/vw_straight_skeleton_480/independent_verifier.py` (fixed unreachable `UNSUPPORTED_HOLES` ordering, added repo-root path-traversal check, footprint duplicate/self-intersection check, `triangle_member` & `members` oracle comparison for real roofs, full node/edge/event provenance & timestamp binding, leaf/interior degree checks, exact 3D face normal verification, world-meter UV edge-length check, `aSem.x == 3` check, per-face projected area check, `15×15` interior grid coverage check against overlap+gap cancellation, `buffers` object-sharing & `track` mismatch checks in `verify_aba_triple`); authored full `tests/test_vw_straight_skeleton_480.py` (10 test methods covering all positive tracks and negative counterexamples) and `docs/research/VW-480-STRAIGHT-SKELETON.md`.
- **Fresh CLI run** (`python3 -B -m tools.vw_straight_skeleton_480 .`, total `1981.85 ms`):
  - `city_flat_roof_aba` (`nw_01` seed `11 -> 17 -> 11`, `480/240 -> 504/252 -> 480/240`): `hash_a1 == hash_a2 = 02ac192b3ae508149701449648b6044e7e48723a98914a0aa872acfd7f4af018`, `hash_b = 42d494291b8ab6080e41622899b9524218496fa4dc158e51310f91ecaba40ac6`, `PASS`.
  - `rural_pitched_roof_aba` (`lakeside_cottage@11 -> gable_inn_2f@11 -> lakeside_cottage@11`, `156/76` each): `hash_a1 == hash_a2 = 291ff74e9487369f0040e26cef647562d1b6a54758e1173ff040e7a2da0ae0f1`, `hash_b = 5f4934591f4ba419178ee605453766abbe781f71b3993e216a0ed752ad6fa889`, `PASS`.
  - `skeleton_lakeside_pitch_aba` (real `lakeside_cottage` footprint, pitch `0.5 -> 0.8 -> 0.5`, `18/6`, `196` grid samples): `hash_a1 == hash_a2 = d66ef9d0f548c76be301a4d8dd536092ac1cd396ee0818a1a0d372a324a60704`, `hash_b = ac4ce5570d1b077ed5706f2b26ebb7b7def6b0d5408686e1a907e60b509046f5`, `PASS`.
  - `oblique_convex_pentagon` (`pitch=0.6`): `V=8, E=7, V−E=1, comps=1, events=3, area=58.625/58.625, grid=154, 27v/9t`, `PASS`, SHA `a5e4550ab35aa7e6297bd1d14ee75dd36d660902a34ffd6fdea7a85ec06fff44`.
  - `L_asymmetric_concave` (`pitch=0.55`): `V=10, E=9, V−E=1, comps=1, events=6 (incl. reflex_split), area=73.0/73.0, grid=132, 36v/12t`, `PASS`, SHA `65961ccefaee9d6bd77cd04c862520bc9303df8dfc2ff4cff806bfce0f2d1104`.
  - Source bundle SHA-256: `city=2f1341e4ac6e6bbb15a0a94b0d62c11138b11c6f1fd08bdb3ab033ec548a7bb0`, `rural=c00b0f476eed725039bf4f8169daf6cb343aa41cad9991b7f47a442c0dfcfb30`.
  - Adversarial counterexamples verified rejected: 100m X/Y/Z translations, flipped winding, duplicate faces, dropped triangles, fake source/bundle/member metadata, path traversal, tampered `triangle_member`, fake `10x6` footprint, flat/pitched mismatch, holes, CW winding, self-intersection, empty/negative/non-monotonic/tampered event times, unknown event `node_id`, disconnected skeleton, empty `source_edges`, tilted slope normal, broken shared ridge, UV drift, wrong semantic, NaN position, reused A1-as-A2 (same instance, shared `buffers` dict, duplicate `run_id`), `NO_OP_B`, `ROLLBACK_MISMATCH`, and `TRACK_MISMATCH`.

## 4. Honest `WAIT_INPUT` Boundaries (Offline Pre-Acceptance Only)

All results above are **offline CPU verification** against fixed baseline `9b03fe4767bcee809bf2a7d79878bca23d84a215`. The following remain explicitly **`WAIT_INPUT` (untested)**:
- Interactive player free-build roof/wall editing UI & editor display preview
- WebGL browser rendering preview & pixel/visual review
- Native GPU hardware performance & shading parity
- Production collision/physics/destruction authoritative geometry
- Multiplayer networking & replication sync
