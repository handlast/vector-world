# Batch `b05_trans_val` REVISE Report (VW-419, VW-420, VW-423, VW-424)

- **Baseline Commit**: `10a9fb36c11c9680e0d15a9a3065eeae7227d437` (`handlast/vector-world`)
- **Baseline Tree**: `77e8153db50ebd29e1e8df15560552b031bc1dcd`
- **Isolated Clone**: `/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/c4b17d83-bc30-4419-a304-bd77916dd605/scratch/clones/b05_trans_val`
- **Output Directory**: `/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/c4b17d83-bc30-4419-a304-bd77916dd605/scratch/rework_out/b05_trans_val`
- **Toolchain**: Python 3.12.16 (stdlib only; `numpy` not installed), Node.js v22.23.5
- **Scope**: `OFFLINE_PREP` / `BOUNDED_DOMAIN_ONLY` (not a formal global proof; zero modifications to existing baseline/production files; zero cross-imports between sibling VW-419/420/423/424 packages).
- **Prior Attachments Note**: Prior email `.patch` attachments were **NOT** present in this workspace. All 4 patches are clean, self-contained replacement offline patches built directly from baseline `10a9fb36c11c9680e0d15a9a3065eeae7227d437`.

## 1. Packaged Artifacts Summary

| Task | Patch File | Bytes | Patch SHA-256 | Candidate Tree | Apply Check | Tree Match | Existing Modified |
| --- | --- | ---: | --- | --- | --- | --- | ---: |
| VW-419 | `VW-419.patch` | 87467 | `62dabf0a5423fa569a2fd3d27736f3b71d148d028658791061a29081cfba20b0` | `5ab65ab637abb2a7cacad3b06ce03ec859742b2f` | PASS | True | 0 |
| VW-420 | `VW-420.patch` | 56532 | `c4e0fd5bc52f50ee10824d22f30951e62f82a1ac77369c8dc0f7c5c80e35730a` | `93a89ee54abe14464c68d789c148a82a13f0b479` | PASS | True | 0 |
| VW-423 | `VW-423.patch` | 45525 | `3d873c61572eef114fd96449566aad982a5bada3cdd6a322527c78246fa6bf0c` | `7de0d08055560b2e625b26fff575eb1945edbff7` | PASS | True | 0 |
| VW-424 | `VW-424.patch` | 47954 | `aa644bab0cca4b8ba59ff0c1de8eeede3ed068044431491a1922667c1116de0d` | `d8585b83be0d02a4c5afad16c5a39d0d46b4b81f` | PASS | True | 0 |

Each task also has its corresponding `<TASK>.manifest.json` in this directory.

## 2. Rework Fixes & Verification Evidence

### VW-419 — Bounded Domain & Evidence Contract
- **Files added (6)**: `tools/vw_translation_validation_419/{__init__,__main__,contract,oracle}.py`, `tests/test_vw_translation_validation_419.py`, `docs/research/VW-419-TRANSLATION-VALIDATION.md`
- **Fixes addressed**:
  - Verifies real on-disk content, exact bytes, lowercase 64-hex SHA-256, 40-hex git blob SHA-1, and AST/JS-export symbol presence for all 4 pinned baseline sources (rejects 0-byte fake sources, missing symbols, tampered digests).
  - Enforces strict `^[0-9a-f]{64}$` / `^[0-9a-f]{40}$` hex regex (rejects non-hex, uppercase, spaces/newlines, `list`/`None`/`int`).
  - Closed allowlist of 4 real pass IDs (`lattice_shape_compile`, `vec1_env_delta_pack`, `vec1_snapshot_gate`, `typed_shape_eye_read_page`) and closed domain schemas with strict `type(v) is int` (no `bool`-as-`int`), recursive finite-number check (no `NaN`/`Inf`), no unknown limits, no empty domains, no unsupported shape/transform kinds.
  - Enforces strict verdict consistency: rejects `VERIFIED` with counterexamples, `checked_count=0`, `passed!=checked`, `unknown/rejected/untested > 0`, `budget_exhausted=True`, `timeout_exceeded=True`, `static_source_only`, or `global_proof=True`; rejects duplicate pass/counterexample IDs and self-reported mismatches against `recomputed`.
  - Runs real read-only probes on baseline entries; honestly reports `vec1_env_delta_pack` as `WAIT_INPUT` (`missing_runtime_dependency:numpy`, `static_source_only`, `checked_count=0`, `untested_count=1`) instead of faking `VERIFIED`.
- **Measured CLI output** (`python3 -B -m tools.vw_translation_validation_419 --repo .`, stdout 7408 B):
  - `validation`: `VALID_CONTRACT` (`ok=True`)
  - `lattice_shape_compile`: `VERIFIED` (`live_baseline_probe`, 7/7, in 817 B / `5e82e9bc62957666…`, out 430 B / `677a24ae8ce02c29…`, 1.4308 ms)
  - `vec1_env_delta_pack`: `WAIT_INPUT` (`static_source_only`, in 10099 B / `b9d42501a46bdb06…`, out 62 B / `c7aa138ca40e7ca5…`, 0.3425 ms)
  - `vec1_snapshot_gate`: `VERIFIED` (`node_harness_non_browser`, 8/8, in 15006 B / `aaef4380d21d6121…`, out 207 B / `b4f1e55b857442dd…`, 79.6624 ms)
  - `typed_shape_eye_read_page`: `VERIFIED` (`node_harness_non_browser`, 4/4, in 6504 B / `3b2214dd2d884d13…`, out 110 B / `eacabf683608f1fb…`, 88.3634 ms)

