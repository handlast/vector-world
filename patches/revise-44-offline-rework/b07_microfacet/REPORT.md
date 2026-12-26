# Batch `b07_microfacet` REVISE Rework Report (`VW-434`, `VW-440`, `VW-441`)

- **Fixed baseline commit**: `10a9fb36c11c9680e0d15a9a3065eeae7227d437` (`handlast/vector-world`)
- **Fixed baseline tree**: `77e8153db50ebd29e1e8df15560552b031bc1dcd`
- **Replacement note**: Prior email `.patch` attachments are not present in this environment. All three deliverables are clean, self-contained replacement offline patches built directly from `10a9fb36c11c9680e0d15a9a3065eeae7227d437`, adding files only under `tools/`, `tests/`, and `docs/research/` with zero modifications to existing baseline files and zero cross-imports between sibling packages.
- **Product workspace check**: `/home/antigravity/handlast/vector-world` was never touched (`git status --short` is empty).

## Patch Artifacts & Verification Manifest

| Task | Patch File | Bytes | Patch SHA-256 | Candidate Tree | Files Added | Existing Modified | Apply Check / Tree Match | Tests | Classification |
| --- | --- | ---: | --- | --- | ---: | ---: | :---: | --- | --- |
| `VW-434` | `VW-434.patch` | `82943` | `b79cc638e60ecee5271030b18a3d7c819417b247e12c5efcdf5929edf8caf947` | `96b5bc1029009e1a62c0b3fa181d24704f4fd25c` | 6 | 0 | `PASS` / `True` | `5/5 OK` (`5.597s`) | `OFFLINE_PREP` |
| `VW-440` | `VW-440.patch` | `85329` | `6b3f455116b5aeb0bae1e4c6afd008f3ba38e256ff0a8c6bb1fb60b5b9a53e8f` | `4c8da1f1634faca33e565077a53b0638523df10a` | 8 | 0 | `PASS` / `True` | `4/4 OK` (`5.423s`) | `DISPLAY_ONLY_SOFTWARE` |
| `VW-441` | `VW-441.patch` | `71242` | `5d5d40e14278db25a1d2e6500b7d225fa542e8a91008af684c0ddb7f6abc6346` | `a16b1299ad36b169c4805dd2c67c857626170848` | 7 | 0 | `PASS` / `True` | `2/2 OK` (`4.525s`) | `DISPLAY_ONLY_SOFTWARE` |

Manifest JSON files: `VW-434.manifest.json`, `VW-440.manifest.json`, `VW-441.manifest.json`.
Supporting evidence JSONs (outside patches): `VW-434-audit.json`, `VW-440-probe.json`, `VW-441-aba.json`, and `previews/vw441_*.png` (pure-text patches contain zero binary PNGs).

## Key Measured Results

### VW-434 (`tools/vw_microfacet_434/`)
- Real shader consumers audited with comment-stripping, brace-matched function/branch scoping (zero cross-function leakage): `web/tw-buildings/city/shaders.mjs`, `web/tw-buildings/finish/shaders.mjs`, `web/tw_live_material_bridge.js`, `web/vector_renderer.js`.
- Verified `concreteMat` (`rough=0.86, spec=0.04, metal=0.0`), `claddingMat` (`rough=0.62, spec=0.08, metal=0.0`), `metalMat` (`rough=0.36, spec=0.34, metal=0.62`), `spandrelMat` (`metal=0.10`), `glassMat` (`metal=0.06`), `vehicleBodyMat` (`metal=0.35`); bridge branches match cleanly; `vector_renderer.js` `MAT_PBR[64]` (`GGX D` without Smith G2, `pow(1-ndotv, 4.0)`) and `MAT_PBR[12]` verified.
- All **5 requested buildings** baked from `planDistrict(11, 5)`: `nw_01` (387), `ne_01` (1081), `sw_01` (334), `se_01` (673), `nw_02` (447) = **2,922 parts / 35,064 triangles** (`macro`: 1,520 parts / 18,240 tris; `detail`: 1,402 parts / 16,824 tris).
- Streetscape baked: **137 parts / 1,644 triangles** (6 concrete roles: `asphalt`, `curb`, `metal`, `paint`, `sidewalk`, `tactile`).
- Both finish buildings baked: `lakeside_cottage` (206 parts / 2,456 tris), `gable_inn_2f` (315 parts / 3,764 tris) with `.vec1` SHA-256 verified.
- Concrete roles only (16 city building roles, 6 streetscape roles, 18 finish roles) — zero semantic-name impersonation.
- Live material bridge 64 slots: **55 mapped / 9 bypassed** (`[13, 14, 56, 57, 58, 60, 61, 62, 63]`).
- Same-name different-seed check: `nw_01/core/main` at `seed=11` (387 parts) vs `seed=29` (436 parts) separated by compound key.
- CPU timing: `capture_mjs = 436.459 ms`, `cpu_audit_ms = 995.643 ms`.

