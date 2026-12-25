// Offline-only CPU source + actual baked member lower-edge capture (Node >=24).
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {registerHooks} from 'node:module';

const root=resolve(process.argv[2]??'.');
const anchors={
 'web/tw-buildings/city/district.mjs':'ddd7ed231efb6a1d12bfd3e8899e80552be68612',
 'web/tw-buildings/city/grammar.mjs':'a8f231227b1c4b67efc72ab22436382ed85f3807',
 'web/tw-buildings/city/palette.mjs':'57e7f1b6201a138795c04d344ab9ca950e5b674d',
 'web/tw-buildings/city/bake.mjs':'88c72dbd63438fd17412c57f30dc124673f04b04',
 'web/tw-buildings/city/shaders.mjs':'b68317701aedfbd6e87749d090e3ba51a9d30751',
 'web/tw-buildings/finish/rng.mjs':'77ffef2c75f202b3064db7d530de55dc28292cd2',
 'web/tw-buildings/finish/palette.mjs':'223a86398f24cde7964c10bef7667a9164da1176',
 'web/vendor/three/build/three.core.min.js':'70c40977daa0f6e1e312c6b58e9bfe49cb5a87a4',
 'web/vendor/three/build/three.module.min.js':'20d3c112761a519c7780a5ccc9f72a40937fa83b'
};
for(const [p,sha] of Object.entries(anchors)){
 const b=readFileSync(resolve(root,p));
 const actual=createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex');
 if(actual!==sha)throw Error('source changed: '+p);
}
registerHooks({resolve(specifier,context,next){
 if(specifier==='three')return {url:pathToFileURL(resolve(root,'web/vendor/three/build/three.module.min.js')).href,format:'module',shortCircuit:true};
 return next(specifier,context);
}});
const imp=p=>import(pathToFileURL(resolve(root,'web/tw-buildings/city',p)));
const {planDistrict}=await imp('district.mjs');
const {generateBuilding}=await imp('grammar.mjs');
const {bakeSector}=await imp('bake.mjs');
const {CITY_ROLE_SEM,CITY_SEM}=await imp('palette.mjs');
const seed=11, lots=planDistrict(seed,30).lots;
const eligible=new Set(['concrete','precast','parapet','cladding','stone','tile']);
const excluded={}, records=[], seen=new Set();
let totalSourceParts=0;
for(const lot of lots){
 const b=generateBuilding(lot,seed);
 for(const p of b.parts){
  totalSourceParts++;
  if(typeof p.id!=='string'||!p.id.startsWith(b.id+'/')||seen.has(p.id))throw Error('invalid/duplicate emitted identity '+p.id);
  seen.add(p.id);
  if(!eligible.has(p.role)){excluded[p.role]=(excluded[p.role]??0)+1;continue;}
  const sem=CITY_ROLE_SEM[p.role];
  const family=sem===CITY_SEM.CONCRETE?'CONCRETE':sem===CITY_SEM.CLADDING?'CLADDING':null;
  if(!family)throw Error('role/semantic mismatch '+p.id);
  const result=bakeSector([p]),geom=result.geometry;
  const pos=geom.getAttribute('position'),nor=geom.getAttribute('normal'),uv=geom.getAttribute('aUv');
  if(pos.count!==24||geom.index.count!==36||result.ranges.length!==1||result.ranges[0].id!==p.id)throw Error('unsupported baked topology '+p.id);
  const wallEdges=[];
  for(let i=0;i<pos.count;i+=4){
   if(Math.abs(nor.getY(i))>.9)continue;
   const vertices=Array.from({length:4},(_,j)=>{
    const k=i+j;return [pos.getX(k),pos.getY(k),pos.getZ(k),uv.getX(k),uv.getY(k)];
   });
   const y0=Math.min(...vertices.map(v=>v[1]));
   const edge=vertices.filter(v=>Math.abs(v[1]-y0)<1e-5);
   if(edge.length!==2)throw Error('no rectangular lower edge '+p.id);
   wallEdges.push(edge);
  }
  if(wallEdges.length!==4)throw Error('unsupported wall face count '+p.id);
  records.push({seed,building:b.id,id:p.id,role:p.role,family,origin:p.origin,yaw:p.yaw,poly:p.poly,z:p.z,wallEdges});
  geom.dispose();
 }
}
console.log(JSON.stringify({schema:'offline-facade-member-capture-v1',base:'149ce7a9807f399219a0905b68eff081053c9367',anchors,seed,buildings:lots.map(x=>x.id),totalSourceParts,excluded,records}));
