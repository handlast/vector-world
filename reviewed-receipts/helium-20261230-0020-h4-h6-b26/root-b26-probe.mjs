import * as THREE from 'three';
import {buildManualPartFromSpec} from '../../research/vw_636/manualPartTransaction.mjs';
import {bakeCreativeParts} from './creative_material_consumer.mjs';
import {CITY_FS} from '../../web/tw-buildings/city/shaders.mjs';
import {auditShadowReceiverChain,classifyShadowProbePosition} from './shadow_receiver_audit.mjs';
import {computeContactShadowFalloff} from './contact_ao_proto.mjs';
import {profileChildBatch} from './volume_cost_budget.mjs';
const entry={id:'comment',receiveShadow:true,materialType:'custom',lightsEnabled:true,fragmentShader:'// USE_SHADOWMAP\nvoid main(){gl_FragColor=vec4(1.);}'};
const material=new THREE.ShaderMaterial({fragmentShader:CITY_FS});
const actualAudit=auditShadowReceiverChain({id:'actual-city-static',receiveShadow:true,materialType:'custom',lightsEnabled:material.lights,fragmentShader:material.fragmentShader});
const src=(id,x,z,yaw=0,role='tile')=>buildManualPartFromSpec({id,origin:[x,z],baseY:0,widthM:.24,height:.06,depthM:.12,role,color:0x997766,construction:'solid',yawRad:yaw});
const yaw=.47, delta=.18, axis=[Math.sin(yaw),Math.cos(yaw)];
const a=bakeCreativeParts([src('a',0,0,yaw)]), b=bakeCreativeParts([src('b',delta*axis[0],delta*axis[1],yaw)]);
function bb(q){q.geometry.computeBoundingBox();return {min:q.geometry.boundingBox.min.toArray(),max:q.geometry.boundingBox.max.toArray()};}
function interval(q){const arr=q.geometry.attributes.position.array, vals=[];for(let i=0;i<arr.length;i+=3)vals.push(arr[i]*axis[0]+arr[i+2]*axis[1]);return [Math.min(...vals),Math.max(...vals)];}
const ab=classifyShadowProbePosition(bb(a),bb(b)), ai=interval(a),bi=interval(b), gap=bi[0]-ai[1];
const actual=[];
for(const count of [24,120,512,1024]){
 const input=Array.from({length:count},(_,i)=>src('x'+i,i%32*.4,Math.floor(i/32)*.4));
 const t=performance.now();const q=bakeCreativeParts(input);const elapsed=performance.now()-t;
 const g=q.geometry,attrs=Object.values(g.attributes),unique=new Set(attrs.map(a=>a.array.buffer));let bytes=[...unique].reduce((n,b)=>n+b.byteLength,0)+(g.index?.array?.byteLength??0);
 const logical=attrs.reduce((n,a)=>n+a.array.byteLength,0)+(g.index?.array?.byteLength??0);
 actual.push({count,actualChildren:q.totalChildren,actualVertices:g.attributes.position.count,actualTris:g.drawRange.count/3,index:g.index?.array?.constructor?.name??null,indexBytes:g.index?.array?.byteLength??0,attrAlias:g.attributes.color===g.attributes.aCol,logicalBytes:logical,uniqueBytes:bytes,bakeMs:elapsed,groups:g.groups.length,estimated:profileChildBatch(count)});
 g.dispose();
}
console.log(JSON.stringify({falseShadowAudit:auditShadowReceiverChain(entry),actualCityAudit:actualAudit,cityHasCustomSun:/uniform .*uShadow/.test(CITY_FS),contact:{aabb:ab,axisProjectedGap:gap,aabbOcclusion:computeContactShadowFalloff(ab.gapM).occlusion,actualGapOcclusion:computeContactShadowFalloff(gap).occlusion},cost:actual},null,2));