### VW-440 (`tools/vw_microfacet_440/`)
- Strict validator rejects all 17:31 review counterexamples: unattested/self-reported RTX claims, missing/0-byte/0-pixel readback, `NaN`/`Inf`/negative/string/`bool` `gpu_ms`, empty/whitespace renderer, `NaN`/float/`bool`/`<=0` dimensions, fractional/`bool`/`<=0` frame counts, truthy/falsy strings on booleans, `WARP`/`SwiftShader`/`llvmpipe`/`softpipe`/`Subzero` disguised as native hardware, `disjoint=True`, and mismatched renderer provenance.
- Static GLSL token analysis (baseline vs Heitz 2014 Smith GGX height-correlated single-scattering): `0 -> 0` textures, `13 -> 14` branches (`+1`), `37 -> 51` mul/div tokens (`+14`), `23 -> 33` add/sub tokens (`+10`), `37 -> 41` special calls (`+4`). Explicitly flagged as static tokens, not hardware GPU cycles.
- Live Mesa EGL/GLES 3.2 `llvmpipe` (`RGBA32F`, 128×128, 5 frames, `nw_01` baked geometry): `5380/16384` non-zero pixels; baseline `cpu_sub=1.0626 ms`, `sw_rast=3.9071 ms`, `q_avail=True`, `disjoint=False`, software timer `0.6975 ms`; Smith GGX `cpu_sub=1.0982 ms`, `sw_rast=4.6523 ms`, `q_avail=True`, `disjoint=False`, software timer `0.7368 ms`. Classified `DISPLAY_ONLY_SOFTWARE`, `native_gpu_status=WAIT_INPUT`, `activation_allowed=False`.
- Live Playwright Chromium WebGL 2.0 `SwiftShader` (128×128, 5 frames, `nw_01` baked geometry): `5380/16384` non-zero pixels (identical coverage parity!); `EXT_disjoint_timer_query_webgl2` present, `QUERY_RESULT_AVAILABLE=False` -> honestly logged `q_avail=False, gpu_ms=None`. Classified `DISPLAY_ONLY_SOFTWARE`, `native_gpu_status=WAIT_INPUT`, `activation_allowed=False`.
- Live GL negative tests passed on both backends: broken GLSL compile rejected, incomplete FBO (`0x8cd7`) rejected, zero-index draw returned 0 non-zero pixels.

### VW-441 (`tools/vw_microfacet_441/`)
- Exact IEEE-754 little-endian `base64` buffer transport across Node -> Python preserves `-0.0` sign bits and rejects any rounding, truncation, or tail mutation (`123.0`).
- Rejects all 17:11 & 17:31 counterexamples: 4-pixel fake stubs, negative/`NaN`/`Inf` pixels in A1/B/A2, tail mutations, same-rounded-SHA mutations, truthy/shrunk masks, fake `tri_count`, dropped triangles (`part_ranges` gap), swapped role/sem, mismatched camera matrices, non-monotonic `frame_id` / duplicate `rebuild_token`, `B == A1`, backface specular leak, planar wrong reflection, and fake native GPU claims.
- Real Mesa EGL/GLES 3.2 `RGBA32F` independent 3-pass rebuild (`A1` -> `B` -> `A2`, fresh program/VBO/IBO/FBO create & destroy per pass) on `nw_01` + streetscape (`6,288` tris) and `nw_01` metal subset (`2,172` tris):
  - `corner_day` (`day`): `roi=9596`, `A1==A2` exact bytes (`True`), `diff_max=0.835818`, `A1_lin=1.521992` -> `B_lin=0.899325` (`A1_aces=0.944460` -> `B_aces=0.895749`), `>1.5=False`
  - `corner_night` (`night`): `roi=9596`, `A1==A2` exact bytes (`True`), `diff_max=0.196130`, `A1_lin=0.336619` -> `B_lin=0.148728`
  - `closeup_metal_day` (`day`, metal-only): `roi=5585`, `A1==A2` exact bytes (`True`), `diff_max=0.374998`, `A1_lin=0.241333` -> `B_lin=0.616331` (`B_aces=0.843149`)
  - `grazing_facade_night` (`night`): `roi=9731`, `A1==A2` exact bytes (`True`), `diff_max=0.190422`, `A1_lin=0.340672` -> `B_lin=0.155147`
- Honest separation: raw linear radiance peaks and ACES tone-mapped sRGB peaks are reported separately; strict threshold enforcement catches masked pixels exceeding `1.5` when enabled.

## Honest `WAIT_INPUT` Boundaries

- **Offline prep / math verification**: `VW-434` (`OFFLINE_PREP`).
- **Software raster preview (`DISPLAY_ONLY_SOFTWARE`)**: `VW-440` (Mesa `llvmpipe` + Chromium `SwiftShader`), `VW-441` (Mesa `llvmpipe` `RGBA32F`). Neither substitutes for native hardware GPU evidence.
- **Native hardware GPU timing & pixels**: `WAIT_INPUT` on all three tasks (`activation_allowed=False` for `VW-440`).
- **Live game playtest entry (`/playtest` / Formal Ward WebSocket)**: `WAIT_INPUT` on all three tasks.
