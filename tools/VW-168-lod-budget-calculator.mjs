// Standalone offline visual detail formula draft. No engine/web imports or writes.
// Counts, times (ms), and bytes are analytic inputs, never measured GPU/runtime data.
import { pathToFileURL } from "node:url";

const positive = (v) => Number.isFinite(v) && v > 0;
const nonnegative = (v) => Number.isFinite(v) && v >= 0;
const count = (v) => Number.isSafeInteger(v) && v >= 0;
function finiteResult(v, name) {
  if (!nonnegative(v)) throw new RangeError(name + " exceeds finite model range");
  return v;
}
function bytesResult(v) {
  if (!count(v)) throw new RangeError("byte count exceeds safe integer range");
  return v;
}
function visualOnly(cfg) {
  // Declaration gate, not proof about a future caller's implementation.
  for (const name of ["mutatesAuthority", "clearsStateOnCull"]) {
    if (Object.hasOwn(cfg, name) && cfg[name] !== false) {
      throw new Error("VIOLATION: visual presentation cannot mutate authority or clear state");
    }
  }
}

// On-axis sphere in a perspective camera; near plane crossing is not a finite
// projected-circle estimate. Frustum/occlusion are still separate decisions.
export function projectedVisualSize({
  radiusM, depthM, fovDeg, viewportHeightPx, renderRatio = 1,
  minDepthM = 0.25, exact = false,
}) {
  if (!positive(radiusM) || !Number.isFinite(depthM)) throw new RangeError("finite radius > 0 and depth required");
  if (!(positive(fovDeg) && fovDeg < 180)) throw new RangeError("fovDeg must be in (0,180)");
  if (!(count(viewportHeightPx) && viewportHeightPx > 0)) throw new RangeError("positive integer CSS viewport height required");
  if (!(Number.isFinite(renderRatio) && renderRatio >= .5 && renderRatio <= 4)) throw new RangeError("renderRatio in [0.5,4]");
  if (!positive(minDepthM) || typeof exact !== "boolean") throw new RangeError("finite near plane > 0 and boolean exact required");
  if (depthM <= minDepthM - radiusM) {
    return { status:"BEFORE_NEAR_PLANE", diameterPx:null, forceHighestIfVisible:false };
  }
  if (depthM - radiusM <= minDepthM) {
    return { status:"NEAR_PLANE_INTERSECTION", diameterPx:null, forceHighestIfVisible:true };
  }
  const tan = Math.tan(fovDeg * Math.PI / 360);
  if (!positive(tan)) throw new RangeError("degenerate numeric FOV");
  const ratio = radiusM / depthM;
  const h = viewportHeightPx * renderRatio;
  const scale = exact ? ratio / Math.sqrt((1-ratio)*(1+ratio)) : ratio;
  return {status:"ESTIMATE", diameterPx:finiteResult(h * scale / tan,"diameter"), forceHighestIfVisible:false};
}
export function projectedDiameterPx(params) {
  const out=projectedVisualSize(params);
  if (out.status!=="ESTIMATE") throw new RangeError("not a finite visible sphere estimate: "+out.status);
  return out.diameterPx;
}
export function projectedAreaPx2(diameterPx) {
  if (!nonnegative(diameterPx)) throw new RangeError("finite diameterPx >= 0 required");
  return finiteResult(Math.PI * (diameterPx / 2)**2,"area");
}

export function stepLodHysteresis(state, dPx, nowMs, cfg) {
  visualOnly(cfg);
  if (!nonnegative(dPx) || !Number.isFinite(nowMs)) throw new RangeError("finite diameter and timestamp required");
  const {downPx,hysteresis,minDownMs,minUpMs}=cfg;
  if (!Array.isArray(downPx) || !downPx.length ||
      Array.from(downPx).some((t,i)=>!positive(t) || (i>0 && t>=downPx[i-1]))) {
    throw new RangeError("positive strictly descending LOD thresholds required");
  }
  if (!nonnegative(hysteresis) || hysteresis>1 ||
      !nonnegative(minDownMs) || !nonnegative(minUpMs) || downPx.some(t=>!positive(t*(1+hysteresis)))) throw new RangeError("invalid visual hysteresis or dwell");
  if (!count(state.level) || state.level>downPx.length || !Number.isFinite(state.sinceMs) ||
      nowMs<state.sinceMs) throw new RangeError("invalid visual level or nonmonotonic time");
  const dt=finiteResult(nowMs-state.sinceMs,"dwell");
  if (state.level<downPx.length && dPx<downPx[state.level] && dt>=minDownMs) {
    return {level:state.level+1,sinceMs:nowMs,changed:true};
  }
  const tUp=state.level>0 ? finiteResult(downPx[state.level-1]*(1+hysteresis),"up threshold") : null;
  if (state.level>0 && dPx>tUp && dt>=minUpMs) {
    return {level:state.level-1,sinceMs:nowMs,changed:true};
  }
  return {level:state.level,sinceMs:state.sinceMs,changed:false};
}

// Pure CPU/driver submission proxy. dirtyRatio describes upload-SPAN fraction,
// not the fraction of changed rows. Actual disjoint/pending range math below.
export function estimateInstancingCost({
  instances, uniqueBatches, drawCallCostMs=.015, perInstanceCostMs=.0001,
  bytesPerInstance=20, dirtyRatio=.05,
}) {
  if (!count(instances) || !count(uniqueBatches) ||
      (instances===0 ? uniqueBatches!==0 : uniqueBatches===0 || uniqueBatches>instances)) {
    throw new RangeError("batch and instance counts must agree");
  }
  if (!nonnegative(drawCallCostMs) || !nonnegative(perInstanceCostMs) || !count(bytesPerInstance) ||
      !nonnegative(dirtyRatio) || dirtyRatio>1) throw new RangeError("invalid cost, bytes or upload-span ratio");
  const naiveSubmitMs=finiteResult(instances*drawCallCostMs,"naive submit");
  const instancedSubmitMs=finiteResult(uniqueBatches*drawCallCostMs+instances*perInstanceCostMs,"instanced submit");
  return {naiveSubmitMs,instancedSubmitMs,savedMs:naiveSubmitMs-instancedSubmitMs,
    instancesPerBatch:uniqueBatches ? instances/uniqueBatches : 0,
    breakEvenMet:uniqueBatches<instances && instancedSubmitMs<naiveSubmitMs,
    uploadBytes:bytesResult(Math.ceil(dirtyRatio*instances)*bytesPerInstance)};
}

