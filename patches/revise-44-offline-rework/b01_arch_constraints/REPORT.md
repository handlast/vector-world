# Batch `b01_arch_constraints` — REVISE Rework Report

> **Important provenance note**: Prior email `.patch` attachments (which earlier R3/17:31 review notes referenced against `10a9fb36`) are **not present** in this environment. All three deliverables below are clean, self-contained, standalone replacement offline patches built strictly from the repository baseline `7a505ccd74d3570e982eacd9a4bc7ee198f22bf1` (baseline tree `7a696376d99f1b9769154c491538d8d9df3795bc`).
>
> **Isolation & safety**: Zero production files modified (`existing_files_modified = 0`), zero cross-task imports (each patch applies and passes tests independently on `7a505cc`), zero pushes/PRs, zero subagents spawned. `/home/antigravity/handlast/vector-world` and `agent-briefs` were never touched.

---

## Summary Table

| Task | Offline Status | Runtime Status | Baseline SHA | Candidate Tree | Patch File | Bytes | SHA256 | Unit Tests |
|---|---|---|---|---|---|---:|---|---|
| **VW-178** | `OFFLINE_PREP_REWORKED` | `WAIT_INPUT` | `7a505ccd74d3570e982eacd9a4bc7ee198f22bf1` | `78633271572ff317212dfd25098e6e60a2bb381c` | `VW-178.patch` | `100923` | `e46d5fd2192f15cf5094381d845e097fa93b64b220a6382b849ca722f4aa82a2` | `10/10 OK` (5 pos + 27 neg) |
| **VW-181** | `OFFLINE_PREP_REWORKED` | `WAIT_INPUT` | `7a505ccd74d3570e982eacd9a4bc7ee198f22bf1` | `51fc973917698eb7f35418a15e9c0aad2bba9ea8` | `VW-181.patch` | `74118` | `f22722ce1bb728414b674ec0c0b18691e00a052a3e98c017e2ac83c97590b05e` | `10/10 OK` (6 seq + 19 neg) |
| **VW-182** | `OFFLINE_PREP_REWORKED` | `WAIT_INPUT` | `7a505ccd74d3570e982eacd9a4bc7ee198f22bf1` | `5beaa639bf5ec629af94bd8ea08702974556607c` | `VW-182.patch` | `73855` | `042f53b84c6edb0edbcfe72bb04b60b5ccfcc51a1924bc2a0212f4b0138fc630` | `6/6 OK` (6 pos + 14 neg + 60 prop trials) |

All three patches passed `package_patch.py` verification in clean detached temporary worktrees (`apply_check: "PASS"`, `applied_tree_match: true`, pure UTF-8 text, zero binary blobs, zero bytecode).

---

## VW-178｜多层室内布局、楼梯与通行契约

- **Status**: `OFFLINE_PREP_REWORKED` (runtime: `WAIT_INPUT`)
- **Files added (6)**:
  - `tools/vw_interior_circulation_178/__init__.py`
  - `tools/vw_interior_circulation_178/__main__.py`
  - `tools/vw_interior_circulation_178/validator.py`
  - `tools/vw_interior_circulation_178/fixtures.py`
  - `tests/test_vw_interior_circulation_178.py`
  - `docs/research/VW-178-INTERIOR-CIRCULATION.md`
- **Repo grounding**: `engine/ward_interiors.py` (`CELL = 0.4`), `engine/room_furniture_planner.py` (clearances `1.2–1.6 m`), `engine/world_game.py` (`PLAYER_RADIUS = 0.55`, `EYE_HEIGHT = 1.72`), `engine/web_movement.py` (`_MAX_STEP = 0.6`, `height = 1.8`), `engine/voxel_scale_tiers.py` (byte `17 = 0.4 m`).
- **Verification commands & results**:
  - `python3 -B -m unittest tests/test_vw_interior_circulation_178.py -v` → **10/10 OK** (`0.021s`)
  - `python3 -B -m tools.vw_interior_circulation_178` → `all_ok: true` (**5** positive fixtures `OFFLINE_CONTRACT_PASS`, **27** negative fixtures `REJECT` matching expected error codes)
