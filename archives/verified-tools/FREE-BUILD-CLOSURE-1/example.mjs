import assert from 'node:assert/strict';
import { ManualPartTransactionPort, moveManualMember } from './research/vw_636/manualPartTransaction.mjs';
import { ManualWallOpeningSession } from './research/vw_657/manualWallOpeningAdapter.mjs';

const board = new ManualPartTransactionPort('demo');
const wall = board.dispatchAt(0, {
  op: 'add', spec: { id: 'demo/w', widthM: 4, height: 3, depthM: .4, role: 'wood' },
});
const selection = { expectedRevision: board.revision, expectedVersion: wall.version };
const preview = board.previewControlledEdit(wall.id, {
  ...selection, op: 'shift', transform: part => moveManualMember(part, { dxM: .25 }),
});
preview.cancel();
assert.throws(preview.commit, /STALE_PREVIEW/);
const s = new ManualWallOpeningSession({
  board, hostId: wall.id, ...selection,
  openings: [{ id: 'w', u0: 1.5, u1: 2.5, v0: 1, v1: 2 }],
  inner: { role: 'wood' }, outer: { role: 'concrete' }, core: { role: 'wood' },
});
try {
  const result = s.applyResize({ axis: 'x', anchor: 'center', deltaM: 2 }, selection);
  assert.equal(result.frame.width, 6);
  assert.equal(result.openings[0].u0, 2.5);
  const undoSelection = { expectedRevision: board.revision, expectedVersion: result.source.version };
  const restored = s.undo(undoSelection);
  assert.equal(restored.frame.width, 4);
  assert.equal(board.get(wall.id), wall);
  assert.equal(board.revision, 3);
  console.log({ revision: board.revision, restoredVersion: restored.source.version, tris: restored.sector.tris() });
} finally {
  s.dispose();
}
