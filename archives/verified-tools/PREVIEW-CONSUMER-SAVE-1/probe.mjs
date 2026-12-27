import fs from 'node:fs';import path from 'node:path';import {pathToFileURL} from 'node:url';import {tmpdir} from 'node:os';
const dir=fs.mkdtempSync(path.join(tmpdir(),'pcs-probe-'));
const {parseRoomJson}=await import(pathToFileURL(path.resolve('./research/preview/vw572_room_adapter/room_adapter.mjs')));
const {createMemberBridge}=await import(pathToFileURL(path.resolve('./research/preview/vw573_member_bridge/member_bridge.mjs')));
const {saveRecipe,materializeRecipe}=await import(pathToFileURL(path.resolve('./research/preview/vw612_recipe_roundtrip/recipe_roundtrip.mjs')));
const {validateCaptureReceipt,validateCaptureTriple}=await import(pathToFileURL(path.resolve('./research/preview/vw575_capture_handoff/capture_handoff.mjs')));
import {isDeepStrictEqual} from 'node:util';
const root=process.cwd(), rp='engine/data/interiors/magnet_street_shop.json', raw=JSON.parse(fs.readFileSync(rp,'utf8'));const altered={...raw,is_surveyed_interior:true};
const room=parseRoomJson(altered,{sourcePath:rp,sourceSha256:'a'.repeat(64),requireSource:true});
console.log('572',JSON.stringify({rawSurvey:raw.is_surveyed_interior,accepted:room.ok,claimed:room.survey_label,sha:room.source?.sha256}));
for(const seed of [11,17,23]){
 const opts={seed,districtCount:1};
 const macro=createMemberBridge({...opts,lod:'macro'}),detail=createMemberBridge({...opts,lod:'detail'}), id=macro.buildingIds[0], m=macro.listMembers(id), d=detail.listMembers(id), k=macro.getMemberKey(id,m[0]), prov=macro.getBuildingProvenance(id);
 const before=prov.positionSha256, same=isDeepStrictEqual(m,d); try{prov.positionSha256='a'.repeat(64)}catch{};const forged=macro.lookupMemberByKey({...k,geometrySha256:'a'.repeat(64)});
 console.log('573',JSON.stringify({seed,m:m.length,d:d.length,same,original:before!==prov.positionSha256,forged:forged.ok}));macro.dispose();detail.dispose();
 const base={seed,districtCount:1,lotId:id,frontageW:10,lotDepth:15};
 const a=saveRecipe({...base,paletteOverride:{glass:0}}, {repoRoot:root}),b=saveRecipe({...base,paletteOverride:{glass:0xffffff}}, {repoRoot:root});
 const aa=materializeRecipe(a.recipe,{repoRoot:root}),bb=materializeRecipe(b.recipe,{repoRoot:root});
 console.log('612',JSON.stringify({seed,saved:a.ok&&b.ok,materialized:aa.ok&&bb.ok,sameBuffers:isDeepStrictEqual(aa.buffers,bb.buffers)}));
}
function fakePng(i){let b=Buffer.alloc(24+i);Buffer.from([137,80,78,71,13,10,26,10]).copy(b);b.writeUInt32BE(10,16);b.writeUInt32BE(10,20);const p=path.join(dir,'fixture-not-png-'+i+'.png');fs.writeFileSync(p,b);return p;}
const a1={rendererString:'ANGLE GPU',seed:11,cameraPos:[0,1,2],presetKey:'day',pngPath:fakePng(1)},b={...a1,seed:17,pngPath:fakePng(2)},a2={...a1,cameraPos:[100,2,3],pngPath:fakePng(3)};
console.log('575',JSON.stringify({single:validateCaptureReceipt(a1),triple:validateCaptureTriple({a1,b,a2})}));
