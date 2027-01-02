import {isDeskBook,validateBookPart,validateBookGroups,validateBooksClearance,bookHost,reanchorBookEdit,followBookHost} from '../../tools/creative_corner/desk_book.mjs';
import {isFurnitureRecipe,validateFurniturePart,validateFurnitureGroups,validateFurnitureClearance} from '../../tools/creative_corner/furniture_table.mjs';
import {hasWindowSlider,validateWindowSliderClearance} from '../../tools/creative_corner/window_slider.mjs';
import {validateFloorShaftPart} from '../../tools/creative_corner/floor_shaft.mjs';
import {hasWindowSash,validateWindowSashClearance} from '../../tools/creative_corner/window_sash.mjs';
import {validateLogJointPart} from '../../tools/creative_corner/log_wall.mjs';
import {floorDoorPlan,validateFloorFitPart,validateFloorFitGroups,validateFloorFitClearance} from '../../tools/creative_corner/floor_door_fit.mjs';
import {hasWindowCraft} from '../../tools/creative_corner/window_craft.mjs';
import {validateCeilingPart,validateCeilingGroups,validateCeilingClearance} from '../../tools/creative_corner/ceiling.mjs';
import {hasDoorLeaf,validateDoorLeafClearance} from '../../tools/creative_corner/door_leaf.mjs';
import {validateStairPart,validateStairGroups,validateStairClearance} from '../../tools/creative_corner/direct_stair.mjs';
import {validateRoundFloorPart,validateRoundFloorGroups} from '../../tools/creative_corner/round_floor.mjs';
// VW-636: Minimal controlled shared atomic edit transaction port.
// Reuses MANUAL-PART-1's ManualCopyInstanceLedger, createManualVectorPart, and
// resizeManualMemberAxis without rewriting existing verified behavior.
// Reserves previewControlledEdit / applyControlledEdit for VW-659 (no material/layer/opening logic here).
import {bakeCreativeParts,deriveCreativeParts} from '../../tools/creative_corner/creative_material_consumer.mjs';
import {validateOpeningsForPart} from '../../tools/creative_corner/wall_openings.mjs';
import {validateRoofConfig,detectClosedWallLoops,detectDomeWallLoops,deriveRoofParts} from '../../tools/creative_corner/roof_generator.mjs';
import {domeHeight} from '../../tools/creative_corner/roof_dome.mjs';
import {hasSharedDoor,validateSharedOpeningGroups} from '../../tools/creative_corner/round_aperture.mjs';
import { bakeSector } from '../../web/tw-buildings/city/bake.mjs';
import {
  createManualVectorPart,
  deepFreezeClone,
} from '../vw_633_635_r5/manualVectorPartPort.mjs';
import { ManualCopyInstanceLedger } from '../vw_633_635_r5/manualCopyInstanceLedger.mjs';
import { resizeManualMemberAxis } from '../vw_633_635_r5/manualMemberAxisResize.mjs';
import { moveManualMember, validateManualPartState } from './manualPartMove.mjs';

export { createManualVectorPart, resizeManualMemberAxis, moveManualMember, validateManualPartState };

const CREATE_FIELDS = new Set([
  'id', 'role', 'color', 'origin', 'widthM', 'height', 'depthM',
  'yawRad', 'lod', 'baseY', 'seedVal', 'tiltRad', 'construction',
  'surfaceFinish', 'uvAnchorMode', 'grainAxis', 'openings', 'roof', 'connections', 'roundFloor', 'stair', 'ceiling', 'floorFit', 'logJoint', 'floorShaft', 'furnitureHost', 'shaftRail', 'deskAnchor',
]);
const DISPATCH_OPS = new Set(['add', 'move', 'resize', 'remove', 'copy', 'undo']);
const DISPATCH_FIELDS = {
  add: new Set(['op', 'hostScope', 'spec']),
  move: new Set(['op', 'hostScope', 'id', 'dxM', 'dzM', 'dyM']),
  resize: new Set(['op', 'hostScope', 'id', 'axis', 'deltaM', 'anchor']),
  remove: new Set(['op', 'hostScope', 'id']),
  copy: new Set(['op', 'hostScope', 'id', 'newId', 'offset']),
  undo: new Set(['op', 'hostScope']),
};

function assertPlainObject(val, err) {
  if (!val || typeof val !== 'object' || Array.isArray(val)) throw new Error(err);
}

