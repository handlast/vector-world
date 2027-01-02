// The ordinary continuous wall shares the trusted FPS pointer owner protocol
// already independently verified for direct roofs. No new input authority.
export {createRoofChord as createStrokeChord,roofChordStep as strokeChordStep} from './roof_chord.mjs';
const finitePoint=p=>Array.isArray(p)&&p.length===2&&p.every(Number.isFinite);
export const STROKE_EXTENT=5.00001;
function bounded(p,extent=STROKE_EXTENT){
  if(!finitePoint(p)||!Number.isFinite(extent)||extent<=0||Math.max(...p.map(Math.abs))>extent)throw Error('OUTSIDE_PLATFORM');
  return p;
}
// Observe rotates the camera, not the brush. Rebase on the last authored
// world point, not the newly projected cursor. Only subsequent displacement
// can extend the stroke. Both raw and rebased positions must stay in bounds.
export function rebaseStrokeOffset(last,projected,extent=STROKE_EXTENT){
  bounded(last,extent);bounded(projected,extent);
  return last.map((v,i)=>v-projected[i]);
}
export function projectResumedStroke(raw,offset=[0,0],extent=STROKE_EXTENT){
  bounded(raw,extent);if(!finitePoint(offset))throw Error('INVALID_RESUME_OFFSET');
  return bounded(raw.map((v,i)=>v+offset[i]),extent);
}
// A compact deterministic byte fingerprint, used for diagnostic equality,
// not cryptographic security. The receipt also retains exact canonical specs
// and parts, so collision of a diagnostic hash cannot authorize a commit.
function hashBytes(chunks){
  let h=2166136261;
  for(const a of chunks)for(const byte of a)h=Math.imul(h^byte,16777619);
  return (h>>>0).toString(16).padStart(8,'0');
}
const encoder=new TextEncoder();
export function geometryFingerprint(g){
  if(!g?.index||!g?.attributes?.position)throw Error('NO_ACTUAL_GHOST');
  const bytes=a=>new Uint8Array(a.buffer,a.byteOffset,a.byteLength),chunks=[];
  for(const key of Object.keys(g.attributes).sort()){
    chunks.push(encoder.encode(key),bytes(g.attributes[key].array));
  }
  chunks.push(encoder.encode('index'),bytes(g.index.array));
  return hashBytes(chunks);
}
export function strokePlanKey(p){
  if(!p||!Array.isArray(p.specs)||!p.specs.length||!Array.isArray(p.points)||!Array.isArray(p.newParts)||
     p.newParts.length!==p.specs.length||!Number.isInteger(p.newChildren)||p.newChildren<1||
     !Number.isInteger(p.totalChildren)||p.totalChildren<p.newChildren||p.code)throw Error('NOT_AUTHORITATIVE_PLAN');
  return JSON.stringify([p.points,p.specs,p.newParts,p.newChildren,p.totalChildren]);
}
export function visibleStrokeReceipt(plan,geometry){
  const key=strokePlanKey(plan),parts=JSON.stringify(plan.newParts);
  return {key,parts,planHash:hashBytes([encoder.encode(key)]),ghostHash:geometryFingerprint(geometry),
    segments:plan.specs.length,children:plan.newChildren,totalChildren:plan.totalChildren,triangles:geometry.index.count/3};
}
export function assertPresentedStroke(receipt,plan,geometry,parts){
  if(!receipt||receipt.key!==strokePlanKey(plan)||receipt.parts!==JSON.stringify(parts)||
     receipt.ghostHash!==geometryFingerprint(geometry))throw Error('STALE_PRESENTED_STROKE');
  return true;
}

// A direct release can skip the presentation wait only for the exact real
// marker object that has completed a world draw, never a coarse/red/stale
// preview or a reconstructed diagnostic receipt. The authoritative plan is
// always recomputed from the trusted release coordinate before this check.
export function directReleaseDecision(evidence,plan,geometry,{visible=false,valid=false,stale=false}={}){
  strokePlanKey(plan);
  if(!evidence||evidence.geometry!==geometry||!visible||!valid||stale)return 'present';
  try{assertPresentedStroke(evidence.receipt,plan,geometry,plan.newParts);return 'commit';}
  catch{return 'present';}
}
