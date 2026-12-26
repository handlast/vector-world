# Batch `b06_surface_grad` REVISE Report (VW-426, VW-428, VW-433)

- **Baseline commit**: `10a9fb36c11c9680e0d15a9a3065eeae7227d437`
- **Baseline tree**: `77e8153db50ebd29e1e8df15560552b031bc1dcd`
- **Note on prior attachments**: Prior email `.patch` attachments are **not present** in this workspace. All three deliverables are clean, self-contained, pure-text replacement offline patches built directly on baseline `10a9fb36c11c9680e0d15a9a3065eeae7227d437`, with zero modifications to existing files, zero cross-imports between sibling packages, and no pushes/subagents.

## Patch Manifests & Verification

| Task | Patch | Bytes | SHA-256 | Candidate Tree | `apply_check` / Tree Match | Existing Modified | Unit Tests |
| --- | --- | ---: | --- | --- | :---: | ---: | :---: |
| `VW-426` | `VW-426.patch` | 76,132 | `2e4f36e52e26494b758e7b1b5aa42b34168fe068b36d63335e9c5abbeb477fba` | `6ee3773613671f9e38e3ab9bf19b327aa87b1ec4` | `PASS` / `true` | 0 | 10/10 PASS |
| `VW-428` | `VW-428.patch` | 50,285 | `a638241c5883440c898344a064d75cbdfecd274fad55a16575adb497ac1bc0cc` | `e760f29637ce73e79d441ca2af69e200983ae956` | `PASS` / `true` | 0 | 6/6 PASS |
| `VW-433` | `VW-433.patch` | 72,375 | `698b23ac01074e416c1c5852d94da9d0a0ef589b72baa5ce280da90d234bbeaa` | `a35e0d2c700bcdc4927627b65ee777ade1da1ddd` | `PASS` / `true` | 0 | 10/10 PASS |

Combined test run: `Ran 26 tests in 5.923s — OK`.

## Key Findings & Fixes per Task

### VW-426 (`tools/vw_surface_gradient_426/`, `tests/test_vw_surface_gradient_426.py`, `docs/research/VW-426-SURFACE-GRADIENT.md`)
- Audited **14 real files** (**407,102 bytes**) with exact `bytes`, `SHA-256`, and `git blob SHA-1` locking.
- Implemented state-machine comment/string stripper (supports nested `${...}` templates) and real GLSL function/call extractor; rejects missing, empty, comment-only, commented-out call, dead-string fake, tampered hash, unbalanced delimiter, and authority-leak sources.
- Confirmed all 3 real `bumpN` paths & exact call sites:
  - `web/tw-buildings/city/shaders.mjs:26` (`CITY_LIGHTING:bumpN`) called by `CITY_FS:main` L366 (`has_det_guard=false`).
  - `web/tw-buildings/finish/shaders.mjs:39` (`LIGHTING:bumpN`) called by `BUILDING_FS:main` L372 (`has_det_guard=false`).
  - `web/tw_live_material_bridge.js:95` (`TW_LIVE_BRIDGE_GLSL:twBumpN`) called by `twApplyLiveFinish` L209 -> `web/vector_renderer.js:440` (`has_det_guard=true`, `envLayer` only, `actorLayer` unbound).
- Documented separate non-`bumpN` paths (`surface_normals.js:50`, `CANOPY_FS`, `waterShade`, `GRASS_FS`, `BLOB_FS`), `typed_shape_eye.js` authority isolation, `twApplyLiveFinish` receiving geometric `N` rather than `lightN`, `BARK` slot 59 calling `twBumpN` with `h=0`, and `city` vs `finish` wood-grain axis mismatch.
- Real Three.js bake (`seed=11`): city 30 buildings (`12,641` parts, `151,692` tris, `25,282` mirrored UV tris, 8 distinct roles sampled); finish `lakeside_cottage` (`2,456` tris, `280` sloped, `352` mirrored) & `gable_inn_2f` (`3,764` tris, `396` sloped, `550` mirrored).
- CPU audit wall time: `643.467 ms` (`vw426_audit_report.json`).

### VW-428 (`tools/vw_surface_gradient_428/`, `tests/test_vw_surface_gradient_428.py`, `docs/research/VW-428-SURFACE-GRADIENT.md`)
- Independently derives TBN and Mikkelsen (2020) reciprocal basis `(r1, r2, det_p, handedness)` strictly from real baked `(position, normal, aUv, index)`.
- Real `seed=11` geometry totals audited:
  - `city+street`: `153,336` tris (`25,556` mirrored `+Y` tops, `25,556` bottom `+`, `102,224` vert `+`, `0` sloped, `0` degen UV).
  - `finish: lakeside_cottage`: `2,456` tris (`352` mirrored, `280` sloped incl. `14` mirrored sloped, `0` degen UV).
  - `finish: gable_inn_2f`: `3,764` tris (`550` mirrored, `396` sloped incl. `22` mirrored sloped, `0` degen UV).