// Canonical, non-writing creation preview used by both board.create and editor ghosts.
export function buildManualPartFromSpec(rawSpec) {
  assertPlainObject(rawSpec, 'INVALID_SPEC');
  for (const key of Object.keys(rawSpec)) {
    if (!CREATE_FIELDS.has(key)) throw new Error(`UNKNOWN_FIELD:${key}`);
  }
  const { tiltRad = 0, construction, surfaceFinish, uvAnchorMode, grainAxis, openings, roof, connections, roundFloor, stair, ceiling, floorFit, logJoint, floorShaft, furnitureHost, shaftRail, deskAnchor, ...spec } = rawSpec;
  // Optional declarative creative shape ID only; source remains one vector rectangle.
  if(construction!==undefined && (typeof construction!=='string'||!/^[a-zA-Z][a-zA-Z0-9]{0,31}$/.test(construction)))throw Error('INVALID_CONSTRUCTION_ID');
  if(surfaceFinish!==undefined && (typeof surfaceFinish!=='string'||!/^[a-z][a-z0-9_]{0,31}$/.test(surfaceFinish)))throw Error('INVALID_SURFACE_FINISH_ID');
  if(uvAnchorMode!==undefined && uvAnchorMode!=='local' && uvAnchorMode!=='world')throw Error('INVALID_UV_ANCHOR_MODE');
  if(grainAxis!==undefined && grainAxis!=='x' && grainAxis!=='y')throw Error('INVALID_GRAIN_AXIS');
  if (!Object.hasOwn(spec, 'id') || !spec.id) throw new Error('INVALID_ID');
  if (typeof tiltRad !== 'number' || !Number.isFinite(tiltRad)) {
    throw new Error(`NON_FINITE_INPUT:tiltRad=${String(tiltRad)}`);
  }
  const { part } = createManualVectorPart(spec);
  if (tiltRad !== 0) {
    const [u, v] = part.poly[0];
    const c = Math.cos(tiltRad), s = Math.sin(tiltRad);
    part.poly = part.poly.map(([x, y]) => [
      u + (x - u) * c - (y - v) * s, v + (x - u) * s + (y - v) * c,
    ]);
  }
  const extraMeta = {};
  if (construction !== undefined) extraMeta.construction = construction;
  if (surfaceFinish !== undefined) extraMeta.surfaceFinish = surfaceFinish;
  if (uvAnchorMode !== undefined) extraMeta.uvAnchorMode = uvAnchorMode;
  if (grainAxis !== undefined) extraMeta.grainAxis = grainAxis;
  if(openings!==undefined)extraMeta.openings=openings;
  if(roof!==undefined)extraMeta.roof=roof;
  if(connections!==undefined)extraMeta.connections=connections;
  if(roundFloor!==undefined)extraMeta.roundFloor=roundFloor;
  if(stair!==undefined)extraMeta.stair=stair;
  if(ceiling!==undefined)extraMeta.ceiling=ceiling;
  if(floorFit!==undefined)extraMeta.floorFit=floorFit;
  if(floorShaft!==undefined)extraMeta.floorShaft=floorShaft;
  if(shaftRail!==undefined)extraMeta.shaftRail=shaftRail;
  if(logJoint!==undefined)extraMeta.logJoint=logJoint;
  if(furnitureHost!==undefined)extraMeta.furnitureHost=furnitureHost;
  if(deskAnchor!==undefined)extraMeta.deskAnchor=deskAnchor;
  if (Object.keys(extraMeta).length > 0) part.meta = { ...part.meta, ...extraMeta };
  return validateBuildingMeta(resizeManualMemberAxis(part));
}

// Only authored canonical parents pass this gate. Derived clip/roof geometry
// uses its own geometric validation rather than mistaken rectangle metadata.
export function validateBuildingMeta(part){
 const m=part.meta??{};
 validateBookPart(part);validateFurniturePart(part);validateLogJointPart(part);validateFloorShaftPart(part);validateFloorFitPart(part);validateRoundFloorPart(part);validateStairPart(part);validateCeilingPart(part);
 if(m.connections!==undefined){
  if(!Array.isArray(m.connections)||m.connections.length>32||m.connections.some(c=>!c||Object.keys(c).some(k=>!['targetId','kind'].includes(k))||typeof c.targetId!=='string'||!c.targetId.startsWith(part.id.split('/')[0]+'/')||c.targetId===part.id||!['WALL_CONTINUATION','WALL_CORNER_JOIN','WALL_T_JUNCTION'].includes(c.kind)))throw Error('INVALID_CONNECTIONS');
 }
 if(m.openings!==undefined){validateOpeningsForPart(part,m.openings);if(m.openings.length)deriveCreativeParts(part);}
 if(['logWall','stoneWall'].includes(m.construction)&&!m.openings?.length)deriveCreativeParts(part);
 if(['floorPlanks','ceramicFloor','stoneFloor'].includes(m.construction))deriveCreativeParts(part);
 if(m.roof===undefined&&m.construction!=='roof')return part;
 if(m.construction!=='roof'||!m.roof||m.openings?.length)throw Error('INVALID_ROOF_RECIPE');
 const cfg=validateRoofConfig(m.roof),scope=part.id.split('/')[0]+'/';
 if((cfg.style==='dome'?(cfg.wallIds.length<8||cfg.wallIds.length>64):cfg.wallIds.length!==(cfg.footprintKind==='rectangle'?4:6))||cfg.wallIds.some(id=>!id.startsWith(scope)||id===part.id))throw Error('INVALID_ROOF_WALL_BINDING');
 const equal=(a,b)=>Math.abs(a-b)<1e-6*Math.max(1,Math.abs(b));
 if(!equal(m.widthM,cfg.spanX+2*cfg.overhangM)||!equal(m.depthM,cfg.spanZ+2*cfg.overhangM))throw Error('ROOF_EDIT_USE_PARAMS');
 const theta=cfg.style==='flat'?0:cfg.pitchDeg*Math.PI/180,run=cfg.ridgeAxis==='x'?cfg.spanZ:cfg.spanX,
   rise=cfg.style==='flat'?0:(cfg.style==='shed'?run:run/2)*Math.tan(theta),
   h=cfg.style==='dome'?domeHeight(cfg):Math.max(cfg.thicknessM,rise+cfg.thicknessM/Math.max(.2,Math.cos(theta)));
 if(!equal(m.height,h)||!equal(m.baseY,cfg.eaveY+cfg.elevationOffsetM))throw Error('ROOF_EDIT_USE_PARAMS');
 if(Math.abs(part.poly[1][1]-part.poly[0][1])>1e-6)throw Error('ROOF_TILT_UNSUPPORTED');
 deriveRoofParts(part);
 return part;
}

