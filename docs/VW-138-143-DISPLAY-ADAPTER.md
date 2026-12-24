# VW-138 / VW-143: independent city submission and removal adapter

**Prototype only; never imported by a production entry.** The input is the real
`createCity` from source 373b13d, not a damage fixture or an HTML facsimile.
Authority is **DISPLAY_ONLY**. A CPU ray finding a front-facing triangle does
not establish a presented pixel, gameplay hit, passable door or physical hole.

Run from repository root on Node 24 with vendored Three:

    node --test tools/vw138143_city_adapter.test.mjs

## What is addressable?

JSON tuples distinguish boundaries, kinds, numbers and strings. Static surfaces
use owner and authored member, placements use source owner, kind and submitted
position; subparts use placement + authored local shape including its depth.
Repeated building occluder labels use independent (owner, label, min, max)
volume identities. Volumes don't participate in rendered surface picking and
aren't automatically deleted with a facade. Equal addresses fail construction;
no per-frame traversal counter or draw index forms a durable address. These are
**static layout** addresses, not persistent IDs for moving game actors. Changing
generation, source revision, geometry or placement is not a migration protocol.

The adapter validates part order, positions and index agreement against static
bakes and template buffers, reads actual instance attributes, applies shader
transforms, and rebuilds the submitted leaf-crown displacement on CPU. For a
bounded ray it uses per-member bounds only for rejection, then front-facing
triangles for range and nearest order; equal distances use stable member IDs.
All ten instance types participate. Sky is deliberately not pickable.
A CPU canopy calculation approximates GLSL floating-point evaluation; close
ties, silhouettes, occlusion at subpixel scale, sky, shader color/discard,
camera/frustum/screen sampling and final pixels are **not** pixel-certified.

## Change and lifetime

`inventory()` distinguishes macro/detail and CPU draw eligibility from
unknown presented pixels. `streams()` emits real filtered indices per source
batch/instance, not a list of labels. A renderer could use these streams with
that batch's immutable source vertices and instance transforms; this prototype
does not submit them. Never copy this allocation-heavy path into a frame loop.
A removal is allowed only with the exact opaque frozen hit from the same live
session, generation and revision; replay, copied claims and old callbacks fail.
Camera, flags, unload and revisit take a similarly one-use session ticket.
Removing one template subpart affects only its instance. Tombstones survive
near/far/near, toggles and a fresh generation of the same layout in that session.
Process restart, moving debris, gameplay damage, collision, shadow/AO rebakes,
GPU timing and network or disk persistence are expressly outside scope.

## Acceptance

Three seeds (11/23/47), 30 lots each: legacy occluder name collisions
39/42/41, five of nine prop template families repeat a local name; the adapter
has zero duplicate full addresses in these samples. On seed 11 the original CPU
picker returns street for all 17 downward vehicle rays; the adapter returns all
17 corresponding instances with distance within 0.01 mm of an independent
Three.js transformed-mesh test. Removing `nw_01/gf/front/col1` at 0.800 m
exposes the still-solid `nw_01/core/main` at 1.277 m; neighboring col2 retains
the exact original indices. Filtered block triangle counts are 37356, 22416,
37356 across near/far/near. These indices never reached a real framebuffer.
The test logs CPU timings for catalog creation and the 17 submitted-geometry
queries; not a benchmark of native GPU, main frame time or gameplay.
