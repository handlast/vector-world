import * as THREE from "three";

// R32 carries a piece of scenery, not an energy round. Flat, asymmetric cut
// faces share one rough material/draw. No new fragments, light, glow or trail.
export function makeDebrisHurl(item) {
  if(item?.skill!=="debris_hurl") return null;
  const seed=Array.from(String(item.id??"")).reduce((n,c)=>(Math.imul(n,31)+c.charCodeAt(0))>>>0,1);
  const raw=[[-.83,-.32,-.39],[.43,-.45,-.58],[.79,-.18,.05],[.42,-.24,.56],[-.60,-.38,.40],
             [-.68,.28,-.23],[.05,.51,-.36],[.56,.31,.13],[.20,.32,.52],[-.48,.23,.29]];
  const faces=[[0,2,1],[0,3,2],[0,4,3],[5,6,7],[5,7,8],[5,8,9]];
  for(let i=0;i<5;i++){const j=(i+1)%5;faces.push([i,j,i+5],[j,j+5,i+5]);}
  const v=[],colors=[];let index=0;
  for(const face of faces){
    const shade=[0x72716f,0x747374,0x84817c,0x93908a,0x666462][(index++ + seed)%5];
    const c=new THREE.Color(shade);
    for(const i of face){v.push(...raw[i]);colors.push(c.r,c.g,c.b);}
  }
  const geo=new THREE.BufferGeometry();
  geo.setAttribute('position',new THREE.Float32BufferAttribute(v,3));geo.setAttribute('color',new THREE.Float32BufferAttribute(colors,3));
  geo.computeVertexNormals();geo.computeBoundingSphere();
  const mesh=new THREE.Mesh(geo,new THREE.MeshStandardMaterial({vertexColors:true,side:THREE.DoubleSide,roughness:1,metalness:0}));
  mesh.name="rubble-thrown-chunk";
  const group=new THREE.Group();group.name="debris-hurl";group.add(mesh);
  group.scale.setScalar(Math.max(.15,Math.min(5,Number.isFinite(item.radius)?item.radius:1)));
  const phase=(seed%97)*.16;
  return {group,cuttingEdge:false,rubble:mesh,spinPhase:phase};
}

export function updateDebrisHurl(shot,t) {
  if(!shot.rubble) return;
  // Cosmetic spin only; server snapshots remain the sole root position/velocity.
  shot.rubble.rotation.set(shot.spinPhase+t*3.1,t*1.7,shot.spinPhase*.7+t*2.4);
}
