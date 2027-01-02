# REVISE Rework Batch Report: `b02_oit_webgl2` (VW-346, VW-347)

- **Baseline commit**: `7a505ccd74d3570e982eacd9a4bc7ee198f22bf1`
- **Baseline tree**: `7a696376d99f1b9769154c491538d8d9df3795bc`
- **Replacement note**: Prior email `.patch` attachments were not present in this environment. Both deliverables below are clean, self-contained, pure UTF-8 text replacement offline patches generated directly from baseline `7a505ccd74d3570e982eacd9a4bc7ee198f22bf1`. Each patch is fully independent (zero cross-imports), modifies `0` existing files, and only adds files under `tools/`, `tests/`, and `docs/research/`.
- **Repo boundary check**: `/home/antigravity/handlast/vector-world` and `agent-briefs` untouched; no `git push` or `gh` executed.
- **Paper reference**: Morgan McGuire & Louis Bavoil (2013), *Weighted Blended Order-Independent Transparency*, JCGT 2(2):122–141 (`https://jcgt.org/published/0002/02/09/`; no unverified DOI fabricated; no paper source, figures, or fulltext copied).

## Real Repo Files Inspected (Ground Truth)
- `web/anime_arena.js` (L490–L540): `EffectComposer` uses `HalfFloatType` render target (`samples: 2`) plus multiple `transparent: true, depthWrite: false` FX meshes.
- `web/vector_renderer.js` (L870–L905): opaque building fills/outlines (`depthWrite: true, depthTest: true`).
- `web/arena/triple_pillar_vfx.js` (L20–L45): `ShaderMaterial` (`transparent: true, depthWrite: false, side: THREE.DoubleSide, forceSinglePass: true`).
- `web/arena/combat_callout_billboards.js` (L115–L135): `SpriteMaterial` (`transparent: true, depthWrite: false, renderOrder: 20`).
- `web/tw-buildings/finish/perf.mjs` (L1–L84): `UploadMeter` (note: estimates null-data `texImage2D` as `w * h * 4`, miscounting `RGBA16F` = 8 B/px, `RGBA32F` = 16 B/px, `R8` = 1 B/px) and `FramePerf`.
- `web/tw-buildings/city/app.mjs` (L1–L100, L345–L427) & `web/tw-buildings/city/perf.mjs`: `ResourceMeter`, `CityFramePerf`, `WEBGL_debug_renderer_info` pattern; `web/tw-buildings/city/shaders.mjs` renders glass opaquely (`glassMat`).

## Deliverable Manifest

| Task | Patch | Bytes | SHA-256 | Candidate Tree | `git apply --check` | Existing Files Modified |
| --- | --- | ---: | --- | --- | --- | ---: |
| **VW-346** | `VW-346.patch` | `103154` | `48ced419317d00fb043034c1cb70ad0bb7490dd48d960e2154f2103546b0a0f5` | `26e81348fc5346bad678b0c7c15d768df6c805ce` | `PASS` (`applied_tree_match: true`) | `0` |
| **VW-347** | `VW-347.patch` | `83403` | `7dd8bf2b36067319c1dc4f20276e34de9e595daf8637788b0a4a290052afa40e` | `55a3fbebe91fadf96c2cee96f2423652c21b5882` | `PASS` (`applied_tree_match: true`) | `0` |

### VW-346 Files (7)
- `tools/vw_oit_webgl2_346/__init__.py`
- `tools/vw_oit_webgl2_346/probe_core.mjs`
- `tools/vw_oit_webgl2_346/evaluator.py`
- `tools/vw_oit_webgl2_346/run_probe.py`
- `tests/test_vw_oit_webgl2_346.py`
- `tests/test_vw_oit_webgl2_346.mjs`
- `docs/research/VW-346-OIT-WEBGL2.md`

### VW-347 Files (6)
- `tools/vw_oit_gate_347/__init__.py`
- `tools/vw_oit_gate_347/fixtures.py`
- `tools/vw_oit_gate_347/gate.py`
- `tools/vw_oit_gate_347/capture_and_verify.py`
- `tests/test_vw_oit_gate_347.py`
- `docs/research/VW-347-OIT-GATE.md`

## Exact Rework Items Fixed (All 3 Review Rounds)