export class ManualPartTransactionPort {
  #ledger;
  #busy = false;
  #reentered = false;
  #restored = new WeakSet();
  #heads = new WeakMap();

  // Receipts identify actual undo entries, even across intervening edits + undo.
  get historyDepth() { return this.#ledger._history.length; }
  get historyHead() {
    const entry = this.#ledger._history.at(-1);
    if (!entry) return null;
    if (!this.#heads.has(entry)) this.#heads.set(entry, Symbol('history entry'));
    return this.#heads.get(entry);
  }

  #assertIdle() {
    if (this.#busy) {
      this.#reentered = true;
      throw new Error('REENTRANT_EDIT');
    }
  }

  // Prepare synchronously before writing. Catching a rejected nested command
  // inside a transform cannot turn the enclosing command into a valid one.
  #prepare(fn) {
    this.#assertIdle();
    this.#busy = true;
    this.#reentered = false;
    try {
      const result = fn();
      if (this.#reentered) throw new Error('REENTRANT_EDIT');
      return result;
    } finally {
      this.#busy = false;
    }
  }

  #check(opts, record) {
    const { expectedRevision, expectedVersion } = opts;
    if (expectedRevision !== undefined && expectedRevision !== this.revision) {
      throw new Error('STALE_REVISION');
    }
    if (expectedVersion !== undefined) {
      if (!record || record.version !== expectedVersion) throw new Error('STALE_VERSION');
      // Undo reinstates the exact old record. Version alone is now ambiguous,
      // but an untouched neighbor remains eligible for legacy version checks.
      if (expectedRevision === undefined && this.#restored.has(record)) {
        throw new Error('STALE_VERSION:EXPECTED_REVISION_REQUIRED');
      }
    }
  }

