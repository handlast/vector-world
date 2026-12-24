# TW Modern Tokyo Urban District Preview (`web/tw-buildings/city/`)

Standalone WebGL2 preview implementing a unified parametric modern Tokyo building grammar and contiguous 4-block urban streetscape (up to 30 buildings across 5 distinct architectural archetypes) while reusing the material, lighting, volume-baking, and measurement architecture of `web/tw-buildings/finish/`.

## Scope & Boundary

- Strictly read-only against published `web/tw-buildings/finish/`, `web/tw-buildings/form/`, `world_game.py`, and production combat/physics code.
- Exterior visual architecture preview only. Entrances and glazing are recessed meshes backed by a solid interior core; they are not passable openings. The road and vehicles are static display geometry. No interior floor plans, character collision, destruction, or combat hooks.

## Local Launch

```bash
python -m http.server 8901 --bind 127.0.0.1 --directory web
```

Open `http://127.0.0.1:8901/tw-buildings/city/`.

## URL Parameters

| Parameter | Values | Description |
| :--- | :--- | :--- |
| `count` | `1`..`30` | Active building count from the unified 30-lot plan (default: `30`) |
| `seed` | Safe integer | Deterministic district & building grammar seed (default: `11`) |
| `preset` | `night` \| `dusk` \| `day` | Time-of-day lighting preset (default: `night`) |
| `cam` | `hero` \| `avenue` \| `aerial` \| `corner` \| `closeup_office` \| `closeup_mansion` \| `closeup_shop` \| `rooftop` | Named inspection camera preset |
| `off` | Comma-separated flag keys | Disable specific features (e.g. `?off=shadow,ao,lights`) |
| `animate` | `0` \| `1` | Toggle continuous animation loop (default: `1`) |
| `t` | Number (seconds) | Freeze shader time at `t` |
| `fixed` | `WxH` | Lock canvas viewport to exact pixel size (e.g. `1280x720`) |
| `capture` | `1` | Hide UI chrome for full-viewport screenshot capture |

## Building Archetypes (Unified Parametric Grammar)

1. `office` — Mid/high-rise concrete/granite office towers with rhythmic structural piers, deep recessed window bays, lobby colonnade, setbacks, cooling towers, and aviation beacons.
2. `curtain_wall` — Sleek glass curtain-wall towers with projecting anodized aluminum fins, continuous spandrel bands, double-height glazed lobby, and glowing crown rim.
3. `mansion` — Urban Tokyo residential apartments (*manshon*) with ceramic tile facades, real 3D cantilevered balconies, glass/metal balustrades, privacy dividers, outdoor AC units, and warm cedar vestibule soffits.
4. `shopfront` — Narrow/mid *zakkyo-biru* street-front commercial buildings with recessed storefronts, awnings, illuminated horizontal fascia signs, and stacked projecting vertical blade signs (*sode-kanban*).
5. `department` — Corner commercial complexes with flagship ground-floor glass showcases, framed illuminated facade media panels, horizontal louver bands, and rooftop billboard trusses.

## Tests

```bash
node --test web/tests/tw-form.test.mjs web/tests/tw-finish.test.mjs web/tests/tw-city.test.mjs web/tests/tw-city-perf.test.mjs
```


## Interpreting the benchmark

- The reported GPU interval is a rendering timer-query result, if supported. An unavailable or disjoint query is not a usable sample. Warm-up queries are discarded before measuring.
- `first_render_cpu_wall_ms` measures JavaScript-side first-draw wall time (camera/LOD update, renderer submission, and any synchronous driver work). It does not wait for GPU completion. `cold_total_ms` combines this with scene build/rebuild wall time, which may include disposing the prior scene and may reuse a shader already compiled in the same browser context. If a benchmark only switches lights or camera, the cold fields still describe the last build.
- Upload counters report bytes submitted through wrapped WebGL calls, not VRAM use. Resource lifecycle counts only count the tracked live GL/Three.js objects, not driver memory or proof of no JS heap leaks. The script records the reported renderer and runs Edge headless with vsync disabled; the measurements are not desktop gameplay FPS.
