# TW Building Finish Preview (`web/tw-buildings/finish/`)

Standalone WebGL preview that layers additive architectural finishing, procedural materials, CPU-baked shadows/AO, semantic lighting, and instanced environment dressing on top of the `web/tw-buildings/form/` baseline.

## Scope & Boundary

- Strictly read-only against production code and baselines: never modifies `world_game.py`, `vector_renderer.js`, physics/collision, server logic, or `web/tw-buildings/form/`.
- All finishing geometry is additive and verified against real doorway/window opening volumes (`clearOfOpenings`).
- Collision remains owned by the original source/engine contract; this directory is visual presentation only.

## Local Launch

```bash
python -m http.server 8901 --bind 127.0.0.1 --directory web
```

Open `http://127.0.0.1:8901/tw-buildings/finish/` in a browser.

## URL Parameters

| Parameter | Values | Description |
| :--- | :--- | :--- |
| `sample` | `lakeside_cottage`, `gable_inn_2f` | Building sample from `form/sources.json` (default: `gable_inn_2f`) |
| `seed` | Safe integer | Deterministic seed for finishing/environment placement (default: `11`) |
| `view` | `A` \| `B` \| `F` | `F` finished preview (default), `B` original `form/` baseline, `A` original VEC1 + surface preview |
| `preset` | `day` \| `dusk` \| `night` | Lighting, sky, fog, exposure, and lamp preset (default: `day`) |
| `cam` | `far` \| `mid` \| `near` \| `door` \| `roof` \| `window` \| `seam` | Named inspection camera preset |
| `off` | Comma-separated flag keys | Disable specific features (e.g. `?off=shadow,ao`) |
| `animate` | `0` \| `1` | Toggle continuous animation loop (default: `1`) |
| `t` | Number (seconds) | Freeze shader animation time at `t` |
| `fixed` | `WxH` | Lock canvas viewport to exact pixel size (e.g. `1280x720`) |
| `capture` | `1` | Hide UI chrome for full-viewport screenshot capture |

## Feature Flags & Rollback

Flags match `flags.mjs` (`FEATURES`):

| Key | Label | Description |
| :--- | :--- | :--- |
| `mat` | 语义材质 | Role-driven albedo, low-frequency drift, world-metre UV |
| `detail` | 细节凹凸 | Procedural normal/roughness detail (plaster, stone, grain, tile pan, louvers) |
| `lod` | 细节层级 | Pixel-footprint octave/bump fade, bounded; off = raw detail everywhere |
| `geo` | 精修构件 | Real tile courses, fascia, verge, gutters, downspout, door lantern, window boxes |
| `sun` | 方向光 | Directional sun / moon + hemisphere ambient |
| `shadow` | 日影 | Baked orthographic depth map (CPU once per preset, zero per-frame passes) |
| `ao` | 接触遮蔽 | Voxelised real triangles -> 3D occupancy texture, 5 taps per pixel |
| `interior` | 窗内暗部 | Rooms from real layer bounds; daylight only through real openings |
| `lights` | 夜间光源 | Opening + door lantern semantic lights (`<=16`), no extra draw call |
| `land` | 地面混合 | Organic grass/path/stone/shore blend from the real land cells |
| `props` | 植物与装饰 | Seeded grass, bushes, vines, flowers, rocks, fence, steps (instanced) |
| `water` | 水面 | Animated normals, fresnel, shore foam |
| `sky` | 天空与雾 | Sky dome with sun/moon/stars + aerial fog |

**Rollback guarantee:** Switching `view=B` restores the exact untouched `form/` mesh baseline, and `view=A` restores the original VEC1 voxel building with continuous surface preview. Toggling `geo`/`props` in `bakeFinish` updates only the index buffer draw range without mutating or re-uploading base vertices.

## Tests

```bash
node --test web/tests/tw-form.test.mjs web/tests/tw-finish.test.mjs
```
