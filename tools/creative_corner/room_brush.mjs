// Interactive rectangular footprint construction, using actual four authored
// walls and the real single-ledger batch, not a pre-modelled house.
import {buildManualPartFromSpec} from '../../research/vw_636/manualPartTransaction.mjs';
import {deriveCreativeParts,MAX_BOARD_CHILDREN} from './creative_material_consumer.mjs';

export function planRoomBrush(points,{idPrefix,role,color,construction,height,depthM,baseY,boardChildren,support,logJoint}={}){
 if(!Array.isArray(points)||points.length<2||!points.every(p=>Array.isArray(p)&&p.length===2&&p.every(n=>Number.isFinite(n)&&Math.abs(n)<=5.00001)))throw Error('ROOM_INVALID_POINTS');
 if(![baseY,height,depthM].every(Number.isFinite)||height<1||height>5||depthM<.04||depthM>.55||!Number.isInteger(boardChildren)||boardChildren<0||typeof support!=='function'||typeof idPrefix!=='string'||!idPrefix.trim())throw Error('ROOM_INVALID_SETTINGS');
 if(!['solid','slats','runningBond','precast','thinRibs','openFrame','glazedFrame','logWall'].includes(construction))throw Error('ROOM_INVALID_CONSTRUCTION');
 const a=points[0],b=points.at(-1),x0=Math.min(a[0],b[0]),x1=Math.max(a[0],b[0]),z0=Math.min(a[1],b[1]),z1=Math.max(a[1],b[1]);
 const w=x1-x0,d=z1-z0,cx=(x0+x1)/2,cz=(z0+z1)/2;
 if(w<1.6||d<1.6)throw Error('ROOM_TOO_SHORT');
 const endOverhang=construction==='logWall'?depthM*.40:0;
 if(Math.max(Math.abs(x0),Math.abs(x1))+depthM/2+endOverhang>5||Math.max(Math.abs(z0),Math.abs(z1))+depthM/2>5)throw Error('FLOOR_SUPPORT');
 // The rectangular timber brush has a bounded perpendicular butt join:
 // side walls end inside the adjoining wall, rather than touching the empty
 // outer corner of a rounded log. No special fixed house or hidden backdrop.
 const shortSpan=construction==='logWall'?d-depthM*.32:d-depthM;
 const specs=[
 ['南墙',[cx,z1],w+depthM+2*endOverhang,0],['北墙',[cx,z0],w+depthM+2*endOverhang,0],
 ['东墙',[x1,cz],shortSpan,Math.PI/2],['西墙',[x0,cz],shortSpan,Math.PI/2],
 ].map(([name,origin,widthM,yawRad])=>({id:idPrefix+'-'+name,origin,widthM,height,depthM,baseY,role,color,construction,yawRad,...(logJoint===undefined?{}:{logJoint})}));
 if(!specs.every(support))throw Error('FLOOR_SUPPORT');
 const newParts=specs.map(buildManualPartFromSpec),newChildren=newParts.reduce((n,p)=>n+deriveCreativeParts(p).length,0);
 if(boardChildren+newChildren>MAX_BOARD_CHILDREN)throw Error('CREATIVE_BOARD_CHILD_BUDGET');
 return {specs,newParts,newChildren,totalChildren:boardChildren+newChildren,spanX:w,spanZ:d};
}
