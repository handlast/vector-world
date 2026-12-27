import * as T from 'three';
import {bakeSector} from './web/tw-buildings/city/bake.mjs';
import {partitionWallRectOpenings} from './web/tw-buildings/city/profile-opening/wallRectOpeningPartition.mjs';
import {buildWallFinishLayers} from './web/tw-buildings/city/profile-opening/wallFinishLayers.mjs';
import {planDistrict} from './web/tw-buildings/city/district.mjs';
import {generateBuilding} from './web/tw-buildings/city/grammar.mjs';
const p={hostId:'probe',width:4,height:3,thickness:0.4};
const cut=partitionWallRectOpenings(p,[{id:'w',u0:1.5,u1:2.5,v0:1,v1:2}]);
const layers=buildWallFinishLayers(p,{inner:{role:'wood',thickness:.05},outer:{role:'concrete',thickness:.05}});
console.log(process.version,T.REVISION,cut.rects,cut.solidArea,cut.openingArea);
for (const parts of [cut.parts,cut.parts.concat(layers.parts)]) {
  const b=bakeSector(parts), mesh=new T.Mesh(b.geometry,new T.MeshBasicMaterial({side:T.DoubleSide}));
  for (const x of [0,-1.1]) {
    const hits=new T.Raycaster(new T.Vector3(x,1.5,3),new T.Vector3(0,0,-1)).intersectObject(mesh);
    console.log(parts.length,x,hits.length,hits.map(b.memberAt));
  }
  mesh.material.dispose(); b.geometry.dispose();
}
for(const lot of planDistrict(11,10).lots.filter(l=>['nw_01','nw_03'].includes(l.id))){
 const b=generateBuilding(lot,11);
 console.log(b.parts.length,JSON.stringify(b.parts.find(p=>p.id.endsWith('/gf/back/wall0'))));
}