- Verified **40 real triangle samples** (10 categories incl. 12 mirrored, 8 sloped) + **8 real instanced prop transforms** (`CITY_INST_VS` inverse-transpose alignment):
  - `max_world_grad_err`: `3.86e-7`
  - `max_uv_swap_err`: `3.86e-7`
  - `max_mirror_adjusted_err`: `0.0` (while unadjusted U-flip reproduces exact **`0.6`** bias!)
  - `max_inst_normal_err`: `1.92e-16`
- Distinguished pushed micro-geometry normal covariance `normalize(M^{-T}(N - g))` vs height-invariant UV gradient covariance `proj_{T_{N'}}(M^{-T} g)` under non-uniform scale + shear (`< 1e-12`).
- Strictly rejects `bool`, `NaN`/`Inf`, degenerate area/UV, non-unit/inverted normals, grazing/negative `n_ts.z`, singular 2x2/3x3 transforms, forged basis objects, and oversized gradients.
- CPU audit wall time: `16.63 ms` (`vw428_basis_report.json`).

### VW-433 (`tools/vw_surface_gradient_433/`, `tests/test_vw_surface_gradient_433.py`, `docs/research/VW-433-SURFACE-GRADIENT.md`)
- Full independent 3-pass **A1 -> B -> A2** rebuilds (unique `run_id` and `build_nonce`, full cross-language IEEE-754 binary SHA-256 recomputed over every sample; never copies A1 hash).
- **CPU Math Evaluation (`CPU_MATH_EVALUATION`, `seed=11`, 30 buildings, all 5 archetypes `curtain_wall`/`department`/`mansion`/`office`/`shopfront`, `hero` / `day`)**:
  - `440` samples (`376` eligible, `376` changed, `64` excluded `SIGN_EMIS`/`LAMP_EMIS` control with `0` changed).
  - `A1` == `A2` exact SHA-256: `14c84130478b2ba52db68ca02f91fd47a745eaa798da7face84a382b350fabca`
  - `B` SHA-256: `69b7e926ced43baa75d7896bb7d0207e32772babd73f4c70cb598de62142fd02`
  - `max_normal_delta`: `0.298232`, `mean_eligible_rgb_delta`: `0.017806`, `max_eligible_rgb_delta`: `0.150038`
  - `run_cpu_ms`: `A1=725.22`, `B=420.05`, `A2=449.12`; `verify_cpu_ms=27.436`.
  - Negative counterexamples verified: all B=`10`, sample #9 (idx 8) `NaN`, `bool` injection, synthetic Z-axis sine fake, reused A1 nonce/hash for A2, identical A1==B, all-zero frame, excluded-material pollution, inverted normal, geometry/UV/`aSem`/index/LOD/camera/light/source drift, sky ROI pollution, hardware mislabeling.
- **Software WebGL2 Preview (`SOFTWARE_WEBGL2_SWIFTSHADER`, `320x180`, NOT hardware GPU)**:
  - Renderer: `ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver)`
  - 4 views × 3 independent full `createCity` builds (12 frames saved in `vw433_pngs/`, excluded from pure-text patch):
    - `hero_day`: `A1==A2` exact (`ae3dee9dd34b`), `B` (`32b1461af318`), `39,885` changed px, `sky_roi_changed=0`, `facade_roi_changed=7,363`, `mean_l1_u8=3.1005`, `max_u8=45`.
    - `closeup_office_day`: `A1==A2` exact (`474c7481546f`), `B` (`3a1f8dac37e3`), `51,862` changed px, `sky_roi_changed=0`, `facade_roi_changed=18,644`, `mean_l1_u8=4.4551`, `max_u8=65`.
    - `corner_night`: `A1==A2` exact (`efa6a4b2cc79`), `B` (`4f51370894a9`), `20,024` changed px, `sky_roi_changed=0`, `facade_roi_changed=11,818`, `mean_l1_u8=0.9568`, `max_u8=54`.
    - `aerial_night`: `A1==A2` exact (`0cc99d29a510`), `B` (`4563b7e0d65e`), `34,615` changed px, `sky_roi_changed=0`, `facade_roi_changed=15,120`, `mean_l1_u8=1.6275`, `max_u8=38`.
  - Buffer SHA-256s (`position`/`aUv`/`aSem`/`index`), `camera`, and `lodFarBlocks` strictly identical across A1/B/A2 in every view.

## Honest Verification Boundaries (`WAIT_INPUT`)

- **Offline prep (CPU math, source/AST audit, real Three.js bake, negative tests)**: **PASS** (VW-426, VW-428, VW-433).
- **Software WebGL2 preview (`SwiftShader`)**: **PASS** (`DISPLAY_ONLY`, VW-433 only; NOT hardware GPU).
- **Native hardware GPU (timing, driver precision, VRAM)**: **`WAIT_INPUT`** (all 3 tasks).
- **Final presented screen pixels (user display / DPI / HDR)**: **`WAIT_INPUT`** (all 3 tasks).
- **Live combat playtest (`shibuya_ward_2025` / `vector_renderer.js` runtime)**: **`WAIT_INPUT`** (all 3 tasks).
- **Final art direction for candidate micro-gradient**: Owned by Opus; VW-433's `sgBumpN` micro-relief is strictly an isolated offline normal-only prototype.
