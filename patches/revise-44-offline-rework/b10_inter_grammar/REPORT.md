# VW-464 Rework Report (`b10_inter_grammar`)

## Status & Provenance

- **Offline contract status**: `OFFLINE_PREP_PASS` (22/22 positive + adversarial tests passing; clean pure-text patch verified via `git apply --check` and detached worktree tree-hash match).
- **Patch origin note**: Prior email `.patch` attachments are **NOT** present in this environment. This deliverable is a **clean, self-contained replacement offline patch** built from baseline commit `9b03fe4767bcee809bf2a7d79878bca23d84a215`.
- **WAIT_INPUT boundaries** (explicitly unverified offline): browser/editor interactive UI, native GPU timers / presented pixels / VRAM, live multiplayer synchronization, and production engine (`world_game.py`) gameplay integration.

## Git & Patch Manifest

| Field | Value |
| --- | --- |
| Task | `VW-464` |
| Baseline commit | `9b03fe4767bcee809bf2a7d79878bca23d84a215` |
| Baseline tree | `0738805e6b949020a3b9575502c6ccff714609ed` |
| Candidate tree | `d335d1cb47cedb2eb07ec0b291ee8fde69f8e836` |
| Patch file | `VW-464.patch` |
| Patch bytes | `181082` |
| Patch SHA256 | `e26ee9f774bd120810627b751bebab5e818d148f85caf351262a8e4c3aa5d18f` |
| `apply_check` | `PASS` |
| `applied_tree_match` | `true` |
| `existing_files_modified` | `0` |
| Manifest file | `VW-464.manifest.json` |

### Newly Added Files Only (7 files)

| Path | Bytes | SHA256 |
| --- | ---: | --- |
| `docs/research/VW-464-INTERACTIVE-GRAMMAR.md` | 11200 | `1d44ec76457698103e429d205324599e1b505f5014b4b82af52c59d48a384533` |
| `tests/test_vw_interactive_grammar_464.py` | 36802 | `559a139728158628d135d041e96ad422d525d0d2f94a9ac98bb001cbe4146410` |
| `tools/vw_interactive_grammar_464/__init__.py` | 7588 | `90352e9f9217f4693d271c52b9cf99e6f7a9dd39e906b7662cba6d344856c10f` |
| `tools/vw_interactive_grammar_464/__main__.py` | 4353 | `2503a16c9f7d5a22010df4c0e1a1888a32d6260f4c55c95173216b4710bd562c` |
| `tools/vw_interactive_grammar_464/capture_variant.mjs` | 42960 | `ec8fed9d804fae1d22daa3a6e3459660b2593a9823bac1f4ca0b71f17eba761f` |
| `tools/vw_interactive_grammar_464/contract.py` | 54392 | `575e400afe05be1c732efb58a18623cbf14fa939b7cadd342c1e6fdc89e7b2a5` |
| `tools/vw_interactive_grammar_464/session.py` | 18402 | `e6d0bf82fbc4fa83c1cb462a4b2b4415f552271b9d45226cde65d266d784e04c` |

## Defects Blocked (20:53 + 21:02 Review Notes)

1. **Real independent A1 / B / A2 captures**: Separate Node subprocesses into isolated directories. `verify_aba_captures` rejects identical dirs, symlinked dirs, hardlinked `record.json`/buffers (`st_dev`, `st_ino`), and reused `capture_id`.
2. **Real R3 full validation (never caller-hash-only)**: Every base capture (A1, B_seed17, A2) runs baseline `tools.vw_toolchain.ir_validator.validate_record_dir(..., repo_root=repo, verify_generator=True)`. Edited variants run `validate_record_dir(..., verify_generator=False)` (8-source SHA256 + git blob SHA1, DAG provenance, all 7 binary buffers, `index < vertex_count`, closed 2-manifold face bijection, normals/`aCol`/`aUv`/`aSem.{x,y,z,w}`, LOD offsets, orphan/uncovered checks, `geometry_summary`) **plus** an independent Node+Python generator and edit-replay oracle verifying every member, lot field, baked override (`aSem`/`aCol`), and `edit_receipt.json` (`dropped_silently == []`).
3. **Genuine 7-buffer geometry delta for B**: `require_all_buffers_changed=True` blocks role-only / in-memory-field-swap B runs and no-op B runs.
4. **Override preservation & explicit conflict/ambiguity tracking**: Non-conflicting overrides remain anchored across `drag_footprint`, `change_height`, and `seed=17` regeneration. Conflicts surface explicitly (`CONFLICT_MISSING_TARGET`, `CONFLICT_AMBIGUOUS_LOCATOR`, `CONFLICT_VALUE_COLLISION`) and never silently drop or guess. Explicit `local_wins`/`last_wins` policies emit audited `resolved_conflicts`.
5. **Strict adversarial input rejection**: Re-signed `index=999999`, deleted A2 member, mutated triangle winding topology, forged `building_id`, forged source bundle, fake A2 (`seed=17` or alias), empty base, all-fake record, missing target, cross-scene (`world_id`/`scene_revision`), cross-building locator, `NaN`/`Infinity`/`-Infinity` (JSON & binary `position.f32`), `bool`-as-`int`, tier-confused role (`macro`/`detail`), authority writeback (`may_write_authoritative=True` or `PHYSICS`/`AUTHORITATIVE` tokens), duplicate `op_id`, unknown keys, out-of-bounds width/height, tampered `aSem.y`, tampered `triangle_member.u32`, lost override, forged `edit_receipt.json`, and path traversal are all explicitly rejected.

## Real Capture & Demo Metrics

