import {pathToFileURL} from 'node:url';
const root=process.argv[2],he=process.argv[3]??'/tmp/vw-he-20261229-1020/5/checkout/research',get=async p=>import(pathToFileURL(p).href);
const {ManualPartTransactionPort:P}=await get(root+'/research/vw_636/manualPartTransaction.mjs');
const {bakeCreativeParts:bake}=await get(root+'/tools/creative_corner/creative_material_consumer.mjs');
const {measureConstructionEnvelope:measure}=await get(he+'/vw_0720_b1/envelopeMetrics.mjs');
const {solvePanelIntervals:solve}=await get(he+'/vw_0720_b2/endPolicySolver.mjs');
const {evaluateEdgeContact:contact}=await get(he+'/vw_0720_b3/contactGapGuard.mjs');
const T=await get(root+'/web/vendor/three/build/three.module.min.js');
const rows=[];
for(const [role,construction,w,h,yGood,yGap,unit,gap] of [['tile','runningBond',2,1.6,.11,.23,.45,.025],['concrete','precast',2.1,1.6,.4,.81,1.1,.025],['wood','slats',1.79,1.6,.8,null,.14,.16],['metal','thinRibs',1.32,1.6,.8,null,.07,.2],['wood','slats',.1,1.6,.8,null,.14,.16],['wood','slats',1.75,1.6,.8,null,.14,.16]]){
const p=new P('test');p.create({id:'test/part',role,widthM:w,height:h,depthM:.12,origin:[0,0],construction});
const part=p.get('test/part').part,b=bake([part]);const x0=Math.min(...part.poly.map(p=>p[0])),z=(part.z[0]+part.z[1])/2;
const pieces=b.children.map(c=>({start:Math.min(...c.part.poly.map(p=>p[0]))-x0,end:Math.max(...c.part.poly.map(p=>p[0]))-x0}));
const m=measure({construction,axis:'width',logicalSpan:w,pieces});
const c=contact({occupiedBounds:m.occupiedBounds,logicalBounds:m.logicalBounds,neighborEdge:m.occupiedBounds.end});
const mesh=new T.Mesh(b.geometry,new T.MeshBasicMaterial({side:T.DoubleSide}));mesh.updateMatrixWorld(true);
const ray=y=>{const r=new T.Raycaster(new T.Vector3(x0+m.occupiedBounds.end+.003,y,z),new T.Vector3(-1,0,0),0,.006);return r.intersectObject(mesh).length};
// actual source can clip tail at parent boundary; compare the first row only.
const minY=Math.min(...part.poly.map(p=>p[1]));
const firstRow=b.children.filter(c=>Math.abs(Math.min(...c.part.poly.map(p=>p[1]))-minY)<1e-7);
const solved=solve({parentId:part.id,logicalSpan:w,pieceWidth:unit,gap});
rows.push({role,construction,w,h,children:b.totalChildren,firstRowActual:firstRow.length,physicalBounds:m.occupiedBounds,claimedPhysicalContact:c.physicalContact,yGood,goodHits:ray(yGood),yGap,gapHits:yGap===null?null:ray(yGap),defaultSolverStatus:solved.ok,defaultSolverPieces:solved.pieces?.length,defaultSolverTail:solved.trailingGap,actualTail:m.trailingGap,actualParentId:part.id,candidateFirstId:solved.pieces?.[0]?.id,actualFirstId:firstRow[0]?.childId});
b.geometry.dispose();mesh.material.dispose();
}
const tiny=solve({parentId:'test',logicalSpan:1e-8,pieceWidth:.14,gap:.16,policy:'trim_last',minTrimWidth:.01});
const overflow=measure({construction:'solid',axis:'width',logicalStart:1e308,logicalSpan:1e308,pieces:[{start:0,end:1}]});
console.log(JSON.stringify({rows,tiny,overflow},null,2));
