import { pathToFileURL } from 'node:url';
const root=process.argv[2],he='/tmp/vw-he-20261229-1020/3/checkout/research';
const get=async p=>import(pathToFileURL(p).href);
const {ManualPartTransactionPort:P}=await get(root+'/research/vw_636/manualPartTransaction.mjs');
const {deriveCreativeParts,CONSTRUCTION_LABELS}=await get(root+'/tools/creative_corner/creative_material_consumer.mjs');
const {derivePanelFamily}=await get(root+'/tools/creative_corner/material_panel_family.mjs');
const {resolveSurfacePatternPolicy:policy}=await get(he+'/vw_0550_0620_b1/surfacePatternPolicy.mjs');
const {stablePieceSeed:seed,worldPointToLocalUV:uv}=await get(he+'/vw_0550_0620_b2/localMaterialCoords.mjs');
let rows=[];
for(const role of ['wood','tile','concrete','metal','glass'])for(const construction of Object.keys(CONSTRUCTION_LABELS)){
 const p=new P('test');const spec={id:'test/part',role,color:0x888888,widthM:2,height:1.6,depthM:.12,origin:[0,0],construction};
 try{p.create(spec);const children=deriveCreativeParts(p.get(spec.id).part);rows.push({role,construction,children:children.length,policy:policy({role,construction}).status});}catch(e){rows.push({role,construction,error:e.message,policy:policy({role,construction}).status})}
}
const p=new P('test');p.create({id:'test/part',role:'tile',widthM:2,height:1.6,depthM:.12,origin:[0,0],construction:'runningBond'});
const spec=p.get('test/part').part,recipe={unitWidthM:.45,unitHeightM:.22,gapXM:.025,gapYM:.02,staggerFraction:.5};
const a=derivePanelFamily(spec,recipe),b=derivePanelFamily(spec,{...recipe,opening:{x0:-.8,x1:-.6,y0:.05,y1:.15}});const split=b.children.filter(c=>c.fragment!=='whole').map(c=>{const par=a.children.find(z=>z.row===c.row&&z.col===c.col);return {whole:par.childId,fragment:c.childId,sameSeed:seed(spec.id,par.childId)===seed(spec.id,c.childId)}});
const malformed=[{p:[NaN,0,0],f:{origin:[0,0]}},{p:[0,0,0],f:{origin:[Infinity,0]}},{p:[0,0,0],f:{origin:[0,0],yawRad:NaN}}].map(x=>{try{return {accepted:true,uv:uv(x.p,x.f)}}catch(e){return {accepted:false,error:e.message}}});
console.log(JSON.stringify({rows,split,malformed,summary:{realAccepted:rows.filter(x=>!x.error).length,realAcceptedPolicyRejected:rows.filter(x=>!x.error&&x.policy==='REJECTED').length}},null,2));
