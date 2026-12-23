# Bounded Ward rectangle layout (default for the Ward arena)

Open `/playtest` and select a character, or open the Ward arena directly.
The bounded layout is enabled by default; `?wardEdges=1` selects the same layout.
Use `/playtest?wardEdges=0` (or `&wardEdges=0` on a direct Ward URL) to
restore the original grid. This changes neither other scenes nor the defaults for
normal maps or polygon fragments. New clients explicitly negotiate the layout
on the game socket; older clients that omit the capability retain the original grid. Do not apply a saved ledger
from a different layout: the trial starts a new arena, has its own compiled cache,
and preserves owner/local ordinals only **within the same layout**.

At spawn, search the surrounding 3×3 chunk window within 220 m. Prefer recorded
four-corner rings, otherwise use each map record's inferred length/width/yaw.
Choose at most 15 distinct non-axis-aligned upright bases (world frame is key 0).
Near-axis, irregular, small/coarsened, over-palette and station-core shells stay
legacy. The table never rotates during a round. Existing destructive budgets
and VEC1 binary layout are unchanged. Stage span ranges and owner information
with their full VEC1 snapshot so streamed pool reuse cannot draw old rotations.
A different layout can have a different number of wall/roof cells; it is not
supposed to destroy identical voxel IDs to legacy.

This is a **near geometry** trial. Unloaded distant buildings still use
the pre-existing gross damage ratio, not a record of exact apertures;
the darkened/shrunken distant shell may hide a real hole until remount.
The option is not a fix for irregular landmark footprints, roof silhouettes
on all buildings, or for detached groups lacking their own frame support.
Use with the separately reviewed per-member detached frame handling.
No native GPU frame-time claim.
