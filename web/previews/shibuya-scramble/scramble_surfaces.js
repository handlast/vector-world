import * as THREE from "three";
import {createStreetCurbPreviewMesh} from "./surfaces/street_curb_preview_mesh.js";
import {roadSurfaceReliefMaterial} from "./surfaces/road_surface_relief_material.js";
import {attachFacadeCornerNormals} from "./facades/facade_corner_normals.js";
import {facadeProfileFor} from "./facades/facade_profiles.js";
import {facadeShaderMaterial} from "./facades/facade_shader_material.js";
import {QFRONT_QS_EYE_SPEC, QFRONT_SOURCE_KEY, attachEmptyFrontageArcU, attachQfrontScrambleArcU} from "./facades/qfront_scramble_arc.js";
import {MAGNET_FORUM_VISION_SPEC, MAGNET_SOURCE_KEY, attachMagnetCornerSwU} from "./facades/magnet_corner_sw.js";
import {STREET_COMMERCIAL_STYLE_ID} from "./facades/street_commercial_template.js";
import {resolveExportedFrontageAllocations} from "./facades/exported_allocation_resolver.js";

import {buildMaterial1024LutData} from "../../shibuya_materials_lut.js";


// Shared by the independent survey viewer and arena; no HUD, camera or render loop.
export function buildScrambleSurfaces(scene,layout,curbGeometry,exportedAllocations,surfaceNormals=null){
const unpacked = buildMaterial1024LutData();
const material = (id,color) => new THREE.MeshStandardMaterial({
  color, roughness:unpacked[id*4]/255, metalness:unpacked[id*4+1]/255, side:THREE.DoubleSide,
});
const roadBump={value:1};
const pave=roadSurfaceReliefMaterial(unpacked,"granite",0x99958a,roadBump);
const asphalt=roadSurfaceReliefMaterial(unpacked,"asphalt",0x3c444b,roadBump,surfaceNormals);
const paint=roadSurfaceReliefMaterial(unpacked,"paint",0xe5e4d8,roadBump);
const wall=material(2,0x7a8c99), roof=material(5,0x99a6ad), sourceWall=material(2,0x8f989f);
function toShape([outer,...holes]){
 const points=ring=>ring.map(([x,z])=>new THREE.Vector2(x,-z));
 const shape=new THREE.Shape(points(outer));
 shape.holes=holes.map(ring=>new THREE.Path(points(ring)));
 return shape;
}
function surface(rings,y,mat){
 const geo=new THREE.ShapeGeometry(toShape(rings));
 geo.rotateX(-Math.PI/2);
 const mesh=new THREE.Mesh(geo,mat);mesh.position.y=y;scene.add(mesh);return mesh;
}
const [x0,z0,x1,z1] = layout.bounds;
surface([[[x0,z0],[x1,z0],[x1,z1],[x0,z1]]],-.08,pave);
for(const rings of layout.roads)surface(rings,0.,asphalt);
const curbMat=material(38,0x6d6a61);
const curbPreview=createStreetCurbPreviewMesh(curbGeometry,pave,curbMat);
scene.add(curbPreview);
const oldWalkway=layout.walkways.map(rings=>surface(rings,.009,pave));
oldWalkway.forEach(mesh=>{mesh.visible=false;});
const markGeometry=[];
for(const mark of layout.marks) {
 const [a,b,c,d] = mark.points;
 const along=new THREE.Vector2(c[0]+d[0]-a[0]-b[0],c[1]+d[1]-a[1]-b[1]).normalize();
 const station=([x,z])=>x*along.x+z*along.y;
 const quad=[a,b,d,c];
 function clip(ring, edge, side) {
   const result=[];
   for(let i=0;i<ring.length;i++){
     const p=ring[i],q=ring[(i+1)%ring.length];
     const u=side*(station(p)-edge),v=side*(station(q)-edge);
     if(u>=0)result.push(p);
     if((u>=0)!==(v>=0)){
       const t=u/(u-v);result.push(p.map((value,j)=>value+(q[j]-value)*t));
     }
   }
   return result;
 }
 const lo=Math.min(...quad.map(station)),hi=Math.max(...quad.map(station));
 const pitch=.79;
 for(let u=lo+.18;u<hi;u+=pitch){
   const strip=clip(clip(quad,u,1),u+pitch*.54,-1);
   for(let j=1;j+1<strip.length;j++){
     for(const [x,z] of [strip[0],strip[j],strip[j+1]])markGeometry.push(x,.018,z);
   }
 }
}
const marks=new THREE.BufferGeometry();
marks.setAttribute("position",new THREE.Float32BufferAttribute(markGeometry,3));
marks.computeVertexNormals();
scene.add(new THREE.Mesh(marks,paint));
const blockGroup=new THREE.Group();scene.add(blockGroup);
const decorated=[];
const exportedProfiles = resolveExportedFrontageAllocations(layout.buildings, exportedAllocations);
layout.buildings.forEach((building, partIndex) => {
 const {rings,height,exact,source_key} = building;
 const geo=new THREE.ExtrudeGeometry(toShape(rings),{depth:height,bevelEnabled:false});
 geo.rotateX(-Math.PI/2);
 const base=[roof,exact?sourceWall:wall];
 const mesh=new THREE.Mesh(geo,base);
 blockGroup.add(mesh);
 // Ordinary frontage parts resolve strictly via offline-exported part_id + source_group_id;
 // never fall back to array index, footprint area, or bare source_key for template styles.
 const exportedProfile = exportedProfiles[partIndex];
 const cornerAnchor = facadeProfileFor(source_key);
 const landmarkProfile = cornerAnchor && cornerAnchor.style !== STREET_COMMERCIAL_STYLE_ID ? cornerAnchor : null;
 const profile = exportedProfile || landmarkProfile;
 if(profile){
   attachFacadeCornerNormals(geo,rings);
   const frontageScreen=source_key===QFRONT_SOURCE_KEY ? QFRONT_QS_EYE_SPEC
     : source_key===MAGNET_SOURCE_KEY ? MAGNET_FORUM_VISION_SPEC : null;
   if(source_key===QFRONT_SOURCE_KEY) attachQfrontScrambleArcU(geo);
   else if(source_key===MAGNET_SOURCE_KEY) attachMagnetCornerSwU(geo);
   else attachEmptyFrontageArcU(geo);
   const styledRoof=material(profile.roof,profile.roofProfile?.capColor ?? profile.color);
   const styled=facadeShaderMaterial(profile,unpacked,height,frontageScreen);
   decorated.push({source_key,partIndex,mesh,base,styled:[styledRoof,styled]});
 }
});
return {blockGroup,decorated,curbPreview,oldWalkway,roadBump};
}
