# Voxel character assets

These independent vector-world-chibi-pilot models use authored boxes, palettes
and pivots. No reference images or third-party models, meshes, or textures
are distributed with them.

| Game preset | Approved art revision |
| --- | --- |
| gojo_satoru | gojo-seven-flat |
| ryomen_sukuna | sukuna-seven-flat |
| mahoraga | mahoraga-halo (BEFORE in the lean comparison) |
| merged_beast_agito | agito-manga |
| yuta_okkotsu | yuta-six-heads |
| rika | rika-backtail |

`makeVoxelActor(preset)` returns a fresh Y-up, +Z-forward Three.js group
with anatomical left on +X and right on -X. The art's profile dimensions
are in metres, not engine units. The caller controls actor scale, heading,
animation, placement and collisions. The visual-only rig has one skeleton
per actor, with a separate mesh per articulated part and one full bone
weight per vertex.

Validate with `node --test web/voxel_models/index.test.mjs`, from the repo
root, using Node 24 or later.
