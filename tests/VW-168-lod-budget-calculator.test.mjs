import test from "node:test";
import assert from "node:assert/strict";
import {
  projectedDiameterPx,
  projectedVisualSize,
  estimateDirtySpanBytes,
  estimateVec1DrawStreamBytes,
  projectedAreaPx2,
  stepLodHysteresis,
  estimateInstancingCost,
  evaluateThreeDomainBudget,
} from "../tools/VW-168-lod-budget-calculator.mjs";

test("projectedDiameterPx matches analytic 60deg 1080p values and guards depth", () => {
  const d40 = projectedDiameterPx({ radiusM: 2, depthM: 40, fovDeg: 60, viewportHeightPx: 1080 });
  const d80 = projectedDiameterPx({ radiusM: 2, depthM: 80, fovDeg: 60, viewportHeightPx: 1080 });
  assert.ok(Math.abs(d40 - 93.5307) < 0.01, `unexpected d40=${d40}`);
  assert.ok(Math.abs(d80 - 46.7654) < 0.01, `unexpected d80=${d80}`);
  assert.ok(projectedAreaPx2(d40) > projectedAreaPx2(d80));

  const dExactNear = projectedDiameterPx({
    radiusM: 2,
    depthM: 2.5,
    fovDeg: 60,
    viewportHeightPx: 1080,
    exact: true,
  });
  assert.ok(dExactNear > d40);
  assert.throws(() => projectedDiameterPx({ radiusM: -1, depthM: 10, fovDeg: 60, viewportHeightPx: 1080 }));
});

test("stepLodHysteresis prevents boundary thrashing (positive & negative cases)", () => {
  const baseCfg = {
    downPx: [96, 40, 14],
    hysteresis: 0.15,
    minDownMs: 250,
    minUpMs: 600,
  };
  let s = { level: 0, sinceMs: 0 };
  let transitions = 0;
  for (let i = 1; i <= 60; i++) {
    const t = i * 16.7;
    const d = i % 2 === 0 ? 96.1 : 95.9;
    const next = stepLodHysteresis(s, d, t, baseCfg);
    if (next.changed) transitions++;
    s = next;
  }
  // At most one transition down after dwell time, then stays locked in deadband.
  assert.equal(transitions, 1);
  assert.equal(s.level, 1);

  // Negative case: no hysteresis and zero dwell causes rapid thrashing.
  const badCfg = { downPx: [96, 40, 14], hysteresis: 0, minDownMs: 0, minUpMs: 0 };
  let sb = { level: 0, sinceMs: 0 };
  let badTransitions = 0;
  for (let i = 1; i <= 20; i++) {
    const next = stepLodHysteresis(sb, i % 2 === 0 ? 96.1 : 95.9, i * 16.7, badCfg);
    if (next.changed) badTransitions++;
    sb = next;
  }
  assert.equal(badTransitions, 20);

  // Hard invariant: presentation LOD must not mutate authority or clear state.
  assert.throws(() =>
    stepLodHysteresis(s, 5, 1000, { ...baseCfg, mutatesAuthority: true })
  );
  assert.throws(() =>
    stepLodHysteresis(s, 5, 1000, { ...baseCfg, clearsStateOnCull: true })
  );
});

test("estimateInstancingCost shows shared repeat savings vs unique material collapse", () => {
  const shared = estimateInstancingCost({ instances: 1000, uniqueBatches: 2 });
  assert.equal(shared.breakEvenMet, true);
  assert.equal(shared.instancesPerBatch, 500);
  assert.ok(Math.abs(shared.naiveSubmitMs - 15.0) < 1e-6);
  assert.ok(Math.abs(shared.instancedSubmitMs - 0.13) < 1e-6);

  const unique = estimateInstancingCost({ instances: 1000, uniqueBatches: 1000 });
  assert.equal(unique.breakEvenMet, false);
  assert.ok(unique.savedMs < 0);
});

test("evaluateThreeDomainBudget enforces GPU work proxy, CPU, storage and authority invariant", () => {
  const limits = { maxGpuWorkEstimateMs: 5.0, maxCpuMs: 2.0, maxStorageMiB: 4.0, maxDrawCalls: 220, maxVisibleInstances: 60000 };
  const pass = evaluateThreeDomainBudget(
    { gpuWorkEstimateMs: 2.4, cpuMs: 1.2, storageBytes: 2208000, drawCalls: 90, visibleInstances: 50000 },
    limits
  );
  assert.equal(pass.ok, true);
  assert.equal(pass.note, "OFFLINE_ANALYTICAL_ESTIMATE_NOT_GPU_MEASURED");

  const fail = evaluateThreeDomainBudget(
    { gpuWorkEstimateMs: 6.2, cpuMs: 2.5, storageBytes: 5 * 1024 * 1024, drawCalls: 260, visibleInstances: 60001 },
    limits
  );
  assert.equal(fail.ok, false);
  assert.deepEqual(fail.violations, [
    "GPU_WORK_ESTIMATE_MS_EXCEEDED",
    "CPU_MS_EXCEEDED",
    "STORAGE_MIB_EXCEEDED",
    "DRAW_CALLS_EXCEEDED",
    "VISIBLE_INSTANCES_EXCEEDED",
  ]);

  assert.throws(() =>
    evaluateThreeDomainBudget(
      { gpuWorkEstimateMs: 1, cpuMs: 1, storageBytes: 100, drawCalls: 1, visibleInstances: 1, mutatesAuthority: true },
      limits
    )
  );
});

