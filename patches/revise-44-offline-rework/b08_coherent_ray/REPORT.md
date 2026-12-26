# b08_coherent_ray REVISE Rework Batch Report

- **Batch**: `b08_coherent_ray`（6 tasks: `VW-442`, `VW-443`, `VW-444`, `VW-445`, `VW-447`, `VW-448`）
- **Baseline Commit**: `9b03fe4767bcee809bf2a7d79878bca23d84a215`（`handlast/vector-world`）
- **Baseline Tree**: `0738805e6b949020a3b9575502c6ccff714609ed`
- **Runtime**: Python `3.12.16`, Node.js `v22.23.5`
- **Patch Provenance Note**: Prior email `.patch` attachments are **NOT present** in this environment. All six outputs are clean, self-contained replacement offline patches built directly from baseline `9b03fe4767bcee809bf2a7d79878bca23d84a215`, with **zero cross-imports** between sibling `vw_coherent_ray_*` packages, reusing existing baseline `tools/vw_toolchain/` (`capture_building.mjs`, `ir_validator.validate_record_dir`, 7-buffer binary format) and `web/arena/` (`typed_shape_eye.js`, `vec1_scene_snapshot_gate.js`, `vec1_visible_instances.js`).
- **Workspace Safety**: Only new files added under `tools/vw_coherent_ray_*/`, `tests/test_vw_coherent_ray_*.py`, and `docs/research/VW-*-COHERENT-RAY.md` inside the isolated clone. `/home/antigravity/handlast/vector-world` is clean and untouched; no `git push`, `gh`, or subagents executed.
- **Unittest Summary**: **36 / 36 PASS (100%)** (`VW-442`: 9/9, `VW-443`: 7/7, `VW-444`: 4/4, `VW-445`: 5/5, `VW-447`: 7/7, `VW-448`: 4/4). All 6 patches pass independent `git apply --check`, `git apply`, and exact `applied_tree_match=true` with `0` binary blocks and `0` existing files modified.

---

## 1. Patch Manifest Summary

| Task | Patch File | Bytes | SHA256 | Candidate Tree | Files | Apply Check | Existing Modified | Tests |
| --- | --- | ---: | --- | --- | ---: | --- | ---: | --- |
| `VW-442` | `VW-442.patch` | `61178` | `5c50533b863497c973c645dab5af2c2d3e96ac64fe15e278f6e1df914d2ab61b` | `8be2d149ede17b2b08322e5966dd8e113c8d894b` | 6 | `PASS` | 0 | 9/9 OK |
| `VW-443` | `VW-443.patch` | `33099` | `5156e071ca5a47f332c7de81ef6fc945d4e853cf93d1147a9a51ac015c38804f` | `257b782f47a692d6b2e0232b4cc3e1f33e821abe` | 5 | `PASS` | 0 | 7/7 OK |
| `VW-444` | `VW-444.patch` | `37171` | `4e4347267053ccf6c24e716d4012550512671560caeff8b62a92b87c332aca31` | `de80459b88bbb962eeb5f178de7e90c10add9a9a` | 5 | `PASS` | 0 | 4/4 OK |
| `VW-445` | `VW-445.patch` | `35399` | `0e68d9c210a00158ee0a67f9a89e7c533764584e8eda1be70fb4146408cdbefc` | `c1bfb8004c3f43d7ace2966d22a36687d433d8f7` | 5 | `PASS` | 0 | 5/5 OK |
| `VW-447` | `VW-447.patch` | `39796` | `e05099be9cbc0d53b0d2c25aa10648c2920fe26889737c55a93fc20a54435176` | `99f1a29b1a18bec58851afb5501a98f817121e6c` | 6 | `PASS` | 0 | 7/7 OK |
| `VW-448` | `VW-448.patch` | `57113` | `af3c83d0e1173c6426b4b12fe9884f08042c06b7cf1b85a3554c0b77098b7117` | `1e6fc01fa790aa2be5c904b46ef9a0c645470346` | 5 | `PASS` | 0 | 4/4 OK |

Each task also has a companion `<TASK>.manifest.json` in this directory containing per-file bytes and SHA256.

---

## 2. Exact CLI & Real-Data Verification Metrics

Shared real baseline `nw_01` capture (`planDistrict(11, 1)`, `world_id=tw-city-tokyo`, `scene_revision=1`):
- `member_count=387` (`205` macro + `182` detail), `vertex_count=9288`, `triangle_count=4644`, 7 binary buffers = `631584 B`
- `source_bundle_sha256=2f1341e4ac6e6bbb15a0a94b0d62c11138b11c6f1fd08bdb3ab033ec548a7bb0`

