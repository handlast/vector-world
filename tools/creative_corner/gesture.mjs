// VW-181/613/671. Reuse the 17:20 R1 Douglas–Peucker pass and R2 endpoint
// conversion. All sizes are in world metres. Never accept a caller's cost.
import {buildManualPartFromSpec} from '../../research/vw_636/manualPartTransaction.mjs';
import {MAX_ABS_COORD_M, deepFreezeClone} from '../../research/vw_633_635_r5/manualVectorPartPort.mjs';
import {assertCreativeRole, assertSurfaceFinishForRole} from './material_realism.mjs';
import {
  CONSTRUCTION_LABELS, MAX_BOARD_CHILDREN, bakeCreativeParts,
} from './creative_material_consumer.mjs';

const MIN_SEG_M = 0.05;
const MAX_PREVIEW_CHILDREN = 256;
const fields = new Set(['parts','role','construction','height','depthM','baseY','color',
  'grainAxis','surfaceFinish','logJoint','idPrefix','mode','quantizeM','simplifyTolM']);

function perpDist(p, a, b) {
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const lenSq = dx * dx + dy * dy;
  if (lenSq <= 1e-12) return Math.hypot(p[0] - a[0], p[1] - a[1]);
  const t = Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / lenSq));
  return Math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy));
}

function simplifyDP(pts, tol) {
  if (pts.length <= 2) return pts.slice();
  let maxD = -1;
  let idx = -1;
  const first = pts[0];
  const last = pts[pts.length - 1];
  for (let i = 1; i < pts.length - 1; i++) {
    const d = perpDist(pts[i], first, last);
    if (d > maxD) { maxD = d; idx = i; }
  }
  if (maxD > tol && idx > 0) {
    const left = simplifyDP(pts.slice(0, idx + 1), tol);
    const right = simplifyDP(pts.slice(idx), tol);
    return left.slice(0, -1).concat(right);
  }
  return [first, last];
}

// Pointer samples can describe small, valid changes of direction finer than
// the 5cm geometric segment contract. Remove only interior vertices adjacent
// to a short edge; never discard the actual start or release point. Select the
// least disruptive removal by point-to-segment distance. Raw and simplified
// topology are checked before this step and again after it, so tiny turns do
// not hide actual crossings, foldbacks or degenerate closed loops.
function collapseShortSegments(points) {
  const out=points.slice();
  for(let i=0;i<out.length-1;){
    if(Math.hypot(out[i+1][0]-out[i][0],out[i+1][1]-out[i][1])>=MIN_SEG_M-1e-9){i++;continue;}
    const choices=[i,i+1].filter(j=>j>0&&j<out.length-1);
    if(!choices.length)throw Error('SEGMENT_TOO_SHORT');
    const cost=j=>perpDist(out[j],out[j-1],out[j+1]);
    const drop=choices.reduce((best,j)=>cost(j)<cost(best)?j:best);
    out.splice(drop,1);
    // A removal can create a new short neighbour; recheck its predecessor.
    i=Math.max(0,drop-1);
  }
  return out;
}

const equal = (a, b) => a[0] === b[0] && a[1] === b[1];
const cross = (a, b, c) => (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0]);
function overlaps(a,b,c,d) {
  return Math.max(Math.min(a,b),Math.min(c,d)) <= Math.min(Math.max(a,b),Math.max(c,d));
}

// Do not let a shortcut introduce or hide a crossing. A single shared end
// between the first and last edges is legal only for a simple closed path.
function checkTopology(p) {
  const last = p.length - 1, closed = equal(p[0],p[last]);
  let area = 0;
  for (let i=0; i<last; i++) {
    const a=p[i], b=p[i+1], next=p[i+2] ?? (closed ? p[1] : null);
    area += cross(p[0],a,b);
    if (next && Math.abs(cross(a,b,next)) <= 1e-12 &&
        (b[0]-a[0])*(next[0]-b[0])+(b[1]-a[1])*(next[1]-b[1]) < 0) {
      throw Error('COLLAPSED_BACKTRACK');
    }
    for (let j=i+2; j<last; j++) {
      if (closed && i===0 && j===last-1) continue;
      const c=p[j], d=p[j+1];
      if (overlaps(a[0],b[0],c[0],d[0]) && overlaps(a[1],b[1],c[1],d[1])
          && cross(a,b,c)*cross(a,b,d)<=0 && cross(c,d,a)*cross(c,d,b)<=0) {
        throw Error('SELF_INTERSECTION');
      }
    }
  }
  if (closed && (last<3 || Math.abs(area)<=1e-12)) throw Error('DEGENERATE_LOOP');
}

function pathPoints(samples, quantizeM, simplifyTolM) {
  if (!Array.isArray(samples) || samples.length<2) throw Error('NEED_MIN_TWO_POINTS');
  if (!Number.isFinite(quantizeM) || quantizeM<=0 || quantizeM>0.1) throw Error('INVALID_QUANTIZE_M');
  if (!Number.isFinite(simplifyTolM) || simplifyTolM<0 || simplifyTolM>0.25) throw Error('INVALID_SIMPLIFY_TOL_M');
  const path=[];
  for (const p of samples) {
    if (!Array.isArray(p) || p.length!==2 || !Number.isFinite(p[0]) || !Number.isFinite(p[1])) {
      throw Error('INVALID_POINT_2D');
    }
    const q=p.map(x=>{
      const n=Math.round(x/quantizeM);
      if (!Number.isSafeInteger(n) || Math.abs(x)>MAX_ABS_COORD_M) throw Error('WORLD_COORD_OUT_OF_RANGE');
      return n*quantizeM || 0;
    });
    const a=path.at(-2), b=path.at(-1);
    if (b && equal(b,q)) continue;
    if (a && cross(a,b,q)===0 && (b[0]-a[0])*(q[0]-b[0])+(b[1]-a[1])*(q[1]-b[1])>0) path.pop();
    path.push(q);
    // Bound worst-case quadratic topology work on noisy pointer streams.
    if (path.length>4096) throw Error('GESTURE_SAMPLE_LIMIT');
  }
  if (path.length<2) throw Error('ZERO_LENGTH_AFTER_QUANTIZE');
  checkTopology(path);
  const simplified=simplifyDP(path,simplifyTolM);
  checkTopology(simplified);
  const points=collapseShortSegments(simplified);
  checkTopology(points);
  return points;
}