- **Defects fixed & counterexamples verified**:
  - **R1**: Rebuilt 5 valid fixtures meeting full thresholds (`POS-OFFICE-CORE-3F`, `POS-MEZZANINE-2F` with 17×0.4=6.8 m run, `POS-WORKSHOP-L-2F` with 15.36 m² > 7.2 m², `POS-MIXED-RETAIL-RES-3F`, `POS-OPEN-OFFICE-2F`); turned 2 m switchback, 6 m straight mezzanine, and 4.32 m² L-stair into failing negatives. Reachability recomputed strictly via BFS over validated geometry (self-reported `reachable`/`graph`/`width_m`/`declared_width_m` ignored and logged in `ignored_self_reports`).
  - **R2**: Rejected 22-riser switchback `3.2×3.2 = 10.24 m² < 14.08 m²`, `0.121×64 m` L-stair, unknown `stair_type`, stair 100 m outside footprint, negative `slab_thickness_m`, overlapping level elevations, and upper-floor fake exterior doors.
  - **R3**: Rejected `0.01×0.01` door claiming `1.6 m`, empty doors list, disconnected/floating corridor, tiny `0.01×0.01` distant landing, fractional `16.9` risers, reversed shaft levels (`2 → 0`), outdoor furniture, overlapping zones, underground fake exterior door, `NaN` zone bounds, and missing `bounds_xz` (zero crashes).
  - **R4**:
    - Interior door referencing nonexistent zone → `UNKNOWN_ZONE`
    - Stair disconnected from `from_zone` → `STAIR_NOT_CONNECTED_TO_FROM_ZONE`
    - Missing `landings` → `MISSING_LANDING`
    - Valid shaft levels but shaft 100 m outside building → `SHAFT_OUT_OF_FOOTPRINT` (also checks per-level zone contact `≥ 1.2 m` via `SHAFT_DISCONNECTED_LEVEL`)
    - Door width `0.01 m` with perpendicular depth `1.6 m` self-reporting `width_m=1.6` (both exterior & interior, plus spoofed `wall_axis="z"`) → door clear width is computed strictly along the true host boundary segment, never `max(dx, dz)`, reporting `DOOR_WIDTH_TOO_NARROW` even when wall thickness also fails
    - Vertical-span stair overlap separation allows legitimate stacked core stairs (`0→1` and `1→2`) while catching same-span flight collisions and same-floor landing collisions.
- **Honest `WAIT_INPUT` boundaries**: real 3D floor slab openings/cutouts, 3D tread/riser collision & headroom, active elevator car transport, live Ward `92,000`-slot registration, GPU preview, and `/playtest` traversal.

---

## VW-181｜建筑编辑交互与实时约束反馈

- **Status**: `OFFLINE_PREP_REWORKED` (runtime: `WAIT_INPUT`)
- **Files added (6)**:
  - `tools/vw_editor_feedback_181/__init__.py`
  - `tools/vw_editor_feedback_181/__main__.py`
  - `tools/vw_editor_feedback_181/editor.py`
  - `tools/vw_editor_feedback_181/fixtures.py`
  - `tests/test_vw_editor_feedback_181.py`
  - `docs/research/VW-181-EDITOR-FEEDBACK.md`
- **Repo grounding**: `engine/voxel_scale_tiers.py` (`ENV_MAX_SCALE = 6.0`, byte `17 = 0.4 m`), `engine/building_frames.py` (`rectangle_lattice` rect-only), `engine/vector_structure_shapes.py`, `engine/world_game.py` (`PLAYER_RADIUS = 0.55`), `tools/VW-161-design-import-preflight.py` (`GEOMETRY_EPS_M = 1e-6`).
- **Verification commands & results**:
  - `python3 -B -m unittest tests/test_vw_editor_feedback_181.py -v` → **10/10 OK** (`0.039s`)
  - `python3 -B -m tools.vw_editor_feedback_181` → `all_ok: true` (**6** gesture sequences `PASS`, **19** negative counterexamples `INVALID` + `REJECT` with unchanged `state_hash` and `generation`)
- **Defects fixed & counterexamples verified**:
  - **R1/R2**: Frozen deep-copied payload; triangle footprint rejected without silent rect conversion; `flat 60°` roof and unknown `roof_type` rejected at preview (never `VALID` then `KeyError`); fake bridge `bool` ID rejected; floating `80 m` draw, empty-scene unknown host, `50 m` door with self-reported `host_height=100`, `EXTRUDE` overlap, and `NaN` rejected without mutating state or generation.
  - **R3**: Full downstream dependency-graph revalidation catches shrinking `EXTRUDE` under upper floors (floating `0.8 m`), under openings, or below bridges; blocks deleting volumes with dependent floors or bridges; rejects fake `DELETE_BRIDGE`, bridge colliding with an unintended third volume, `wall_width=100` self-report, overlapping openings on same face, `ADD_FLOOR NaN`, pending `soft_overrides` tampering, and `offgrid` override attempts.
  - **R4**:
    - `offset=100`, `offset=-4`, `y_offset=100`, `offset=NaN` → rejected (`OPENING_OUT_OF_HOST_BOUNDS` / `INVALID_NUMBER`)
    - Illegal `wall_face` (`"diagonal_roof"`) → `INVALID_WALL_FACE`
    - `5.2 m` door on `4.8 m` face (with `wall_width=100.0` self-report) → `OPENING_OUT_OF_HOST_BOUNDS`
    - `EXTRUDE 3.33` (off `0.4 m` grid) → `OFF_GRID_VALUE`
    - `DELETE_VOLUME` with `target_id=1.9` (no float truncation) → `INVALID_ID`
    - **Simultaneous payload AND `payload_sha256` tampering** → blocked (`TAMPERED_PENDING_TICKET`) by unexported per-session HMAC secret key (`secrets.token_bytes(32)`) + server-side deep-frozen `canonical_payload_bytes` record
    - `cancel()` / `undo()` / `redo()` invalidate all pending tickets cleanly (`STALE_OR_INVALID_TX`, no `KeyError`, no replay).
    - Deterministic `snap_with_hysteresis` tie-breaking `(dist, id)` and release hysteresis verified.
