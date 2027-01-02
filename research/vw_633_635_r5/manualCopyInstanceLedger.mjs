import { createManualVectorPart, deepFreezeClone } from './manualVectorPartPort.mjs';

function assertNonEmptyId(id, label) {
  if (typeof id !== 'string' || !id.trim()) throw new Error(`INVALID_ID:${label}`);
}

export class ManualCopyInstanceLedger {
  constructor(hostScope = 'canvas_a') {
    assertNonEmptyId(hostScope, 'hostScope');
    this.hostScope = hostScope;
    this._prototypes = new Map();
    this._instances = new Map();
    this._history = [];
    this._retiredInstanceIds = new Set(); // tombstone guard across ALL creations (register + copy)
    this._seq = 0;
    this._generation = 0;
    this.revision = 0;
  }

  _assertScoped(id, label) {
    assertNonEmptyId(id, label);
    const prefix = `${this.hostScope}/`;
    if (!id.startsWith(prefix) || id.length <= prefix.length) {
      throw new Error(`CROSS_SCOPE_ID:${label}=${id} (expected prefix ${prefix})`);
    }
  }

  registerPrototype(proto) {
    if (!proto || typeof proto !== 'object') throw new Error('INVALID_PROTOTYPE');
    this._assertScoped(proto.id, 'prototype.id');
    if (this._prototypes.has(proto.id)) throw new Error(`PROTOTYPE_ALREADY_EXISTS:${proto.id}`);
    if (this._instances.has(proto.id) || this._retiredInstanceIds.has(proto.id)) {
      throw new Error(`IDENTITY_CONFLICT_WITH_INSTANCE:${proto.id}`);
    }
    const { part } = createManualVectorPart({
      id: proto.id,
      role: proto.role,
      color: proto.color ?? 0x9aa2aa,
      origin: proto.origin,
      widthM: proto.widthM ?? 2.0,
      depthM: proto.depthM ?? 0.3,
      baseY: proto.baseY ?? 0,
      height: proto.height ?? 3.0,
      yawRad: proto.yawRad ?? 0,
      lod: proto.lod ?? 'detail',
      seedVal: proto.seedVal ?? 0.1,
    });
    const frozen = deepFreezeClone({
      id: part.id,
      role: part.role,
      lod: part.lod,
      origin: [...part.origin],
      widthM: part.meta.widthM,
      depthM: part.meta.depthM,
      height: part.meta.height,
      color: part.color,
      baseY: part.meta.baseY,
      yawRad: part.yaw,
      seedVal: part.seedVal,
      sourceBound: true,
    });
    this._prototypes.set(frozen.id, frozen);
    return frozen;
  }

  getPrototype(prototypeId) { return this._prototypes.get(prototypeId) ?? null; }

  copyPrototype(prototypeId, { instanceId = null, offset = [0, 0] } = {}) {
    const proto = this._prototypes.get(prototypeId);
    if (!proto) throw new Error(`UNKNOWN_PROTOTYPE:${String(prototypeId)}`);
    if (!Array.isArray(offset) || offset.length !== 2 ||
        !Number.isFinite(offset[0]) || !Number.isFinite(offset[1])) {
      throw new Error('INVALID_OFFSET');
    }
    let nextId = instanceId;
    if (nextId == null) {
      do { nextId = `${this.hostScope}/inst_${++this._seq}`; }
      while (this._instances.has(nextId) || this._prototypes.has(nextId) || this._retiredInstanceIds.has(nextId));
    }
    const origin = [proto.origin[0] + offset[0], proto.origin[1] + offset[1]];
    createManualVectorPart({
      id: nextId, role: proto.role, color: proto.color, origin,
      widthM: proto.widthM, depthM: proto.depthM, baseY: proto.baseY,
      height: proto.height, yawRad: proto.yawRad, lod: proto.lod, seedVal: proto.seedVal,
    });
    return this.addInstance({
      id: nextId, prototypeId: proto.id, prototypeSnapshot: proto,
      role: proto.role, lod: proto.lod, origin,
      widthM: proto.widthM, depthM: proto.depthM, height: proto.height,
      color: proto.color, baseY: proto.baseY, yawRad: proto.yawRad, seedVal: proto.seedVal,
    });
  }

  // Shared identity and history for prototype copies and already validated city parts.
  _assertAvailable(nextId) {
    this._assertScoped(nextId, 'instanceId');
    if (this._prototypes.has(nextId)) {
      throw new Error(`INSTANCE_PROTOTYPE_COLLISION:${nextId}`);
    }
    if (this._instances.has(nextId)) throw new Error(`DUPLICATE_INSTANCE_ID:${nextId}`);
    // VW-634-R5: forbid reusing a retired instance ID across generations (prevents cross-generation aliasing)
    if (this._retiredInstanceIds.has(nextId)) {
      throw new Error(`RETIRED_INSTANCE_ID_REUSE:${nextId}`);
    }
  }

  addInstance(record) {
    this._assertAvailable(record.id);
    const generation = ++this._generation;
    const rec = deepFreezeClone({ ...record, generation, version: ++this.revision });
    this._instances.set(rec.id, rec);
    this._history.push({ type: 'add', instanceId: rec.id, generation, snapshot: rec });
    return rec;
  }