### VW-420 — Lattice Shape Rotation/Mirror Bounded Equivalence
- **Files added (6)**: `tools/vw_translation_validation_420/{__init__,__main__,oracle,validator}.py`, `tests/test_vw_translation_validation_420.py`, `docs/research/VW-420-TRANSLATION-VALIDATION.md`
- **Fixes addressed**:
  - Independent pure-integer oracle (zero imports from `vector_structure_shapes`, zero floating point) with SO(3) matrix integrity checks (`det=1`, `R^T R = I`), exact anchor normalization (`shift = origin - min(transformed)`), and exact integer inverse recovery.
  - Compares candidate output records against the **independent target** (not self-comparison), checking exact cells set/length/sorting/uniqueness, strict `int` coords, anchor, `cell_bounds`, `boundary_faces`, `member_id`, `material`, `anchored` (`bool`), `kind`/`size`/`turns`/`mirror`/`wall`/`door`.
  - Rejects `bool`-as-`int`, `float`/`NaN`/`Inf`, string `mirror`/`door`, int `mirror`, cubic `beam`/`panel`, narrow `frame`, `32769` cells, and `10**20` overflow; tests `MAX_BOX_CELLS=32768` boundary, `contact_faces`, overlap rejection, `physical_bounds` exactness, and budget exhaustion -> `UNKNOWN` (caught and fixed an initial `UNKNOWN` vs `REFUTED` priority bug).
- **Measured CLI output** (`python3 -B -m tools.vw_translation_validation_420 --repo .`, stdout 7686 B):
  - `verdict`: `VERIFIED`, `checked_cases=806/806` (incl. 88 real repo member poses from `data/VW-161-design-import-samples.json` and `engine/vector_viaduct.py`; `vector_viaduct.deck(0,0)` produced 110 unique pieces)
  - `inverse_roundtrip_ok=806/806`, `brace_connected_ok=132/132`
  - `max_box_cells_32768_ok=True`, `contact_faces_ok=True`, `overlap_rejected=True`, `physical_bounds_ok=True`
  - `negative_domain_probes=21/21`, `mutation_checks=12/12` (1 control + 11 mutations caught)
  - `input_sha256`: `e20aa0b10ee3f80ad421e2a45001fa89bd5f8fde9af31db128ee546877ff3f38`, `cpu_ms=798.3`

### VW-423 — Scene JSON & VEC1 Commit State Machine Bounded Validation
- **Files added (6)**: `tools/vw_translation_validation_423/{__init__,__main__,node_harness.mjs,validator.py}`, `tests/test_vw_translation_validation_423.py`, `docs/research/VW-423-TRANSLATION-VALIDATION.md`
- **Fixes addressed**:
  - Parses real VEC1 binary payloads and invokes real `web/arena/vec1_scene_snapshot_gate.js` (`ArenaSceneFrames`, `vectorFrameHeader`, `isCompleteVectorSnapshot`) via Node.js against both real baseline assets: `lakeside_cottage.vec1` (360 cells, 6504 B) and `gable_inn_2f.vec1` (471 cells, 8502 B).
  - Rejects truncated `-1B`, corrupted magic (`0x32434556`), trailing `+1B`, short `<24B` header, unknown flag bits, invalid full/delta headers, `MAT1024` without `MAT16`, `MAT16` without material bits, and short material tails.
  - Strict pairing schema rejects non-hex/space/uppercase/`list` hashes (never throws `TypeError`), `bool` revision/tick/generation/conn_id, cross-scene duplicate payloads, stale full-frame epochs, and mismatched bytes hashes.
  - Preserves legitimate FSM paths: scene switch `tick 20→1`, same-tick `expectRestart()`, tick rollback, Ward `ward-rectangle-v1` generation hold, `reconnect()` cancellation, binary-first `earlyFullFrame`, and JSON-only (`vectorMode=false`).
- **Measured CLI output** (`python3 -B -m tools.vw_translation_validation_423 --repo .`, stdout 4078 B):
  - `verdict`: `VERIFIED`, `packets_checked=22` (0 mismatches), `sequences_checked=2811` (0 mismatches, exhaustive lengths 1–4 + 11 targeted length-5 traces), `schema_checks=13/13`, `mutation_check`: `buggy_reconnect_stale_commit` detected=`True`
  - `input`: 732957 B (`eac192e6ab5407ba2a79794f3bf10e16c6ab191c8a508bbd58d1c3716fc0707f`), `output`: 1245921 B (`001a84f93ae1e133f631a153101ac959758d1f46897ee797ab9db68b27de5b05`), `cpu_ms=177.898`