export function estimateDirtySpanBytes({capacity, dirtySlots, bytesPerInstance, pendingRange=null}) {
  if (!count(capacity) || !count(bytesPerInstance) || !Array.isArray(dirtySlots)) throw new RangeError("invalid dirty span input");
  let first=capacity,last=0;
  if (pendingRange!==null) {
    if (!Array.isArray(pendingRange) || pendingRange.length!==2 ||
        pendingRange.some(v=>!count(v)) || pendingRange[0]>=pendingRange[1] || pendingRange[1]>capacity) {
      throw new RangeError("invalid pending half-open range");
    }
    [first,last]=pendingRange;
  }
  for (const idx of dirtySlots) {
    if (!count(idx)||idx>=capacity) throw new RangeError("dirty index outside allocated stream");
    first=Math.min(first,idx);last=Math.max(last,idx+1);
  }
  const span=Math.max(0,last-first);
  return {first:span?first:null,stop:span?last:null,span,uploadBytes:bytesResult(span*bytesPerInstance)};
}

// Source, fill and outline are distinct CPU typed arrays at render capacity,
// not authority slots or number of visible instances. "Upload-facing" counts
// potential transferred attributes, not actual VRAM or driver allocations.
export function estimateVec1DrawStreamBytes({renderCapacity, framed=false}) {
  if (!count(renderCapacity)||typeof framed!=="boolean") throw new RangeError("invalid render capacity or framed flag");
  const frame=Number(framed);
  const sourceCpuBytes=bytesResult(renderCapacity*(19+frame));
  const fillUploadFacingBytes=bytesResult(renderCapacity*(19+frame));
  const outlineUploadFacingBytes=bytesResult(renderCapacity*(17+frame));
  const slotMirrorBytes=bytesResult(renderCapacity*4*2);
  const totalCpuTypedArrayBytes=bytesResult(sourceCpuBytes+fillUploadFacingBytes+outlineUploadFacingBytes+slotMirrorBytes);
  const visibleUploadFacingBytes=bytesResult(fillUploadFacingBytes+outlineUploadFacingBytes);
  return {sourceCpuBytes,fillUploadFacingBytes,outlineUploadFacingBytes,slotMirrorBytes,totalCpuTypedArrayBytes,
    visibleUploadFacingBytes,possibleSourceGpuAttributeBytes:bytesResult(renderCapacity*19)};
}

export function evaluateThreeDomainBudget(input, limits) {
  visualOnly(input);
  visualOnly(limits);
  const {gpuWorkEstimateMs,cpuMs,storageBytes,drawCalls,visibleInstances}=input;
  const {maxGpuWorkEstimateMs,maxCpuMs,maxStorageMiB,maxDrawCalls,maxVisibleInstances}=limits;
  if (![gpuWorkEstimateMs,cpuMs,maxGpuWorkEstimateMs,maxCpuMs,maxStorageMiB].every(nonnegative) ||
      ![storageBytes,drawCalls,visibleInstances,maxDrawCalls,maxVisibleInstances].every(count)) {
    throw new RangeError("complete finite nonnegative estimate and limits required");
  }
  const maxStorageBytes=finiteResult(maxStorageMiB*1024*1024,"storage limit");
  if (maxStorageBytes>Number.MAX_SAFE_INTEGER) throw new RangeError("storage limit exceeds safe integer range");
  const violations=[];
  if (gpuWorkEstimateMs>maxGpuWorkEstimateMs) violations.push("GPU_WORK_ESTIMATE_MS_EXCEEDED");
  if (cpuMs>maxCpuMs) violations.push("CPU_MS_EXCEEDED");
  if (storageBytes>maxStorageBytes) violations.push("STORAGE_MIB_EXCEEDED");
  if (drawCalls>maxDrawCalls) violations.push("DRAW_CALLS_EXCEEDED");
  if (visibleInstances>maxVisibleInstances) violations.push("VISIBLE_INSTANCES_EXCEEDED");
  return {ok:violations.length===0,violations,gpuWorkEstimateMs,cpuMs,storageBytes,drawCalls,visibleInstances,
    storageMiB:storageBytes/(1024*1024),note:"OFFLINE_ANALYTICAL_ESTIMATE_NOT_GPU_MEASURED"};
}

if (process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href && process.argv.includes("--report")) {
  const d40=projectedDiameterPx({radiusM:2,depthM:40,fovDeg:60,viewportHeightPx:1080});
  const d80=projectedDiameterPx({radiusM:2,depthM:80,fovDeg:60,viewportHeightPx:1080});
  console.log(JSON.stringify({status:"OFFLINE_ANALYTICAL_ESTIMATE",
    projectionPx:{d40,d80},instancing1000:estimateInstancingCost({instances:1000,uniqueBatches:2}),
    // Report static renderer allocation, not Ward physics capacity or measured VRAM.
    renderCapacity:100000,framedWardTypedArrayEstimate:estimateVec1DrawStreamBytes({renderCapacity:100000,framed:true})},null,2));
}
