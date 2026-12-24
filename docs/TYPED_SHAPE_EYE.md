# Text geometry from the current world pass
Using an actual /playtest session after character selection:
```js
const a = window.__ANIME_ARENA__;
const id = await a.captureShapeFrame({kind:"box", column:[-20.4,-36.145]});
for (let cursor=0; cursor!==null;) {
  const p=a.readShapeFrame(id,{cursor,maxBytes:2048});
  console.log(JSON.stringify(p)); cursor=p.next;
}
```
No screenshot, camera motion, re-render, input injection or extra light pass. This is a pull interface for text consumers, not an automatic scene caption. The screenshot remains useful for verifying looks. Capture IDs identify an immutable page set; a new successful capture expires the previous one. Never join different captures as simultaneous facts. Responses give world scene, draw sequence, wire-update count, box sequence/revision if available, and the original camera. A timeout, expired ID or failed original draw returns an error, not an empty scene.

* `box`: upright independently dimensioned boxes, reading float attributes for centre XYZ, width/height/depth, yaw (radians +Z toward +X), material and top/bottom face elevation. Owner/member come from the aligned applied frame table; slot index is not an identity. If attributes disagree the row is excluded and counted under invalid. Select by owner/member or inclusive broad spatial region [xmin,ymin,zmin,xmax,ymax,zmax]. For an exact vertical line through boxes, use column [x,z], accounting for yaw. Records contain geometry, not labels inferred from member names.
* `scalar`: read actual compacted environment fill stream (not actor/city meshes, distant proxies or all resident terrain). Reports cubes, flattened terrain and frame yaw. Index is local to this draw only; owner/member unknown.
* `fracture`: triangles reconstructed from the detached fill batch's actual drawn vertex range and shader transform. Optional region is broad phase. No slot identity or rigid-body interpretation. Disabled, distant, unavailable or non-submitted is NOT evidence of absent debris. This adapter does not claim support for other polygon shaders. No silhouette, pixel visibility, physical contact, or enclosed rooms are inferred.
* Region limits are not collision tests. Pages use a strict compact-JSON UTF-8 budget (1024–65536 B); truncation at the capture cap (default 256, max 1024) is separate from pagination. Narrow the region/owner if truncated. A returned member participated in the submitted batch data, not necessarily a visible pixel. A view-filtered batch cannot prove world emptiness. Unknown means no evidence.

## Build and verify a multi-level interior
Make an authored plan first, but do not call that evidence. At two points per intended floor and successive stair centres, request box columns; compare Y intervals and step rises against your declared dimensions, including a displaced/rotated control. Across each partition take two columns (wall vs intended open door); try both sides. When testing a doorway, a clear box column only means that this particular renderer batch had no intervening box at this position. Separately walk the character through the doorway and between all floors both ways without teleportation. Record collision, actor height, and matching frame evidence; cover a blocked wall and an unreachable landing as controls. Treat absence of original geometry or contact evidence as unknown rather than inventing rooms.
