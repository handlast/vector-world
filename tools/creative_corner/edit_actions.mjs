// Pure post-placement edit helpers for Creative Corner (P0 E1-E5).
// Single source of truth for remove/undo/selection/empty-board & mobile viewport safety.

export function resolveSelectionAfterUndo(board, entry) {
  if (entry?.instanceId && board.has(entry.instanceId)) return entry.instanceId;
  const remaining = board.list();
  return remaining.length ? remaining.at(-1).id : null;
}

export function resolveSelectionAfterRemove(board, removedId) {
  const remaining = board.list();
  if (!remaining.length) return null;
  const found = remaining.find(r => r.id !== removedId);
  return found ? found.id : null;
}

export function canRemoveSelected(board, { selected, revision, head, closed = false, placing = false, rotationOpen = false, resizing = false, selectedGesture = false } = {}) {
  if (closed || placing || rotationOpen || resizing || selectedGesture) return false;
  if (!selected || typeof selected !== 'string') return false;
  if (!selected.startsWith(board.hostScope + '/')) return false; // Never delete seed city or foreign scope
  if (revision !== undefined && revision !== board.revision) return false;
  if (head !== undefined && head !== board.historyHead) return false;
  return board.has(selected);
}

export function removeSelectedPart(board, { selected, expectedRevision, expectedHead, playPlacementSound = null } = {}) {
  if (!canRemoveSelected(board, { selected, revision: expectedRevision, head: expectedHead })) {
    return { removed: false, reason: 'REMOVE_GUARD_BLOCKED', nextSelected: selected && board.has(selected) ? selected : null, entry: null };
  }
  const record = board.get(selected);
  const entry = board.remove(selected, { expectedRevision, expectedVersion: record.version });
  // E5: Never play placement sound on delete.
  void playPlacementSound;
  return {
    removed: true,
    removedId: selected,
    entry,
    nextSelected: resolveSelectionAfterRemove(board, selected),
    emptyBoard: board.list().length === 0,
  };
}

export function shouldIgnoreDeleteKey(event = {}) {
  const key = event.key;
  if (key !== 'Delete' && key !== 'Backspace') return true;
  if (event.repeat || event.ctrlKey || event.metaKey || event.altKey) return true;
  const target = event.target;
  if (target && typeof target.matches === 'function' && target.matches('input,select,textarea,[contenteditable="true"]')) return true;
  return false;
}

export function clampControlsSlot(preferredX, preferredY, width, height, viewportW, viewportH, pad = 7) {
  const minX = width / 2 + pad;
  const maxX = Math.max(minX, viewportW - width / 2 - pad);
  const minY = height / 2 + pad;
  const maxY = Math.max(minY, viewportH - height / 2 - pad);
  return [
    Math.max(minX, Math.min(maxX, preferredX)),
    Math.max(minY, Math.min(maxY, preferredY)),
  ];
}

export function emptyBoardUiState(board, { selected, head, initialHead } = {}) {
  const count = board.list().length;
  const hasSelected = count > 0 && !!selected && board.has(selected);
  return {
    count,
    hasSelected,
    moveDisabled: !hasSelected,
    removeDisabled: !hasSelected,
    undoDisabled: head === initialHead,
    showHandles: hasSelected,
    showOutline: hasSelected,
  };
}