function segmentSpec(id,a,b,{role,construction,height,depthM,baseY,color,surfaceFinish,grainAxis,logJoint}) {
  const dx=b[0]-a[0], dz=b[1]-a[1], widthM=Math.hypot(dx,dz);
  if (widthM < MIN_SEG_M-1e-9) throw Error('SEGMENT_TOO_SHORT');
  // bakeSector maps local +X to (cos(yaw), -sin(yaw)) in XZ.
  const spec={id,role,widthM,height,depthM,origin:[(a[0]+b[0])/2,(a[1]+b[1])/2],
    baseY,yawRad:Math.atan2(-dz,dx) || 0,construction};
  if (color!==undefined) spec.color=color;
  if (surfaceFinish!==undefined) spec.surfaceFinish=surfaceFinish;
  if (grainAxis!==undefined) spec.grainAxis=grainAxis;
  if (logJoint!==undefined) spec.logJoint=logJoint;
  return spec;
}

// Cache only canonical, deeply immutable snapshots, never caller counts.
// A replacement part has a different identity even when it keeps its ID.
const costs = new WeakMap();
function measure(part) {
  if (costs.has(part)) return costs.get(part);
  const baked=bakeCreativeParts([part],{owner:'gesture_cost'});
  try {
    const cost={children:baked.totalChildren,triangles:baked.geometry.index.count/3};
    if (deepFreezeClone(part)===part) costs.set(part,cost);
    return cost;
  } finally {
    baked.geometry.dispose();
  }
}

/** Read-only, horizontal, single-stroke candidate. Pass board.list().map(r=>r.part)
 * at the captured revision. Never commit a failed candidate or preview receipt. */
export function planGesture(samples, options) {
  if (!options || typeof options!=='object' || Array.isArray(options)) throw Error('INVALID_GESTURE_OPTIONS');
  for (const key of Object.keys(options)) {
    if (!fields.has(key)) throw Error('UNKNOWN_GESTURE_FIELD:'+key);
  }
  const {parts,role,construction,height,depthM,baseY=0,color,surfaceFinish,idPrefix,
    mode='commit',quantizeM=1e-6,simplifyTolM=0.015}=options;
  if (!Array.isArray(parts)) throw Error('EXISTING_PARTS_REQUIRED');
  if (typeof idPrefix!=='string' || !idPrefix.trim()) throw Error('INVALID_ID');
  if (mode!=='preview' && mode!=='commit') throw Error('INVALID_MODE');
  assertCreativeRole(role);
  if (typeof construction!=='string' || !Object.hasOwn(CONSTRUCTION_LABELS,construction)) throw Error('UNKNOWN_CONSTRUCTION');
  if (surfaceFinish!==undefined) assertSurfaceFinishForRole(role,surfaceFinish);
  if (color!==undefined && (!Number.isInteger(color)||color<0||color>0xffffff)) throw Error('INVALID_COLOR');
  if (!Number.isFinite(height) || height<=0 || height>20) throw Error('INVALID_HEIGHT');
  if (!Number.isFinite(depthM) || depthM<=0 || depthM>5) throw Error('INVALID_DEPTH_M');
  if (!Number.isFinite(baseY)) throw Error('INVALID_BASE_Y');
  const points=pathPoints(samples,quantizeM,simplifyTolM);
  const specs=points.slice(1).map((p,i)=>segmentSpec(idPrefix+'/'+(i+1),points[i],p,{...options,baseY}));
  const ids=new Set();
  for (const {id} of [...parts,...specs]) {
    if (typeof id!=='string'||!id.trim()||ids.has(id)) throw Error('INVALID_OR_DUPLICATE_ID');
    ids.add(id);
  }
  if (ids.size>MAX_BOARD_CHILDREN) throw Error('BOARD_BUDGET_EXCEEDED');
  let existingChildren=0, newChildren=0, triangles=0;
  for (const part of parts) existingChildren+=measure(part).children;
  const newParts=[];
  for (const spec of specs) {
    const part=buildManualPartFromSpec(spec);
    newParts.push(part);
    const cost=measure(part);
    newChildren+=cost.children;
    triangles+=cost.triangles;
    if (newChildren+existingChildren>MAX_BOARD_CHILDREN) break;
  }
  const totalChildren=newChildren+existingChildren;
  const result=deepFreezeClone({points,specs,newParts,segmentCount:specs.length,
    existingChildren,newChildren,totalChildren,triangles});
  const code=totalChildren>MAX_BOARD_CHILDREN ? 'BOARD_BUDGET_EXCEEDED'
    : mode==='preview' && newChildren>MAX_PREVIEW_CHILDREN ? 'PREVIEW_BUDGET_EXCEEDED' : null;
  if (code) throw Object.assign(Error(code),result,{code,complete:newParts.length===specs.length});
  return result;
}

// Expose the same validated metre-space path used by normal strokes. The
// experimental editor uses these vertices before constructing any geometry.
export function gestureControlPoints(samples) {
  return pathPoints(samples,1e-6,0.035);
}