### VW-346 (WebGL2 Capability Probe, Pass Plan, Budget & Fallback)
- Pure Python self-reported `"NVIDIA GeForce RTX 4090"`, fake GL/context, and self-filled `live_gl_verified` / `hardware_gpu_verified`: **REJECTED** (`active=False`, `mode="SORTED_FALLBACK"`). Even a syntactically clean detached dict without an in-process `LiveProbeSession` HMAC+nonce attestation returns `WAIT_INPUT` / `SORTED_FALLBACK` (`active=False`).
- Tampered attested payload (e.g., mutating `renderer` post-seal): **REJECTED** (`ATTESTATION_MAC_MISMATCH`).
- Empty / whitespace `renderer`, `ext_float_blend=False` or `"false"`, oversized MRT (`999`), `0` attachments, `[None, None]`, duplicate attachment `slot` / `texture_id` / object ref (both top-level `attachments` and `mrt_probe.attachments`): **REJECTED**.
- `context_lost=1`, `0`, `"true"`, `true`, non-bool flags, bool-as-int (`max_draw_buffers=True`), missing `fbo_status` or `!= 0x8CD5`, missing/corrupt/`NaN`/`Inf`/zero `readback`, missing `two_pass_reveal_rgba` when `two_pass_reveal_ok=True`, wrong accumulation/revealage math, missing `resources.pre_loss` or leaks (`live_bytes != 0`): **REJECTED**.
- VRAM/bandwidth formula validation rejects `None`, `0`/negative dims, `bool`, `NaN`/`Inf`/negative `overdraw`, invalid MSAA sample counts, string booleans, and unknown formats; explicitly separated from `UploadMeter` CPU upload bytes.
- Software renderers (`SwiftShader`/`Subzero`/`WARP`/`llvmpipe`/etc.) claiming hardware: **REJECTED**. Real Chromium SwiftShader probe reports `DISPLAY_ONLY_SOFTWARE_VERIFIED` (`active=False`, `hardware_gpu_verified=False`, `native_gpu_status="WAIT_INPUT"`); `--require-hardware` returns `WAIT_INPUT`.
- Real WebGL2 execution verified in headless Chromium: `OES_draw_buffers_indexed=true`, `RGBA16F` (`HALF_FLOAT`) + `RGBA32F` (`FLOAT`) real FBO complete (`36053`) and blend readback matching math, single-pass MRT independent `blendFunciOES`, two-pass revealage, resize rebuild freeing exact `32768 B` -> `36864 B` with final `live_bytes=0`/`live_textures=0`/`live_fbos=0`, and `WEBGL_lose_context` lose->fallback->restore cycle.

### VW-347 (Independent Transparent Composite & Cost Acceptance Gate)
- Dual all-zero frames, empty/missing/`None`/`""` `reference_pixels`, constant low-variance frames, and malformed top-level inputs (`str`/`int`/`bool`/`list`): structured **REJECTED** with zero uncaught exceptions.
- `NaN`/`Inf`/`bool`/negative/`1000`/string pixel values and `NaN`/`Inf`/`bool`/negative/overly-permissive (`1.0`) thresholds: **REJECTED**.
- Empty, whitespace, short (`< 4`), invalid-charset, or duplicate `frame_id` and non-monotonic `sequence_index`: **REJECTED**.
- Self-reported provenance (`""`, `"self_reported"`, `"unknown"`, `"live_gpu"`, `"real_webgl2_gpu"`, `"hardware_gpu"`, unattested `"playwright_chromium_webgl2"`): **REJECTED**. Missing candidate (`None`): **`WAIT_INPUT`**.
- Exact copy of `ref` AND **`ref + 1e-7` near-epsilon jitter copy** on order-sensitive fixtures: **REJECTED** (`CANDIDATE_IS_EXACT_COPY_OF_REFERENCE` / `CANDIDATE_IS_NEAR_EPSILON_COPY_OF_REFERENCE`; `pixel_sha256` uses 9 decimal precision so `1e-7` produces a distinct hash).
- Swapped actual render order & relabeled (`back_to_front` pixels labeled `front_to_back`): **REJECTED** (`ORDER_SWAP_RELABELED_DETECTED` via independent camera-sorted oracle vs reversed-order oracle).
- Real red/blue channel swap, single-pixel `0.8` spike (global MAE `< 0.02`, caught by `WORST_TILE_PIXEL_ERR_EXCEEDED`), opaque cutout routed into WBOIT, tampered `reveal_grid` failing exact transmittance invariance, broken A/B/A restoration (`A2 != A`), forged `gpu_ms` strings / `bool` timings, and forged HMAC attestations: **REJECTED**.
- Real defect caught during self-check: initial WebGL2 shader capture omitted a `DEPTH_COMPONENT24` renderbuffer; our own independent Python oracle caught `foliage_alpha_mask` (`max_pixel_err=0.35216`, `max_transmittance_err=0.54902`). Added real depth buffer, `DEPTH_TEST`, `depthMask(true)` on opaque pass, `depthMask(false)` on transparent/WBOIT passes, and `checkFramebufferStatus` guards on every FBO attachment; all 7 fixtures then passed as `DISPLAY_ONLY_SOFTWARE_PASS` with `aba_restore_max_err=0.0` and `max_transmittance_err <= 0.00259`.

## Test Commands & Observed Outputs

- `python3 -B -m unittest tests/test_vw_oit_webgl2_346.py -v` -> **`Ran 10 tests in 3.596s — OK`**
- `node --test tests/test_vw_oit_webgl2_346.mjs` -> **`tests 6, pass 6, fail 0 (129.6ms)`**
- `python3 -B -m unittest tests/test_vw_oit_gate_347.py -v` -> **`Ran 5 tests in 6.646s — OK`**
- `package_patch.py` verification: both `VW-346.patch` and `VW-347.patch` passed `git apply --check`, `git apply`, and exact `candidate_tree` verification in isolated detached worktrees from `7a505ccd74d3570e982eacd9a4bc7ee198f22bf1`.

## Three-Tier Verification Ledger

| Layer | VW-346 | VW-347 |
| --- | --- | --- |
| **Offline Deterministic Checks** | **PASS** (10/10 py + 6/6 mjs) | **PASS** (5/5 py, 7 fixtures + 17 attack vectors) |
| **Display Preview / Software WebGL2** | **`DISPLAY_ONLY_SOFTWARE_VERIFIED`** (`SwiftShader/Subzero`, real FBO/MRT/readback/resize/loss) | **`DISPLAY_ONLY_SOFTWARE_PASS`** (`SwiftShader/Subzero`, 7/7 real GLSL ES 3.00 shader captures, `aba=0.0`) |
| **Native Hardware GPU / Windows / Live Playtest** | **`WAIT_INPUT`** | **`WAIT_INPUT`** |
