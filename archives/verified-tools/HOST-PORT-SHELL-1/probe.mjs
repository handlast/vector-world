import {pathToFileURL} from 'node:url';
import {resolve} from 'node:path';
const load = path => import(pathToFileURL(resolve('web/tw-buildings',path)));
const {planDistrict}=await load('city/district.mjs');
const {generateBuilding}=await load('city/grammar.mjs');
const {extractApertureHostFrame}=await load('city/profile-opening/apertureHostFrame.mjs');
const {buildCoreShellPreview}=await load('city/profile-opening/coreShellAdapter.mjs');
const {extractMemberAnchors,buildSnapHintOverlay,hoverSnapTarget}=await load('research/vw-538-interaction/anchors.mjs');
const attempt=fn=>{try{const x=fn();return [x.verified??null,x.verificationStatus??'NO_STATUS',x.editMode]}catch(e){return e.code||e.message}};
for(const seed of [11,17,23]){
 const lot=planDistrict(seed,1).lots[0],b=generateBuilding(lot,seed),wrong=generateBuilding(lot,seed===11?17:11);
 const p=b.parts.find(x=>x.id.endsWith('/front/lintel')),shift={...p,origin:[p.origin[0]+500,p.origin[1]]};
 const frame=building=>attempt(()=>extractApertureHostFrame({lot,seed,hostId:lot.id,memberId:p.id,building}));
 const shell=building=>attempt(()=>buildCoreShellPreview({lot,seed,building}));
 const both=building=>[frame(building),shell(building)];
 const forged={...b,parts:b.parts.map(x=>x===p?shift:x)};
 const movedCore={...b,parts:b.parts.map(x=>x.id.endsWith('/core/main')?{...x,origin:shift.origin}:x)};
 const dup={...b,parts:[...b.parts,b.parts.find(x=>x.id.endsWith('/core/main'))]};
 const fake={sourceParts:[{...shift}],sourceVersion:'fake'};
 console.log(JSON.stringify({seed,original:both(b),wrong:both(wrong),wrongEdited:both({...wrong,edited:true}),
  hybrid:both({...wrong,spec:b.spec}),shift:both(forged),movedCore:both(movedCore),dup:both(dup),
  idOnly:attempt(()=>extractMemberAnchors(shift,{knownIds:new Set([p.id])})),
  fake:attempt(()=>extractMemberAnchors(shift,fake)),fakeOverlay:attempt(()=>buildSnapHintOverlay([shift],fake)),
  fakeSnap:attempt(()=>{const o=buildSnapHintOverlay([shift],fake);return hoverSnapTarget(o,o.hints[0].midpoints[0].point)})}));
}