- **Honest `WAIT_INPUT` boundaries**: real browser UI, raycast drag gestures, live WebGL2 preview, GPU frame pacing, and `ArenaBridge`/Ward owner integration.

---

## VW-182｜统一建筑约束验收与反例矩阵

- **Status**: `OFFLINE_PREP_REWORKED` (runtime: `WAIT_INPUT`)
- **Files added (6)**:
  - `tools/vw_constraint_gate_182/__init__.py`
  - `tools/vw_constraint_gate_182/__main__.py`
  - `tools/vw_constraint_gate_182/gate.py`
  - `tools/vw_constraint_gate_182/fixtures.py`
  - `tests/test_vw_constraint_gate_182.py`
  - `docs/research/VW-182-CONSTRAINT-GATE.md`
- **Repo grounding**: **Direct import (no fallback)** of `engine/vector_structure_shapes.py` (`compile_shape`, `LatticeShape`, `physical_bounds`, `KINDS`, `MAX_BOX_CELLS`, `_transform`). Note on environment: this VM's `python3` (3.12.16) does not have `numpy` installed, so `gate.py` imports `bonded_structure` and `voxel_scale_tiers` when available and falls back strictly to verbatim read-only constants from `engine/bonded_structure.py:12,16` and `engine/voxel_scale_tiers.py:18,69-80` in pure-stdlib environments. Player clearance constants copy `engine/world_game.py:69` (`PLAYER_RADIUS = 0.55`) and `engine/web_movement.py:20,314` (`_MAX_STEP = 0.6`, `height = 1.8`) read-only to avoid GUI imports.
- **Verification commands & results**:
  - `python3 -B -m unittest tests/test_vw_constraint_gate_182.py -v` → **6/6 OK** (`1.024s`)
  - `python3 -B -m tools.vw_constraint_gate_182 --seed 182 --trials 60` → `all_ok: true` (6 distinct archetypes `OFFLINE_GATE_PASS` with distinct compiled cell counts: `612`, `730`, `704`, `844`, `864`, `376`; 14/14 negatives rejected; random properties `PASS`: `6` valid applied, `42` negatives rejected, `high_water = 14`, full undo digest round-trip exact)
  - `python3 -B -m tools.vw_constraint_gate_182 --trials 0` → exit code `2` (`{"error": "--trials must be > 0, got 0"}`)
- **Defects fixed & counterexamples verified**:
  - **R1/R2/R3**: Rejected empty members, intersecting courtyard holes, `40 m` claiming `1` cell, `quantization=False` bypass, `frame(6,8,1,door=True)` claiming `48` cells (real compiled count is `20`), `NaN` floor height (no crash — caught cleanly in L5 digest too!), 4-tuple `origin`, `door="false"` string coercion, overlapping levels, missing `ward_used_slots` marked `UNKNOWN` (never `0`), and `ward_used_slots = 91,999` triggers `WARD_SLOT_BUDGET_EXCEEDED` against `92,000`.
  - **R4**:
    - Exact cell-center half-cell bounds via `LatticeShape((c,)).physical_bounds(cell_size_m, zero_center=zero_center)`:
      - `x=[0.2, 1.4], y=[0.0, 2.4], z=[-0.2, 0.2]` → **PASS** (`0` overlap)
      - `x=[0.4, 1.6], y=[0.0, 2.4], z=[-0.2, 0.2]` → **PASS** (`0` overlap)
      - `x=[0.6, 2.0], y=[0.0, 2.4], z=[-0.2, 0.2]` → **FAIL (`OPENING_BLOCKED`, `blocked_cell_count == 7`)**
    - Undeclared/fake `source_id` → `UNBOUND_OR_FAKE_SOURCE`
    - Connector with empty `member_ids` → `CONNECTOR_NO_GEOMETRY`, `LEVEL_UNREACHABLE`
    - Stair `1000 m` outdoors → `MEMBER_OUTSIDE_SOURCE_FOOTPRINT`, `CONNECTOR_OUT_OF_FOOTPRINT`, `LEVEL_UNREACHABLE`
    - Duplicate connector → `DUPLICATE_CONNECTOR_ID`
    - Full `canonical_digest` verified sensitive to `target_scene`, `tier`, `cell_byte`, `budget`, `connectors`, `openings`, `door_no_sill`, and `kind`.
    - Stateful undo/redo property harness verifies exact full compiled digest round-trip back to `initial_digest`.
- **Honest `WAIT_INPUT` boundaries**: real `/playtest` same-source alignment, live Ward `92,000`-slot registry/budget, real GPU rendering, active owner destruction/return persistence, and real player capsule navigation.

---

## Combined Verification Run

```bash
python3 -B -m unittest \
  tests/test_vw_interior_circulation_178.py \
  tests/test_vw_editor_feedback_181.py \
  tests/test_vw_constraint_gate_182.py -v
# Ran 26 tests in 1.054s — OK
```
