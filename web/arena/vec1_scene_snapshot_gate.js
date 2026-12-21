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

// The scene gate and renderer must agree on the complete wire layout. Without
// this check a truncated material tail could erase a perfectly good scene.
export const VEC1_FLAG_MAT16 = 16;
export const VEC1_FLAG_MAT1024 = 32;

export function vectorFrameHeader(buffer, offset = 0) {
  if (!(buffer instanceof ArrayBuffer) || !Number.isSafeInteger(offset) || offset < 0 || offset % 4 !== 0 || buffer.byteLength - offset < 24) return null;
  const header = new Uint32Array(buffer, offset, 6);
  const [magic, flags, count, entries, actors] = header;
  if (magic !== 0x31434556 || (flags & ~(15 | VEC1_FLAG_MAT16 | VEC1_FLAG_MAT1024)) || (!(flags & 2) && actors)) return null;
  const full = Boolean(flags & 1);
  if (full ? (!count || entries !== count || (flags & 8))
           : (entries > count || (flags & 4) || (!entries && (flags & 8)))) return null;
  const wide = Boolean(flags & VEC1_FLAG_MAT16);
  if ((flags & VEC1_FLAG_MAT1024) && !wide) return null;
  if (wide && !(flags & 12)) return null;
  const materialBytes = (flags & 12) ? (wide ? 2 : 1) : 0;
  const stride = (full ? 16 : 20) + materialBytes;
  return buffer.byteLength - offset === 24 + entries * stride + actors * 16 ? header : null;
}

export function isCompleteVectorSnapshot(buffer, offset = 0) {
  const header = vectorFrameHeader(buffer, offset);
  return Boolean(header && (header[1] & 1));
}