  // Build and freeze the whole stroke before publishing even its first member.
  // All children share a revision, but retain independent generations and IDs.
  addInstances(records) {
    if (!Array.isArray(records) || !records.length) throw new Error('EMPTY_BATCH');
    const ids = new Set(), version = this.revision + 1;
    const snapshots = Object.freeze(records.map((record, index) => {
      const rec = deepFreezeClone({ ...record, generation: this._generation + index + 1, version });
      this._assertAvailable(rec.id);
      if (ids.has(rec.id)) throw new Error(`DUPLICATE_INSTANCE_ID:${rec.id}`);
      ids.add(rec.id);
      return rec;
    }));
    const entry = Object.freeze({ type: 'addBatch', instanceId: snapshots[0].id, snapshots });
    for (const rec of snapshots) this._instances.set(rec.id, rec);
    this._generation += snapshots.length;
    this.revision = version;
    this._history.push(entry);
    return snapshots;
  }

  editPart(instanceId, part) {
    const snapshot = this._instances.get(instanceId);
    if (!snapshot || part.id !== instanceId) throw new Error('INSTANCE_MISMATCH');
    const rec = deepFreezeClone({ ...snapshot, part, version: ++this.revision });
    this._instances.set(instanceId, rec);
    this._history.push({ type: 'edit', instanceId, snapshot });
    return rec;
  }

  // Shared-opening pair: freeze and validate identities before any write,
  // publish one revision and one reversible history item for both hosts.
  editParts(parts) {
    if(!Array.isArray(parts)||parts.length!==2)throw Error('INVALID_EDIT_BATCH');
    return this.#editBatch(parts);
  }

  editFurnitureParts(parts){
    if(!Array.isArray(parts)||parts.length<2||parts[0]?.meta?.construction!=='woodTable'||parts.slice(1).some(p=>p?.meta?.construction!=='deskBook'||p.meta.deskAnchor?.hostId!==parts[0].id))throw Error('INVALID_FURNITURE_EDIT_BATCH');
    return this.#editBatch(parts);
  }

  #editBatch(parts){
    const version=this.revision+1,ids=new Set(),snapshots=[],next=[];
    for(const part of parts){
      const before=this._instances.get(part?.id);
      if(!before||ids.has(part.id))throw Error('INVALID_EDIT_BATCH_ID');
      ids.add(part.id);snapshots.push(before);next.push(deepFreezeClone({...before,part,version}));
    }
    const entry=Object.freeze({type:'editBatch',instanceId:next[0].id,snapshots:Object.freeze(snapshots)});
    for(const r of next)this._instances.set(r.id,r);
    this.revision=version;this._history.push(entry);return Object.freeze(next);
  }

  // Narrow compound fitted floor transaction: one new floor, one existing door.
  addFloorAndEditDoor(record,part){
    this._assertAvailable(record.id);const before=this._instances.get(part.id);
    if(!before||part.id===record.id)throw Error('FLOOR_FIT_IDENTITY');
    const version=this.revision+1,newFloor=deepFreezeClone({...record,generation:this._generation+1,version}),nextDoor=deepFreezeClone({...before,part,version});
    const entry=Object.freeze({type:'floorFit',instanceId:newFloor.id,snapshot:before,added:newFloor});
    this._instances.set(newFloor.id,newFloor);this._instances.set(nextDoor.id,nextDoor);this._generation++;this.revision=version;this._history.push(entry);
    return Object.freeze([newFloor,nextDoor]);
  }

  deleteInstance(instanceId) {
    const existing = this._instances.get(instanceId);
    if (!existing) throw new Error(`UNKNOWN_INSTANCE:${String(instanceId)}`);
    this.revision++;
    this._instances.delete(instanceId);
    this._retiredInstanceIds.add(instanceId);
    this._history.push({ type: 'delete', instanceId, generation: existing.generation, snapshot: existing });
    return existing;
  }

  undoLast() {
    const last = this._history.pop();
    if (!last) return null;
    this.revision++;
    if(last.type==='floorFit'){this._instances.delete(last.added.id);this._retiredInstanceIds.add(last.added.id);this._instances.set(last.snapshot.id,last.snapshot);}
    else if (last.type === 'editBatch') {
      for(const r of last.snapshots)this._instances.set(r.id,r);
    } else if (last.type === 'edit') {
      this._instances.set(last.instanceId, last.snapshot);
    } else if (last.type === 'addBatch') {
      for (const { id } of last.snapshots) {
        this._instances.delete(id);
        this._retiredInstanceIds.add(id);
      }
    } else if (last.type === 'add') {
      this._instances.delete(last.instanceId);
      this._retiredInstanceIds.add(last.instanceId);
    } else if (last.type === 'delete') {
      if (this._prototypes.has(last.instanceId)) {
        throw new Error(`UNDO_IDENTITY_CONFLICT_WITH_PROTOTYPE:${last.instanceId}`);
      }
      if (this._instances.has(last.instanceId)) {
        throw new Error(`UNDO_IDENTITY_COLLISION:${last.instanceId}`);
      }
      this._instances.set(last.instanceId, last.snapshot);
      this._retiredInstanceIds.delete(last.instanceId);
    }
    return last;
  }

  listInstances() { return Object.freeze([...this._instances.values()].sort((a, b) => a.generation - b.generation)); }
  getInstance(instanceId) { return this._instances.get(instanceId) ?? null; }
}