Environment: Linux, Node `v22.23.5`, Python `3.12.16` (CPU offline only).
Fixed source bundle SHA256 (8 unmodified files): `2f1341e4ac6e6bbb15a0a94b0d62c11138b11c6f1fd08bdb3ab033ec548a7bb0`.

### 1. Real R3 `nw_01` cross-seed A1 / B(`seed=17`) / A2 (`count=1`)

- **A1** (`seed=11`): 387 members, 9,288 verts, 4,644 tris, `record.json` = 697,900 B (`3bb9c72c22e633b39abfba5e4626b2fdffb0bf48bab9dfd6eb56386a08991b0c`), 7 buffers = 631,584 B (`position`: 111,456 B, `normal`: 111,456 B, `aCol`: 111,456 B, `aUv`: 74,304 B, `aSem`: 148,608 B, `index`: 55,728 B, `triangle_member`: 18,576 B).
- **B** (`seed=17`): 578 members, 13,872 verts, 6,936 tris, `record.json` = 1,041,319 B (`c4de17d0e8e51fbad7f1da771a8acc64611fca6b77ad0d8af3d4489d72b4f410`), 7 buffers = 943,296 B. All **7/7** buffers differ from A1.
- **A2** (`seed=11`, fresh capture): 387 members, byte-for-byte identical to A1 across `record.json` and all 7 buffers.

### 2. Real geometric width edit A1 / B(`frontage_w_delta_m=+2.0`) / A2 (`nw_01`, `seed=11, count=1`)

- **A1 / A2**: 387 members, 697,900 B, `3bb9c72c22e633b39abfba5e4626b2fdffb0bf48bab9dfd6eb56386a08991b0c`, byte-identical across all 7 buffers.
- **B**: 423 members, 10,152 verts, 5,076 tris, `record.json` = 762,704 B (`41cc4b3de430bf0b2fd3965fc0f37977bf82a7180fbf0e88077090ec378939c1`), 7 buffers = 690,336 B. All **7/7** buffers differ from A1. Z-extent expanded `[-24.592, -8.378] -> [-25.592, -7.378]`. Oracle delta: `modified=384, untouched=2, added=37, removed=1` (`nw_01/gf/front/mul2`).

### 3. Shared-template edit sessions (`seed=11, count=10`, zero per-building branches)

Current `district.mjs` contains no pitched-roof wooden cottage archetype; the second building is honestly chosen from real Tokyo city stock: narrow 4-floor `shopfront` **`nw_03`** (`7.96m × 12.55m`, 201 parts).

- **`nw_01` (`department`)**: A1 387 members (697,901 B, `aee0298cda31db56c639bc048f00d6eb062b588ef62899e6100dba5a66b58ff5`) -> S1 `+2.0m` (423 members) -> S2 `×1.15` height (`aabb_hi.y: 28.355m -> 32.584m`, `aabb_lo.y: 0.160m`) -> S3 local window override (2 overrides) -> S4 floor-2 front window override (6 total preserved overrides: 2 local + 4 floor, 0 conflicts, `d1b4f19c0412a80ab4254bb0c320678111f742e0b8ebfc46e8af1c1b35acd818`, 764,309 B) -> undo-one-step byte-exact -> undo-to-base fresh A2 byte-exact (`7/7` buffers match A1) -> reapply R1 byte-exact (`7/7` buffers match S4). Node step wall time: 240.7–290.3 ms.
- **`nw_03` (`shopfront`)**: A1 201 members (361,870 B, `637bd01dbac71db6190356db44c9dad9a0275d1f4e157e5aeb17fc4f5230b329`) -> S1 `+2.0m` (209 members: +8 added, 0 removed, 197 modified, 4 untouched) -> S2 `×1.15` height (`aabb_hi.y: 16.381m -> 18.814m`, `aabb_lo.y: 0.160m`) -> S3 local override (2 overrides) -> S4 floor-2 front override (5 total preserved overrides: 2 local + 3 floor, 0 conflicts, `e9cca19c419353b008624ddb4910a11500746f74b2741cfdd4ba8669c22fe47c`, 376,551 B) -> undo-one-step byte-exact -> undo-to-base fresh A2 byte-exact -> reapply R1 byte-exact. Node step wall time: 186.5–277.3 ms.
- **Additional generality check**: `ne_03` (`count=10`) `+2.0m` width A/B/A passed with `7/7` buffers changed.

## Test Verification

- `python3 -B -m unittest tests/test_vw_interactive_grammar_464.py -v`: **Ran 22 tests in 60.218s — OK** (exit code 0).
- `python3 -B -m tools.vw_interactive_grammar_464 --demo --out-dir /tmp/vw464_demo`: **OFFLINE_PREP_PASS** (exit code 0).
- `package_patch.py`: **apply_check=PASS, applied_tree_match=true, existing_files_modified=0**.

## Re-run Commands

```sh
python3 -B -m unittest tests/test_vw_interactive_grammar_464.py -v
python3 -B -m tools.vw_interactive_grammar_464 --demo --out-dir /tmp/vw464_demo
python3 -B -m tools.vw_interactive_grammar_464 --aba-seed --building nw_01 --seed 11 --b-seed 17 --count 1 --out-dir /tmp/vw464_seed_aba
python3 -B -m tools.vw_interactive_grammar_464 --aba-width --building nw_01 --seed 11 --count 1 --width-delta 2.0 --out-dir /tmp/vw464_width_aba
```

## Remaining `WAIT_INPUT`

- Browser / editor interactive dragging, ray-picking, gizmo UX.
- Native GPU frame timing, VRAM residency, presented pixel inspection.
- Live multiplayer collaborative edit conflict sync (not claimed by Lipp et al. 2008 or this patch).
- Production engine (`world_game.py`) collision/destruction/rendering integration.