  #validateSharedNext(replacements=[],removed=[]) {
    const m=new Map(this.list().map(r=>[r.id,r]));
    for(const id of removed)m.delete(id);
    for(const r of replacements)m.set(r.id,{version:this.revision+1,generation:1,...m.get(r.id),...r});
    const next=[...m.values()],edited=new Set(replacements.map(r=>r.id));
    // Only desk anchors consume the prospective transaction version. Preserve
    // the existing shared-opening/floor/roof validation inputs verbatim.
    const bookNext=next.map(r=>edited.has(r.id)?{...r,version:this.revision+1}:r);
    validateBookGroups(bookNext);validateFurnitureGroups(next);validateFloorFitGroups(next);validateRoundFloorGroups(next);validateStairGroups(next);validateCeilingGroups(next);
    if(next.some(r=>isDeskBook(r.part)||isFurnitureRecipe(r.part?.meta?.construction)||r.part?.meta?.floorFit||r.part?.meta?.roundFloor||r.part?.meta?.shaftRail||r.part?.meta?.stair||r.part?.meta?.ceiling||hasDoorLeaf(r.part)||hasWindowCraft(r.part)||hasWindowSash(r.part)||hasWindowSlider(r.part)||r.part?.meta?.roof?.rafters!==undefined||r.part?.meta?.surfaceFinish==='fieldstone')){
      const b=bakeCreativeParts(next.map(r=>r.part),{owner:this.hostScope,handcraftA:true});
      try{validateBooksClearance(bookNext,b);validateFurnitureClearance(next,b);validateFloorFitClearance(next,b);validateStairClearance(next,b);validateDoorLeafClearance(next,b);validateWindowSashClearance(next,b,null,new Map(this.list().map(r=>[r.id,r.part])));validateWindowSliderClearance(next,b,null,new Map(this.list().map(r=>[r.id,r.part])));validateCeilingClearance(next,b);}finally{b.geometry.dispose();}
    }
    return validateSharedOpeningGroups(next);
  }

  constructor(scope = 'manual') {
    this.#ledger = new ManualCopyInstanceLedger(scope);
  }

  get hostScope() { return this.#ledger.hostScope; }
  get revision() { return this.#ledger.revision; }
  list() { return this.#ledger.listInstances(); }
  has(id) { return this.#ledger.getInstance(id) !== null; }
  isRetired(id) { return this.#ledger._retiredInstanceIds.has(id); }

  get(id) {
    if (typeof id !== 'string' || !id.trim()) throw new Error('INVALID_ID');
    const rec = this.#ledger.getInstance(id);
    if (!rec) {
      if (this.#ledger._retiredInstanceIds.has(id)) throw new Error(`RETIRED_INSTANCE_ID:${id}`);
      throw new Error(`UNKNOWN_INSTANCE:${id}`);
    }
    return rec;
  }

  _assertHostScope(hostScope) {
    if (hostScope !== undefined && hostScope !== this.hostScope) {
      throw new Error(`CROSS_HOST_COMMAND:got=${String(hostScope)} expected=${this.hostScope}`);
    }
  }

  create(rawSpec, opts = {}) {
    const record = this.#prepare(() => {
      this.#check(opts);
      const r=this.#createRecord(rawSpec);this.#validateSharedNext([r]);return r;
    });
    return this.#ledger.addInstance(record);
  }

  // The candidate remains bound to this port. Callers can preflight its exact
  // frozen parts, including derived geometry, before a single ledger write.
  previewCreateBatch(rawSpecs, opts = {}) {
    return this.#prepare(() => {
      const { expectedRevision, expectedHead } = opts;
      if (expectedRevision === undefined) throw new Error('EXPECTED_REVISION_REQUIRED');
      this.#check({ expectedRevision });
      if (expectedHead !== this.historyHead) throw new Error('STALE_HISTORY_HEAD');
      if (!Array.isArray(rawSpecs) || !rawSpecs.length) throw new Error('EMPTY_BATCH');
      const seen = new Set();
      const records = Object.freeze(Array.from(rawSpecs, spec => {
        const record = this.#createRecord(spec);
        this.#ledger._assertAvailable(record.id);
        if (seen.has(record.id)) throw new Error(`DUPLICATE_INSTANCE_ID:${record.id}`);
        seen.add(record.id);
        return Object.freeze(record);
      }));
      this.#validateSharedNext(records);
      let active = true;
      return Object.freeze({
        parts: Object.freeze(records.map(record => record.part)),
        revision: expectedRevision,
        cancel: () => { this.#assertIdle(); active = false; },
        commit: () => {
          this.#assertIdle();
          if (!active || this.revision !== expectedRevision || this.historyHead !== expectedHead) {
            throw new Error('STALE_PREVIEW');
          }
          active = false;
          return this.#ledger.addInstances(records);
        },
      });
    });
  }

  // One explicit intent computes both records from live room geometry.
  previewFloorDoorFit(point,options,opts={}){
    return this.#prepare(()=>{
      if(opts.expectedRevision===undefined||opts.expectedHead!==this.historyHead)throw Error('FLOOR_FIT_STALE_REQUEST');
      this.#check({expectedRevision:opts.expectedRevision});
      const plan=floorDoorPlan(this.list(),point,options),record=this.#createRecord(plan.spec),before=plan.host;
      this.#ledger._assertAvailable(record.id);
      const door=validateBuildingMeta(validateManualPartState(deepFreezeClone(plan.door),{owner:'floor_fit_edit'}));
      this.#validateSharedNext([record,{...before,part:door}]);
      let active=true;return Object.freeze({parts:Object.freeze([record.part,door]),revision:opts.expectedRevision,
        cancel:()=>{this.#assertIdle();active=false;},
        commit:()=>{this.#assertIdle();if(!active||this.revision!==opts.expectedRevision||this.historyHead!==opts.expectedHead||this.#ledger.getInstance(before.id)!==before)throw Error('STALE_PREVIEW');
          active=false;return this.#ledger.addFloorAndEditDoor(record,door);}
      });
    });
  }

  #createRecord(rawSpec) {
    const part = buildManualPartFromSpec(rawSpec);
    if(isDeskBook(part))bookHost(part,this.list());
    if(hasSharedDoor(part))throw Error('SHARED_DOOR_USE_EXISTING_PAIR');
    if(part.meta?.connections?.some(c=>!this.has(c.targetId)))throw Error('INVALID_CONNECTION_HOST');
    if(part.meta?.roof){
      const cfg=part.meta.roof,loops=(cfg.style==='dome'?detectDomeWallLoops:detectClosedWallLoops)(this.list(),{wallIds:cfg.wallIds,revision:this.revision,expectedRevision:this.revision});
      const loop=loops.find(l=>l.wallIds.length===cfg.wallIds.length&&l.wallIds.every(id=>cfg.wallIds.includes(id)));
      if(!loop||loop.footprintKind!==cfg.footprintKind||Math.abs(loop.spanX-cfg.spanX)>1e-5||Math.abs(loop.spanZ-cfg.spanZ)>1e-5||Math.hypot(...loop.center.map((v,i)=>v-part.origin[i]))>1e-5||Math.abs(loop.eaveY-cfg.eaveY)>1e-5||Math.abs(Math.sin((loop.yaw-part.yaw)/2))>1e-6||JSON.stringify(loop.wingFootprints)!==JSON.stringify(cfg.wingFootprints)||JSON.stringify(loop.domeRing)!==JSON.stringify(cfg.domeRing))throw Error('INVALID_ROOF_LIVE_WALL_BINDING');
    }
    return { id: part.id, sourceId: part.id, part };
  }

  copy(id, newId, offset = [0, 0], opts = {}) {
    const record = this.#prepare(() => {
      const before = this.get(id);
      this.#check(opts, before);
      const r=this.#copyRecord(before,newId,offset);this.#validateSharedNext([r]);return r;
    });
    return this.#ledger.addInstance(record);
  }

  #copyRecord({ part, sourceId }, newId, offset) {
    if (!Array.isArray(offset) || offset.length !== 2 ||
        typeof offset[0] !== 'number' || typeof offset[1] !== 'number' ||
        !Number.isFinite(offset[0]) || !Number.isFinite(offset[1])) {
      throw new Error('INVALID_OFFSET');
    }
    const origin = part.origin.map((value, i) => value + offset[i]);
    if(isDeskBook(part))throw Error('BOOK_COPY_USE_TOOL');
    if(part.meta?.roundFloor)throw Error('ROUND_FLOOR_COPY_UNSUPPORTED');
    if(part.meta?.ceiling)throw Error('CEILING_COPY_UNSUPPORTED');
    if(part.meta?.roof)throw Error('ROOF_COPY_UNSUPPORTED');
    if(hasSharedDoor(part))throw Error('SHARED_DOOR_COPY_UNSUPPORTED');
    const copied = validateBuildingMeta(resizeManualMemberAxis({ ...part, id: newId, origin }));
    return { id: newId, sourceId, part: copied };
  }

  // Generic controlled single-member edit transaction port.
  // Designed so downstream consumers (e.g. VW-659) can supply a validated part transform
  // without rewriting identity, revision, retirement, or undo invariants.
  previewControlledEdit(id, opts = {}) {
    return this.#prepare(() => {
      const { op = 'edit', transform } = opts;
      return this.#draft(id, opts, op, transform);
    });
  }

  #draft(id, opts, op, transform) {
    if (typeof op !== 'string' || !op.trim()) throw new Error('INVALID_OP');
    if (typeof transform !== 'function') throw new Error('INVALID_TRANSFORM');
    const before = this.get(id);
    const startRevision = this.revision;
    this.#check(opts, before);
    // Read candidate properties once, under the guard, before identity/bake checks.
    let candidate = deepFreezeClone(transform(before.part));
    assertPlainObject(candidate, 'INVALID_PART');
    if (candidate.id !== id) {
      throw new Error(`INSTANCE_ID_MUTATION:expected=${id} got=${String(candidate.id)}`);
    }
    if(isDeskBook(before.part))candidate=deepFreezeClone(reanchorBookEdit(candidate,before.part,this.get(before.part.meta.deskAnchor.hostId)));
    else if(isDeskBook(candidate))throw Error('BOOK_RECIPE_BOUND');
    const validatedPart = validateBuildingMeta(validateManualPartState(candidate, { owner: `vw636_tx_${op}` }));
    const attached=this.list().filter(r=>isDeskBook(r.part)&&r.part.meta.deskAnchor.hostId===id);
    if(attached.length&&validatedPart.meta?.construction!=='woodTable')throw Error('BOOK_TOP_EDGE_MOVE_FIRST');
    const moved=attached.map(r=>({...r,part:validateBuildingMeta(validateManualPartState(followBookHost(r.part,validatedPart,startRevision+1),{owner:'book_host_follow'}))}));
    const next=[{...before,part:validatedPart},...moved];
    this.#validateSharedNext(next);
    let active = true;
    return Object.freeze({
      op,
      id,
      sourceId: before.sourceId,
      generation: before.generation,
      baseVersion: before.version,
      revision: startRevision,
      part: validatedPart,
      ...(moved.length?{parts:Object.freeze(next.map(r=>r.part))}:{}),
      cancel: () => {
        this.#assertIdle();
        active = false;
      },
      commit: () => {
        this.#assertIdle();
        if (!active || this.revision !== startRevision) {
          throw new Error('STALE_PREVIEW');
        }
        if (this.#ledger._retiredInstanceIds.has(id)) {
          throw new Error(`RETIRED_INSTANCE_ID:${id}`);
        }
        const current = this.#ledger.getInstance(id);
        if (!current) throw new Error(`UNKNOWN_INSTANCE:${id}`);
        if (current.version !== before.version ||
            current.generation !== before.generation ||
            current.sourceId !== before.sourceId) {
          throw new Error('STALE_INSTANCE_STATE');
        }
        active = false;
        if(moved.length)return this.#ledger.editFurnitureParts(next.map(r=>r.part))[0];
        return this.#ledger.editPart(id, validatedPart);
      },
    });
  }

  // One canonical shared-opening transaction, not generic multi-member
  // mutation: only existing opening arrays may differ. Validate both source
  // versions and whole prospective topology and actual baked budget before
  // creating a committable draft.
  previewOpeningBatch(edits,opts={}) {
    return this.#prepare(()=>{
      if(opts.expectedRevision===undefined||opts.expectedHead!==this.historyHead)throw Error('SHARED_DOOR_STALE_REQUEST');
      this.#check({expectedRevision:opts.expectedRevision});
      if(!Array.isArray(edits)||edits.length!==2)throw Error('INVALID_SHARED_EDIT_BATCH');
      const ids=new Set(),before=[],next=[];
      const withoutOpenings=p=>{const meta={...p.meta};delete meta.openings;return {...p,meta};};
      for(const e of edits){
        if(!e||Object.keys(e).some(k=>!['id','expectedVersion','part'].includes(k))||ids.has(e.id)||!Number.isInteger(e.expectedVersion))throw Error('INVALID_SHARED_EDIT_BATCH');
        ids.add(e.id);const r=this.get(e.id);this.#check({expectedRevision:opts.expectedRevision,expectedVersion:e.expectedVersion},r);
        const p=deepFreezeClone(e.part);
        if(p.id!==r.id||JSON.stringify(withoutOpenings(p))!==JSON.stringify(withoutOpenings(r.part)))throw Error('SHARED_DOOR_GEOMETRY_MUTATION');
        const valid=validateBuildingMeta(validateManualPartState(p,{owner:'shared_opening_edit'}));
        if(!hasSharedDoor(r.part)&&!hasSharedDoor(valid))throw Error('SHARED_DOOR_NO_SHARED_EDIT');
        // This narrow port cannot change existing independent openings.
        const ordinary=q=>(q.meta?.openings??[]).filter(o=>!o.shared);
        if(JSON.stringify(ordinary(valid))!==JSON.stringify(ordinary(r.part)))throw Error('SHARED_DOOR_INDEPENDENT_OPENING_MUTATION');
        before.push(r);next.push({...r,part:valid});
      }
      const current=this.list();this.#validateSharedNext(next);
      const parts=current.map(r=>next.find(x=>x.id===r.id)?.part??r.part);
      const baked=bakeCreativeParts(parts,{handcraftA:true});baked.geometry.dispose();
      let active=true;
      return Object.freeze({
        parts:Object.freeze(next.map(r=>r.part)),
        revision:opts.expectedRevision,
        cancel:()=>{this.#assertIdle();active=false;},
        commit:()=>{
          this.#assertIdle();if(!active||this.revision!==opts.expectedRevision||this.historyHead!==opts.expectedHead||before.some(r=>this.#ledger.getInstance(r.id)!==r))throw Error('STALE_PREVIEW');
          active=false;return this.#ledger.editParts(next.map(r=>r.part));
        },
      });
    });
  }

  applyControlledEdit(id, opts) {
    return this.previewControlledEdit(id, opts).commit();
  }

  previewMove(id, moveSpec, opts = {}) {
    return this.#prepare(() => this.#draft(id, opts, 'move',
      part => moveManualMember(part, moveSpec)));
  }

  move(id, moveSpec, opts) {
    return this.previewMove(id, moveSpec, opts).commit();
  }

  previewResize(id, change, opts = {}) {
    return this.#prepare(() => {
      if (!change || typeof change !== 'object' || change.deltaM === undefined || change.axis === undefined) {
        throw new Error('INVALID_EDIT');
      }
      return this.#draft(id, opts, 'resize', part => resizeManualMemberAxis(part, change));
    });
  }

  resize(id, change, opts) {
    return this.previewResize(id, change, opts).commit();
  }

  remove(id, opts = {}) {
    this.#prepare(() => {this.#check(opts,this.get(id));if(this.list().some(r=>isDeskBook(r.part)&&r.part.meta.deskAnchor.hostId===id))throw Error('BOOK_TOP_EDGE_MOVE_FIRST');this.#validateSharedNext([],[id]);});
    return this.#ledger.deleteInstance(id);
  }

  undo(opts = {}) {
    this.#prepare(() => {
      this.#check(opts);
      if (opts.expectedHead !== undefined && opts.expectedHead !== this.historyHead) {
        throw new Error('STALE_HISTORY_HEAD');
      }
      if(opts.preValidate!==undefined){
        if(typeof opts.preValidate!=='function')throw Error('INVALID_PRE_VALIDATE');
        const last=this.#ledger._history.at(-1),m=new Map(this.list().map(r=>[r.id,r]));
        if(last?.type==='floorFit'){m.delete(last.added.id);m.set(last.snapshot.id,last.snapshot);}
        else if(last?.type==='editBatch')for(const r of last.snapshots)m.set(r.id,r);
        else if(last?.type==='edit'||last?.type==='delete')m.set(last.instanceId,last.snapshot);
        else if(last?.type==='addBatch')for(const r of last.snapshots)m.delete(r.id);
        else if(last?.type==='add')m.delete(last.instanceId);
        const result=opts.preValidate(deepFreezeClone([...m.values()].sort((a,b)=>a.generation-b.generation)));
        if(result===false||result?.then)throw Error('PRE_VALIDATE_REJECTED');
      }
    });
    const entry = this.#ledger.undoLast();
    if (entry && (entry.type === 'edit' || entry.type === 'delete')) this.#restored.add(entry.snapshot);
    if(entry?.type==='floorFit')this.#restored.add(entry.snapshot);
    if(entry?.type==='editBatch')for(const r of entry.snapshots)this.#restored.add(r);
    return entry;
  }

  // Use this entry point for queued user intent. Never default a missing
  // revision to the current one when replaying a previously captured command.
  dispatchAt(expectedRevision, input) {
    this.#assertIdle();
    if (expectedRevision === undefined) throw new Error('EXPECTED_REVISION_REQUIRED');
    this.#check({ expectedRevision });
    return this.#dispatch(input, expectedRevision);
  }

  dispatch(input) { return this.#dispatch(input); }

  #dispatch(input, capturedRevision) {
    const command = this.#prepare(() => deepFreezeClone(input));
    assertPlainObject(command, 'INVALID_COMMAND');
    const { op, hostScope, expectedRevision, expectedVersion } = command;
    this.#check({ expectedRevision });
    const opts = { expectedRevision: capturedRevision ?? expectedRevision, expectedVersion };
    this._assertHostScope(hostScope);
    if (typeof op !== 'string' || !DISPATCH_OPS.has(op)) {
      throw new Error(`UNKNOWN_OP:${String(op)}`);
    }
    const allowed = DISPATCH_FIELDS[op];
    for (const key of Object.keys(command)) {
      if (key === 'expectedRevision' || (allowed.has('id') && key === 'expectedVersion')) continue;
      if (!allowed.has(key)) throw new Error(`UNKNOWN_FIELD:${key}`);
    }
    if (op === 'add') return this.create(command.spec, opts);
    if (op === 'move') {
      const { id, dxM, dzM, dyM } = command;
      const moveSpec = {};
      if (dxM !== undefined) moveSpec.dxM = dxM;
      if (dzM !== undefined) moveSpec.dzM = dzM;
      if (dyM !== undefined) moveSpec.dyM = dyM;
      return this.move(id, moveSpec, opts);
    }
    if (op === 'resize') {
      const { id, axis, deltaM, anchor } = command;
      return this.resize(id, { axis, deltaM, anchor }, opts);
    }
    if (op === 'remove') return this.remove(command.id, opts);
    if (op === 'copy') return this.copy(command.id, command.newId, command.offset, opts);
    return this.undo(opts);
  }

  // B33-WIRE (H14/H15/H9): Atomic full-board snapshot replacement guarded by the
  // same non-reentrant #prepare() gate and single authoritative ledger.
  replaceSnapshot(records, opts = {}) {
    const { nextInstances, nextGeneration, nextRevision } = this.#prepare(() => {
      this.#check(opts);
      if (!Array.isArray(records)) throw new Error('RECORDS_MUST_BE_ARRAY');
      const seen = new Set();
      const staged = new Map();
      let maxGen = 0;
      let maxVer = 0;
      for (const raw of records) {
        assertPlainObject(raw, 'INVALID_RECORD');
        this.#ledger._assertScoped(raw.id, 'instanceId');
        if (seen.has(raw.id)) throw new Error(`DUPLICATE_INSTANCE_ID:${raw.id}`);
        seen.add(raw.id);
        if (typeof raw.sourceId !== 'string' || !raw.sourceId.trim()) {
          throw new Error(`INVALID_SOURCE_ID:${raw.id}`);
        }
        this.#ledger._assertScoped(raw.sourceId, 'sourceId');
        if (!Number.isSafeInteger(raw.generation) || raw.generation < 1) {
          throw new Error(`INVALID_GENERATION:${raw.id}`);
        }
        if (!Number.isSafeInteger(raw.version) || raw.version < 1) {
          throw new Error(`INVALID_VERSION:${raw.id}`);
        }
        const validatedPart = validateBuildingMeta(validateManualPartState(deepFreezeClone(raw.part), { owner: 'vw636_replace_snapshot' }));
        if (validatedPart.id !== raw.id) {
          throw new Error(`INSTANCE_ID_MUTATION:expected=${raw.id} got=${String(validatedPart.id)}`);
        }
        const frozenRec = deepFreezeClone({
          id: raw.id,
          sourceId: raw.sourceId,
          part: validatedPart,
          generation: raw.generation,
          version: raw.version,
        });
        staged.set(raw.id, frozenRec);
        if (raw.generation > maxGen) maxGen = raw.generation;
        if (raw.version > maxVer) maxVer = raw.version;
      }
      validateSharedOpeningGroups([...staged.values()]);
      validateBookGroups([...staged.values()]);validateFurnitureGroups([...staged.values()]);validateFloorFitGroups([...staged.values()]);validateRoundFloorGroups([...staged.values()]);validateStairGroups([...staged.values()]);validateCeilingGroups([...staged.values()]);
      if([...staged.values()].some(r=>isDeskBook(r.part)||isFurnitureRecipe(r.part.meta?.construction)||r.part.meta?.floorFit||r.part.meta?.shaftRail||r.part.meta?.stair||r.part.meta?.ceiling||hasDoorLeaf(r.part)||hasWindowCraft(r.part)||hasWindowSash(r.part)||hasWindowSlider(r.part)||r.part?.meta?.roof?.rafters!==undefined||r.part?.meta?.surfaceFinish==='fieldstone')){const b=bakeCreativeParts([...staged.values()].map(r=>r.part),{owner:this.hostScope,handcraftA:true});try{validateBooksClearance([...staged.values()],b);validateFurnitureClearance([...staged.values()],b);validateFloorFitClearance([...staged.values()],b);validateStairClearance([...staged.values()],b);validateDoorLeafClearance([...staged.values()],b);validateWindowSashClearance([...staged.values()],b);validateWindowSliderClearance([...staged.values()],b);validateCeilingClearance([...staged.values()],b);}finally{b.geometry.dispose();}}
      if (opts.preValidate !== undefined) {
        if (typeof opts.preValidate !== 'function') throw new Error('INVALID_PRE_VALIDATE');
        const frozenSnapshot = deepFreezeClone({
          hostScope: this.hostScope,
          revision: this.revision,
          records: [...staged.values()],
        });
        const ok = opts.preValidate(frozenSnapshot);
        if (this.#reentered) throw new Error('REENTRANT_EDIT');
        if (ok?.then) throw new Error('ASYNC_PRE_VALIDATE');
        if (ok === false) throw new Error('PRE_VALIDATE_REJECTED');
      }
      return {
        nextInstances: staged,
        nextGeneration: maxGen,
        nextRevision: Math.max(this.revision + 1, maxVer),
      };
    });
    // Atomic swap only after synchronous validation and non-reentrant preValidate succeed.
    const prevInstances = this.#ledger._instances;
    const prevHistory = this.#ledger._history;
    const prevRetired = this.#ledger._retiredInstanceIds;
    const prevGeneration = this.#ledger._generation;
    const prevRevision = this.#ledger.revision;
    try {
      this.#ledger._instances = nextInstances;
      this.#ledger._history = [];
      this.#ledger._retiredInstanceIds = new Set();
      this.#ledger._generation = nextGeneration;
      this.#ledger.revision = nextRevision;
      // Publish synchronously under the same reentrancy guard. A failed
      // display handoff restores the original ledger, including its history.
      if (opts.publish !== undefined) this.#prepare(()=>{
        const result=opts.publish();
        if(result===false || result?.then) throw Error('INVALID_SNAPSHOT_PUBLICATION');
      });
    } catch (err) {
      this.#ledger._instances = prevInstances;
      this.#ledger._history = prevHistory;
      this.#ledger._retiredInstanceIds = prevRetired;
      this.#ledger._generation = prevGeneration;
      this.#ledger.revision = prevRevision;
      throw err;
    }
    return { revision: this.#ledger.revision, count: nextInstances.size };
  }

  bake({ keyColors = null } = {}) {
    const parts=this.list().map(rec=>rec.part);
    if(parts.some(p=>p.meta?.roof||p.meta?.roundFloor||p.meta?.ceiling||p.meta?.floorShaft||p.meta?.openings?.length))return bakeCreativeParts(parts,{keyColors,owner:this.hostScope});
    return bakeSector(parts,{keyColors,owner:this.hostScope});
  }
}