### VW-424 — Eye Projection Records & Pagination Bounded Lossless Validation
- **Files added (6)**: `tools/vw_translation_validation_424/{__init__,__main__,node_harness.mjs,validator.py}`, `tests/test_vw_translation_validation_424.py`, `docs/research/VW-424-TRANSLATION-VALIDATION.md`
- **Fixes addressed**:
  - Consumes real raw `makeShapeEye` / `readBatch` / `page` output directly (no invented `id`/`capture_id` required inside individual records; metadata lives on page envelope).
  - Runs real `web/arena/typed_shape_eye.js` in Node.js on decoded `lakeside_cottage.vec1` (360 real cells, 6504 B), plus `box` (CJK UTF-8, negative coords, `yaw=π/4`, float32 `Math.fround`, invalid row), flattened+framed `scalar`, and `fracture` triangles.
  - Verifies lossless full read (`maxBytes=1024`: 360/360 across 180 pages, max 927 B), genuine `maxItems=8` truncation (`TRUNCATED_LOSSY`, `ok=False` when lossless required, 8/360 across 4 pages), expired capture ID rejection, `not_observed`/`unavailable` -> `UNKNOWN`, and invalid box row -> `PARTIAL_INVALID` (`ok=False`, fixed classification priority bug).
  - Rejects 10/10 mutations: position `999`, negative size, material `9000` & `bool`, mixed frame `id`/`scene`, truncation claimed lossless, reversed pages, duplicate cursor, oversized page (> `maxBytes`), empty intermediate page, forged `pixels='visible'`, and omitted record.
- **Measured CLI output** (`python3 -B -m tools.vw_translation_validation_424 --repo .`, stdout 6049 B):
  - `verdict`: `VERIFIED`, `output`: 183001 B (`5e4e44405e55cb1a688619de3c81d9c4140ed03d2059f27c698f77d9d82e7b28`), `cpu_ms=418.559`
  - `cottage_full`: `VERIFIED_LOSSLESS` (360/360, 180 pages, max 927 B)
  - `cottage_cap8_lossless`: `TRUNCATED_LOSSY` (`ok=False`, 8/360, 4 pages, max 919 B)
  - `expired_capture_rejected`: `True`; `not_observed`/`unavailable`: `UNKNOWN`/`UNKNOWN`
  - `box_capture`: `VERIFIED_LOSSLESS` (16/16, 6 pages, max 995 B); `box_invalid_row`: `PARTIAL_INVALID` (`ok=False`, 15/16, `invalid=1`)
  - `scalar_flat_framed`: `VERIFIED_LOSSLESS` (3/3, 1 page, max 1098 B); `fracture_capture`: `VERIFIED_LOSSLESS` (2/2, 1 page, max 748 B)
  - `page_bounds_checks`: 4/4; `mutation_checks`: 10/10
  - `page_budget_sweep` (`box`, UTF-8 bytes): `1024->3(995B)`, `1536->6(1500B)`, `2048->9(1998B)`, `3072->15(2986B)`, `4096->16(3154B)`, `8192->16(3154B)`

## 3. Verification Commands & Results

```bash
# Baseline existing tests (all green)
node --test web/tests/vec1_scene_snapshot_gate.test.mjs web/tests/typed_shape_eye.test.mjs  # 10/10 pass
PYTHONPATH=engine python3 -B -m unittest engine/test_vector_structure_shapes.py -v          # 9/9 ok

# Rework standalone unittest suites (all green)
python3 -B -m unittest -v \
  tests.test_vw_translation_validation_419 \
  tests.test_vw_translation_validation_420 \
  tests.test_vw_translation_validation_423 \
  tests.test_vw_translation_validation_424
# Result: Ran 20 tests in 2.171s — OK

# Cross-import isolation check
rg -n "vw_translation_validation_" tools/vw_translation_validation_*
# Result: NONE

# Clean baseline check
git diff --stat  # empty (0 tracked files modified)
```

## 4. Honest `WAIT_INPUT` Boundaries

- **Browser / WebGL2 / GPU / Pixels**: Not executed. Non-browser Node.js harnesses were used for `vec1_scene_snapshot_gate.js` and `typed_shape_eye.js`. Real screen pixels, occlusion, support, walkability, and room enclosure remain `unknown` / `WAIT_INPUT`.
- **Live WebSocket / Playtest / Combat**: Not executed (`WAIT_INPUT`).
- **Missing `numpy` Runtime**: `engine/vec1_environment_delta.py` (VW-419 runtime probe) and `engine/bonded_structure.py` / `engine/shibuya_bonded_buildings.py` (VW-420 direct import) require `numpy`, which is not installed in this stdlib Python environment (`WAIT_INPUT`).
- **Global Proof Non-Claim**: All four tasks strictly report `BOUNDED_DOMAIN_ONLY` / `global_proof: false`.
- **Production Integration**: None performed; patches add only offline files under `tools/`, `tests/`, and `docs/research/`.