test("near-plane crossings avoid false LOD and exact on-axis sphere exceeds approximation",()=>{
 const p={radiusM:2,depthM:3,fovDeg:60,viewportHeightPx:1080};
 const a=projectedDiameterPx(p),e=projectedDiameterPx({...p,exact:true});
 assert.ok(e>a);
 assert.ok(Math.abs(e/a-3/Math.sqrt(5))<1e-12);
 assert.deepEqual(projectedVisualSize({...p,depthM:1}),{
  status:"NEAR_PLANE_INTERSECTION",diameterPx:null,forceHighestIfVisible:true});
 assert.equal(projectedVisualSize({...p,depthM:-3}).status,"BEFORE_NEAR_PLANE");
 assert.throws(()=>projectedDiameterPx({...p,depthM:-3}));
 assert.throws(()=>projectedDiameterPx({...p,depthM:1}));
 for(const x of [{viewportHeightPx:Infinity},{fovDeg:"60"},{renderRatio:.49},{minDepthM:Infinity},{radiusM:Infinity}])
  assert.throws(()=>projectedDiameterPx({...p,...x}));
 assert.throws(()=>projectedAreaPx2(Number.MAX_VALUE));
});
test("malformed visual dwell, thresholds, timestamps and authority flags reject",()=>{
 const s={level:1,sinceMs:100},cfg={downPx:[96,40,14],hysteresis:.15,minDownMs:250,minUpMs:600};
 for(const x of [{downPx:[10,20]},{downPx:[9,NaN]},{downPx:[96,,14]},{downPx:[Number.MAX_VALUE],hysteresis:1},{hysteresis:-.1},{minDownMs:NaN},{minUpMs:-1},{mutatesAuthority:"true"}])
  assert.throws(()=>stepLodHysteresis(s,90,200,{...cfg,...x}));
 assert.throws(()=>stepLodHysteresis(s,90,50,cfg));
 assert.throws(()=>stepLodHysteresis({...s,level:-1},90,200,cfg));
 assert.throws(()=>stepLodHysteresis({...s,level:4},90,200,cfg));
 const frozen=Object.freeze({...s});
 stepLodHysteresis(frozen,80,200,Object.freeze(cfg));
 assert.deepEqual(frozen,s);
});
test("batch zero and malformed cost cannot fabricate savings or negative upload",()=>{
 assert.throws(()=>estimateInstancingCost({instances:1000,uniqueBatches:0}));
 assert.throws(()=>estimateInstancingCost({instances:0,uniqueBatches:1}));
 for(const x of [{drawCallCostMs:-1},{perInstanceCostMs:Infinity},{bytesPerInstance:-1},{bytesPerInstance:1.5},{dirtyRatio:NaN}])
  assert.throws(()=>estimateInstancingCost({instances:1000,uniqueBatches:2,...x}));
 assert.equal(estimateInstancingCost({instances:0,uniqueBatches:0}).uploadBytes,0);
});
test("dirty first/last plus pending ranges count span, not changed slots",()=>{
 assert.deepEqual(estimateDirtySpanBytes({capacity:100000,dirtySlots:[0,99999],bytesPerInstance:20}),
 {first:0,stop:100000,span:100000,uploadBytes:2000000});
 assert.equal(estimateDirtySpanBytes({capacity:100000,dirtySlots:[300],pendingRange:[100,200],bytesPerInstance:20}).uploadBytes,4020);
 assert.equal(estimateDirtySpanBytes({capacity:100,dirtySlots:[],bytesPerInstance:20}).uploadBytes,0);
 assert.throws(()=>estimateDirtySpanBytes({capacity:100,dirtySlots:[100],bytesPerInstance:20}));
});
test("both draw streams and source CPU count actual allocated renderer capacity; not VRAM",()=>{
 const q=estimateVec1DrawStreamBytes({renderCapacity:100000,framed:true});
 assert.equal(q.sourceCpuBytes,2000000);
 assert.equal(q.fillUploadFacingBytes,2000000);
 assert.equal(q.outlineUploadFacingBytes,1800000);
 assert.equal(q.slotMirrorBytes,800000);
 assert.equal(q.totalCpuTypedArrayBytes,6600000);
 assert.equal(q.visibleUploadFacingBytes,3800000);
 assert.equal(estimateVec1DrawStreamBytes({renderCapacity:100000,framed:false}).totalCpuTypedArrayBytes,6300000);
});
test("missing, NaN, negative and unsafe bytes cannot pass budget gate",()=>{
 const v={gpuWorkEstimateMs:1,cpuMs:1,storageBytes:100,drawCalls:1,visibleInstances:1};
 const lim={maxGpuWorkEstimateMs:2,maxCpuMs:2,maxStorageMiB:1,maxDrawCalls:2,maxVisibleInstances:2};
 assert.throws(()=>evaluateThreeDomainBudget({},{}));
 for(const x of [{gpuWorkEstimateMs:NaN},{cpuMs:-1},{storageBytes:Infinity},{storageBytes:2**53},{drawCalls:1.5},{visibleInstances:undefined},{clearsStateOnCull:true}])
  assert.throws(()=>evaluateThreeDomainBudget({...v,...x},lim));
 for(const x of [{maxGpuWorkEstimateMs:undefined},{maxStorageMiB:-1},{maxDrawCalls:NaN},{maxVisibleInstances:-1}])
  assert.throws(()=>evaluateThreeDomainBudget(v,{...lim,...x}));
 assert.equal(evaluateThreeDomainBudget(v,lim).ok,true);
});
