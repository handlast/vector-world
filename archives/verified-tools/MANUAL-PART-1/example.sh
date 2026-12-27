node --experimental-loader ./tools/vw138_three_loader.mjs --input-type=module <<'JS'
import { ManualParts } from './research/vw_633_635_r5/manualParts.mjs';
const board = new ManualParts('demo');
const a = board.create({ id: 'demo/a', widthM: 2, height: 3, depthM: 0.4,
  tiltRad: Math.PI / 6, yawRad: 0.37, origin: [7, 4], lod: 'detail' });
board.create({ id: 'demo/b', role: 'metal', widthM: 4, height: 1, origin: [-4, 3], lod: 'macro' });
const draft = board.preview(a.id, { axis: 'y', deltaM: 2 });
draft.cancel();
board.resize(a.id, { axis: 'x', deltaM: 0.5, anchor: 'center' });
const copy = board.copy(a.id, 'demo/c', [5, 0]);
board.remove(copy.id);
board.undo();
const sector = board.bake();
try {
  console.log(board.get(a.id).part.meta, board.revision, sector.tris());
  console.log(Array.from({ length: sector.tris() }, (_, faceIndex) => sector.memberAt({ faceIndex })));
} finally { sector.geometry.dispose(); }
JS
