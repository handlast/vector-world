import {pathToFileURL} from 'node:url';
const root=process.env.VW_CHECKOUT,receipt='/tmp/vw-he-20261229-1550';const get=async p=>import(pathToFileURL(p).href),f=(lane,part,file)=>get(receipt+'/lane'+lane+'/research/'+part+'/'+file+'.mjs');
const {ManualPartTransactionPort:P,buildManualPartFromSpec,validateManualPartState}=await get(root+'/research/vw_636/manualPartTransaction.mjs');
const {derivePanelFamily,bakePanelFamily}=await get(root+'/tools/creative_corner/material_panel_family.mjs');
const {bakeCreativeParts,CONSTRUCTION_LABELS}=await get(root+'/tools/creative_corner/creative_material_consumer.mjs');
const {bakeSector}=await get(root+'/web/tw-buildings/city/bake.mjs');const T=await get(root+'/web/vendor/three/build/three.module.min.js');
const {preflightGestureBudget}=await f(0,'vw_1250_b1','gestureBudgetPreflight');
const {clipCourseRect2D}=await f(0,'vw_1250_b2','courseClip2D');
const {buildVerticalCourses}=await f(0,'vw_1250_b3','topCourseCoverage');
const {projectRotatedWallOpening}=await f(1,'vw_1120_b5','rotatedWallOpeningBasis');
const {evaluateVerificationEvidence}=await f(1,'vw_1120_b4','verificationEvidenceGate');
const {cutPanelWithAnchor}=await f(2,'vw_1107_b1','materialAnchorCut');
const {createSubstrateRecord,VALID_CONSTRUCTIONS}=await f(2,'vw_1107_b2','substrateFinishLayer');
const {resolveGrainAxis}=await f(2,'vw_1107_b5','grainAxisMetadata');
const {createLedger,restoreMaterialAnchorBatch}=await f(2,'vw_1107_b4','atomicBatchRestore');
const {computeBrushedMetalAttenuation}=await f(2,'vw_1107_b6','brushedMetalFilter');
const samples=[[1.5,.24],[1.5,.35],[1.5,.60],[.8,.35],[1.5,2.35]];
const out={walls:[],rotated:[],cutUV:[],actualBudget:[],realCombos:[]};
for(const yaw of [0,.37,Math.PI/2]){
 const b=new P('wall');b.create({id:'wall/a',role:'tile',widthM:4,height:2.4,depthM:.12,baseY:2,yawRad:yaw,origin:[3,4],construction:'runningBond'});let w=b.get('wall/a').part;
 const full={unitWidthM:.45,unitHeightM:.22,gapXM:.01,gapYM:.01,staggerFraction:.5};const a=derivePanelFamily(w,full);let pieces=[];
 for(const c of a.children){const r={x0:c.x0+2,x1:c.x1+2,y0:c.y0-2,y1:c.y1-2};const got=clipCourseRect2D({rect:r,opening:{x0:1,x1:2,y0:.26,y1:.54}});for(const p of got.pieces){let x0=p.x0-2,x1=p.x1-2,y0=p.y0+2,y1=p.y1+2;pieces.push(validateManualPartState({...c.part,id:c.childId+'/probe/'+p.kind,poly:[[x0,y0],[x1,y0],[x1,y1],[x0,y1]],meta:{...c.part.meta,widthM:x1-x0,height:y1-y0,baseY:y0}},{owner:'probe'}));}}
 let ref=bakePanelFamily(w,{...full,opening:{x0:-1,x1:0,y0:2.26,y1:2.54}}).geometry,geo=bakeSector(pieces,{owner:'probe'}).geometry;
 function hits(g){const mat=new T.MeshBasicMaterial({side:T.DoubleSide}),mesh=new T.Mesh(g,mat);mesh.updateMatrixWorld(true);let h=samples.map(([x,y])=>{let u=x-2,z=w.z[1]+1;return new T.Raycaster(new T.Vector3(3+Math.cos(yaw)*u+Math.sin(yaw)*z,2+y,4-Math.sin(yaw)*u+Math.cos(yaw)*z),new T.Vector3(-Math.sin(yaw),0,-Math.cos(yaw)),0,3).intersectObject(mesh).length});mat.dispose();return h;}
 out.walls.push({yaw,ref:hits(ref),candidate:hits(geo),triangles:[ref.index.count/3,geo.index.count/3],boardUnchanged:b.revision===1&&b.list().length===1});ref.dispose();geo.dispose();
 const W=(u,y,z=0)=>({x:3+Math.cos(yaw)*u+Math.sin(yaw)*z,y,z:4-Math.sin(yaw)*u+Math.cos(yaw)*z});
 const args={wallCenter:W(0,3.2),wallWidthM:4,wallHeightM:2.4,yawRad:yaw};
 out.rotated.push({yaw,onPlane:projectRotatedWallOpening({...args,worldPointA:W(-.5,2.3),worldPointB:W(.5,3.5)}),offPlane:projectRotatedWallOpening({...args,worldPointA:W(-.5,2.3,50),worldPointB:W(.5,3.5,50)})});
 let cut=cutPanelWithAnchor({processUnitId:'wood/1',parentGeometryId:'wall/a',anchorOrigin:W(0,2),yawRad:yaw,widthM:4,heightM:2.4,opening:{uMin:1,uMax:2,vMin:.26,vMax:.54}});
 out.cutUV.push({yaw,expected:{u:1,v:.7,w:0},actual:cut.sampleLocalUV(W(1,2.7))});
}
for(const [n,h,old] of [[6,2.4,0],[5,3.2,0],[4,3.2,90],[4,2.4,90]]){let parts=Array.from({length:n},(_,i)=>buildManualPartFromSpec({id:'w'+i,role:'tile',widthM:8,height:h,depthM:.12,construction:'runningBond',origin:[0,i*3]}));let counts=parts.map(p=>{let x=bakeCreativeParts([p]);let n=x.totalChildren;x.geometry.dispose();return n;});out.actualBudget.push({counts,old,result:preflightGestureBudget({existingChildCount:old,segments:counts.map(childCount=>({childCount}))})});}
for(const role of ['wood','tile','concrete','metal','glass'])for(const construction of Object.keys(CONSTRUCTION_LABELS)){let p=buildManualPartFromSpec({id:'x',role,widthM:2,height:2.4,depthM:.12,construction});let x=bakeCreativeParts([p]);out.realCombos.push({role,construction,actual:x.totalChildren,newCandidate:createSubstrateRecord({role,construction,thicknessM:.12,substrateColorHex:0xAAA999}).ok});x.geometry.dispose();}
out.fakeEvidence=evaluateVerificationEvidence({provenanceHash:'1'.repeat(64),materialParams:{roughness:.5,metalness:.1,thicknessM:.2},pairings:['fake/anything'],captureA1:{sha256:'a'.repeat(64),byteLength:1,runId:'fake1'},captureA2:{sha256:'a'.repeat(64),byteLength:1,runId:'fake2'},captureB:{sha256:'b'.repeat(64),byteLength:1,runId:'fakeB'}});
out.grainActual=resolveGrainAxis(built());function built(){return buildManualPartFromSpec({id:'pillar',role:'wood',widthM:.28,height:2.4,depthM:.28,construction:'solid'})}
out.grainZ=resolveGrainAxis({grainAxis:'z'});try{buildManualPartFromSpec({id:'pillar',role:'wood',widthM:.28,height:2.4,depthM:.28,grainAxis:'z'});out.grainZActual='accepted'}catch(e){out.grainZActual=e.message}
out.budgetBypass=preflightGestureBudget({segments:[{childCount:2000}],perSegmentLimit:3000,boardLimit:4000});
out.top=buildVerticalCourses({wallHeightM:2.4});
out.topGapCase=buildVerticalCourses({wallHeightM:.225,brickHeightM:.22,mortarM:.01});
out.restore={};for(const c of Object.keys(CONSTRUCTION_LABELS)){const l=createLedger();out.restore[c]=restoreMaterialAnchorBatch(l,[{id:'x',recipe:'wood/'+c,thicknessM:.12}]).ok;}
out.metal=[2.5,5,10].map(x=>computeBrushedMetalAttenuation({scaleU:2.4,scaleV:138,duPerPx:x/384,dvPerPx:x/384}));
console.log(JSON.stringify(out,null,2));
