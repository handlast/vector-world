# Independent evidence reproduction: set VW_CANDIDATE_CHECKOUT, VW_THREE_HOOK,
# VW_CHROME, VW_CANDIDATE_HTML as applicable. Environment paths normalized.
R="${VW_CANDIDATE_CHECKOUT:?set VW_CANDIDATE_CHECKOUT}"; VW_CHECKOUT="$R" node --import "$VW_THREE_HOOK" --input-type=module - "$R" <<'JS'
import {pathToFileURL} from 'node:url';
const load=(p)=>import(pathToFileURL(process.argv[2]+'/'+p).href)
const {ManualPartTransactionPort:P}=await load('research/vw_636/manualPartTransaction.mjs');
const {derivePanelFamily}=await load('tools/creative_corner/material_panel_family.mjs');
const {bakeSector}=await load('web/tw-buildings/city/bake.mjs');
const {bakeCreativeParts,CONSTRUCTION_LABELS}=await load('tools/creative_corner/creative_material_consumer.mjs');
const {previewSurfaceFinishChange,previewCreativeMaterialChange}=await load('tools/creative_corner/material_realism.mjs');
const {restoreMaterialAnchorBatch}=await load('tools/creative_corner/material_anchor.mjs');
const create={id:'sol/wall',role:'tile',color:0xaa5555,widthM:2,height:1.6,depthM:.12,origin:[0,0],construction:'runningBond'};
let p=new P('sol');p.create(create);
const recipe={unitWidthM:.45,unitHeightM:.22,gapXM:.025,gapYM:.02,staggerFraction:.5};
const a=derivePanelFamily(p.get(create.id).part,recipe), b=derivePanelFamily(p.get(create.id).part,{...recipe,opening:{x0:-.8,x1:-.6,y0:.05,y1:.15}});
function proof(c,pt){const g=bakeSector([c.part]).geometry;const po=g.attributes.position, i=g.index, uv=g.attributes.aUv;for(let t=0;t<i.count;t+=3){let idx=[i.getX(t),i.getX(t+1),i.getX(t+2)];if(!idx.every(k=>Math.abs(po.getZ(k)-c.part.z[1])<1e-6))continue;let q=idx.map(k=>[po.getX(k),po.getY(k)]);const f=(a,b,c)=>((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]));let w=[f(q[1],q[2],pt),f(q[2],q[0],pt),f(q[0],q[1],pt)].map(v=>v/f(q[0],q[1],q[2]));if(!w.every(x=>x>=-1e-6))continue;return {seed:g.attributes.aSem.getY(idx[0]),uv:[w.reduce((s,x,j)=>s+x*uv.getX(idx[j]),0),w.reduce((s,x,j)=>s+x*uv.getY(idx[j]),0)]};}throw Error('not on surface');}
const o=a.children.find(x=>x.row===0&&x.col===0);
const split=b.children.filter(x=>x.fragment!=='whole').map(c=>{let pt=[(c.x0+c.x1)/2,(c.y0+c.y1)/2];return {id:c.fragment,pt,old:proof(o,pt),new:proof(c,pt)};});
const matrix=[];for(const role of ['wood','tile','metal','glass','concrete'])for(const construction of Object.keys(CONSTRUCTION_LABELS)){try{const t=new P('matrix');t.create({...create,id:'matrix/wall',role,construction});const bs=bakeCreativeParts(t.list().map(r=>r.part));matrix.push({role,construction,children:bs.totalChildren,finite:bs.geometry.attributes.aUv.array.every(Number.isFinite)});bs.geometry.dispose()}catch(e){matrix.push({role,construction,error:e.message})}}
const s=new P('coat');s.create({...create,id:'coat/wall',role:'concrete',construction:'solid',color:0xaaa999});const start=s.get('coat/wall').part;previewSurfaceFinishChange(s,'coat/wall','paint_matte').commit();previewCreativeMaterialChange(s,'coat/wall',{color:0x224488}).commit();const painted=s.get('coat/wall').part;previewSurfaceFinishChange(s,'coat/wall','raw_sand_pores').commit();const stripped=s.get('coat/wall').part;
const q=new P('restore');const rev=q.revision;const invalidSpec={...create,id:'sol/wrong',role:'wood',construction:'solid',surfaceFinish:'paint_matte'};
let atomic;try{restoreMaterialAnchorBatch(q,[{...create,id:'sol/good'},invalidSpec]);atomic={revBefore:rev,revAfter:q.revision,records:q.list().length};bakeCreativeParts(q.list().map(r=>r.part));}catch(e){atomic={...atomic,error:e.message,revAfter:q.revision,records:q.list().length};}
console.log(JSON.stringify({split,matrix:{count:matrix.length,passing:matrix.filter(x=>x.finite).length,errors:matrix.filter(x=>!x.finite)},coat:{old:start.color,painted:painted.color,stripped:stripped.color,paintedMeta:painted.meta,geometryEqual:JSON.stringify(start.poly)===JSON.stringify(stripped.poly)},atomic},null,2))
JS