| Task | Key Real-Data & Counterexample Metrics | CPU / Wall Time |
| --- | --- | --- |
| `VW-442` | Real `nw_01` + `ne_01` (`count=3`); JS probe `vec1_full_bytes=6504`, `vec1_delta_bytes=90`, trunc/bad-magic rejected, `ArenaSceneFrames` rollback/switch reset, `eye` expired ID rejected, `OUTLINE_RANGE=110`; 42 pages (`161220 B`, ≤ `4096 B`/page), contract `4423 B` (`a97e1a0bb0ebe43d55d056a284060195808d2285a03d90a85b7cd118dd5fb37a`). Blocked `frame_seq=-999/Inf/None/bool`, fake unbound camera, tampered source digest, re-signed `index[0]=UINT32_MAX` (`INDEX_OUT_OF_RANGE`), truncated 2-item/0-item/fake-2-item pages, mixed frames/scenes, and `frame-local` fracture. | `755.306 ms` / `1047.462 ms` |
| `VW-443` | Real `nw_01` 387 member AABBs × 16-ray packet: `oracle_any_hits=9`, `definite_miss=378`, `maybe_hit=9`, `conservative_false_positive=0`, `false_miss=0`, `exact_escalations=0`. Synthetic suite: **1500 adversarial counterexamples**, exact `[3/5, 4/5]` grazing edge and `[3/5, 3/5]` corner tangent, **77/77** near-zero `(5e-16, 1, 0)` 1-ULP-outside hits, `1e308` overflow & subnormal `5e-324` escalation: **0 false misses**. | `2153.608 ms` / `2596.61 ms` |
| `VW-444` | Real `nw_01` hierarchy: `255` nodes (`127` internal, `128` leaves), `387/387` members & `4644/4644` tris covered; 64 rays: `nodes_visited_shared=97` vs `nodes_visited_per_ray=3444`, `first_active_advances=1283`, `exact_ray_node_tests=1362`, `leaf_member_tests=4500`, `total_candidates=270`, `oracle_mismatches=0`. Blocked 77 near-zero drops, `NaN`/zero-vector rays, `NaN` child box, empty leaf, parent/child containment violations, cycles, duplicate members, and cross-ray leakage. | `2054.892 ms` / `2631.359 ms` |
| `VW-445` | Real `nw_01` 4644 tris, 72-ray CLI (`hits=60`, `misses=12`, `mismatches_fwd_rev_oracle=0`) and 144-ray test across `{fwd_p1, rev_p8, shuf_p16, fwd_p64}` vs independent plane/oriented-edge oracle (**0 diffs**). Fixed tie chain `(5.00000004, 5.00000012, 5.00000020)` across all 6 permutations (`t_eps=0` and `t_eps=1e-7`), `1e-9 m` tiny real triangle, `visit_order=[]`, negative index `-1`, and `bool/Inf/NaN/-` `t_eps`. | `6546.297 ms` / `7656.275 ms` |
| `VW-447` | Real JS gate probe `ok=true` (tick rollback, scene switch reset, capture ID monotonicity & expiry). Real captures: `same_frame_recapture -> REUSE_ALLOWED`, `rev1->rev2 -> REBUILD_REQUIRED`, `seed11->seed17 -> REBUILD_REQUIRED`, `nw_01->ne_01 -> REBUILD_REQUIRED`. Fail-closed blocks: `rev2->rev1` (`NON_MONOTONIC_REVISION`), stale `capture_id` (`STALE_CAPTURE_ID`), camera/frame (`INVALIDATE_PACKET_STATE`, `same_frame_reuse=false`), winding/ownership/role/sem/source/world mutations (`REBUILD_REQUIRED`), `NaN` bounds (`NONFINITE_BOUNDS`), unknown mode, empty members, `fracture_frame_local` (`WAIT_INPUT`), unobserved dynamic (`WAIT_INPUT`). | < 1 s per transition (post-capture) |
| `VW-448` | Three genuinely independent captures (`run-a1`/`run-b`/`run-a2`, IDs `[101, 102, 103]`), 144 rays (`hits=90`, `misses=54`, `hit_ratio=0.625`, `omitted=0`, `duplicated=0`, `mismatches_a1_b=0`, `mismatches_a1_a2=0`, `mismatches_b_a2=0`). Solvers: `A1` (MT brute-force) `2651.918 ms` wall / `668736` AABB / `1248` tri; `B` (packet hierarchy + plane/edge) `593.163 ms` wall / `707` nodes / `13754` AABB / `1248` tri (`B/A1=0.224x` vs brute-force only); `A2` (independent rebuild 2D barycentric) `2740.486 ms` wall / `668736` AABB / `1248` tri. Dedicated **50-ray shared-diagonal & coplanar-corner test**: `50/50` hits, `50/50` `shared_edge_ties >= 2`, 40/40 diagonal rays pick `nw_01/core/main` face `4` (not `5`), 10/10 coplanar rays pick `nw_01/main/front/cornerL` face `28` (not `left/cornerR` `988`). Blocked sky-only miss, 0 rays, duplicate `ray_id`, `NaN` rays, reused A1 dir/inode/hardlink, wrong revision, wrong seed, reused `capture_id`, mismatched camera. | A1 `2651.9 ms`, B `593.2 ms`, A2 `2740.5 ms` |

---

## 3. Honest Boundaries (`WAIT_INPUT`)

- **Offline CPU Only**: All six tasks are verified strictly as offline read-only Python/Node tools (`may_write_authoritative=false`, `eye_is_raytracer=false`).
- **GPU / Screen / Live Playtest**: Native GPU timing/VRAM, GPU float32 rounding behavior, browser WebGL pixel output, live WebSocket room streaming, physics/collision/destruction integration, and player feel testing are all **`WAIT_INPUT`**.
- **Pure-Python Speedup Caveat**: `VW-448`'s `B/A1 wall_ms ratio = 0.224x` measures packet AABB hierarchy pruning against a **brute-force single-ray** Python baseline (`A1`) scanning all 4644 triangles per ray. It does not claim speedups over native C++/GPU BVH implementations or production engines.
- **Fracture Ownership**: `frame-local` fracture triangles without stable `owner`/`member` remain `WAIT_INPUT` / rejected; zero fabricated ownership.
