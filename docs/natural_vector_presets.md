# Natural vector presets (opt-in geometry proof)

Run `PYTHONPATH=engine python -m unittest engine/test_vector_natural_presets.py -v` or
`python engine/vector_natural_presets.py` from the checkout. These are metre-authored scenes,
not an automatic conversion of the legacy city. Reference standing adult: 1.80 m.

| Preset | Dimensions | Solid geometry | Separate semantics |
|---|---|---|---|
| `street_tree` | 5.4 m tall, 0.30 m grid | Tapering timber and forked coarse branches | Foliage renders but is not solid or fractured |
| `stream_reach` | 12 m reach, ~3.3 m wetted width, 0.60–0.90 m deep | Bed and stepped banks, no flat strip across the opening | Water surface + depth, non-solid; no swimming controller |
| `rocky_foothill` | 19.8 × 11.25 m, ~9.9 m high, 0.45 m grid | 1:2 approach, terrace and headwall use occupied samples | `loose_rock=True` tags a small local patch eligible for separate rock bonds; no automatic fracturing |

## Next integration seam, deliberately not silently enabled

`make_natural(name)` returns immutable geometry. Call `placed_samples(units_per_m=...,
origin=...)` once per spawn; use the same sampled centre and size for rendering and the solid
occupancy index. `Sample.solid` must govern the latter; do not add an enclosing collider. Static
surface queries index the actual solid sample columns and can honor a finite maximum height.
`water_depth_m()` describes depth from bed top, not movement or immersion.

`scene_blueprint.build_scene_world` should opt in with a new authoring type; call
`SceneBuilder.add` for visible samples while explicitly carrying material/solid/fracturable
metadata into the collision and stream adapters. Existing VEC1 carries a single per-sample size
with special floor rules; use the authored size for these samples rather than inheriting a city
building size. Load the river in a terrain tile whose base floor excludes its wet channel;
adding it over an existing flat support surface would recreate the invisible bridge. Wire
only the flagged loose-rock/timber cells into an authored destruction assembly if wanted,
not the surrounding static terrain. Passing the preset tests alone does not mean a browser
scene, navigable slopes, buoyancy, or destruction are wired.
