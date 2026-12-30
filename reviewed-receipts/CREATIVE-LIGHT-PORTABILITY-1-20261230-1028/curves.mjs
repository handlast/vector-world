import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {findReversedSmoothsteps as scan,safeSmoothstepDescending as desc} from './H7/glsl_smoothstep_portability.mjs';
const [before,after,undo]=process.argv.slice(2).map(p=>readFileSync(p,'utf8'));
assert.equal(undo,before);
const scans=[before,after,undo].map(scan);
assert.deepEqual(scans.map(s=>s.count),[5,0,5]);
const sites=[[26,'-.35','0.','y'],[77,'0.0','2.4','wp.y'],[238,'.2','2.2','wp.y'],[336,'.18','.34','length(f)'],[850,'0.','.55','length(fract(q)-.5)']];
const a=before.split('\n'),b=after.split('\n');
assert.deepEqual(a.flatMap((line,i)=>line===b[i]?[]:[i+1]),sites.map(([n])=>n));
assert.equal(a.length,b.length);
let maxErr=0;
const curves=sites.map(([n,l,h,arg])=>{
 const old='smoothstep('+h+','+l+','+arg+')';
 const fixed='(1.0 - smoothstep('+l+','+h+','+arg+'))';
 assert.ok(a[n-1].includes(old));
 assert.equal(b[n-1],a[n-1].replace(old,fixed));
 const lo=Number(l),hi=Number(h);
 // Independent descending Hermite reference, with orientation reversed before shaping.
 const points=[-1,0,.25,.5,.75,1,2].map((t,i)=>{
  const x=t===1?hi:lo+(hi-lo)*t;
  const expected=[1,1,.84375,.5,.15625,0,0][i];
  const result=desc(lo,hi,x);
  assert.ok(Math.abs(result-expected)<1e-12);
  return {x,expected,result};
 });
 let last=1;
 for(let i=-128;i<=1152;i++){
  const x=lo+(hi-lo)*i/1024,t=Math.min(1,Math.max(0,(hi-x)/(hi-lo)));
  const ref=3*t*t-2*t*t*t,y=desc(lo,hi,x);
  assert.ok(y>=0&&y<=last&&Math.abs(ref-y)<1e-12);
  maxErr=Math.max(maxErr,Math.abs(ref-y));last=y;
 }
 return {line:n,old,fixed,points};
});
console.log(JSON.stringify({scans,curves,orderedCases:35,sweepCases:5*1281,maxErr},null,2));
