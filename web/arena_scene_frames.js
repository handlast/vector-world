// A new battlefield arrives as ordered JSON then full VEC1 on the same socket.
// Commit the pair together so there is no frame with a new HUD and empty city.
export class ArenaSceneFrames {
  constructor() {
    this.reconnect();
  }

  reconnect() {
    this.pending = null;
    this.newArena = true;
  }

  expectRestart() {
    this.newArena = true;
  }

  stage(snapshot, current, vectorMode) {
    const reset = this.newArena || !current || snapshot.scene_id !== current.scene_id
      || snapshot.tick < current.tick || this.pending !== null;
    this.newArena = false;
    const next = { snapshot, reset };
    if (vectorMode && reset) {
      this.pending = next;
      return null;
    }
    this.pending = null;
    return next;
  }

  take() {
    const pending = this.pending;
    this.pending = null;
    return pending;
  }
}

export function isCompleteVectorSnapshot(buffer) {
  if (!(buffer instanceof ArrayBuffer) || buffer.byteLength < 24) return false;
  const header = new DataView(buffer);
  const flags = header.getUint32(4, true);
  const count = header.getUint32(8, true);
  const actorCount = (flags & 2) !== 0 ? header.getUint32(16, true) : 0;
  return header.getUint32(0, true) === 0x31434556 && (flags & 1) !== 0
    && count > 0 && header.getUint32(12, true) === count
    && buffer.byteLength >= 24 + (count + actorCount) * 16;
}
