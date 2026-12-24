// Dev-only controlled WebGL calibration. NOT a witnessed break in real gameplay.
// Evaluated in a new scene, without touching the active game or its camera.
async () => {
  const THREE=await import("three"), {VectorArenaRenderer}=await import("/vector_renderer.js"),
    {DetachedBatch}=await import("/arena/detached_batch.js"), {makeShapeEye}=await import("/arena/typed_shape_eye.js");
  const scene=new THREE.Scene(), arena=new VectorArenaRenderer(scene), layer=arena.envLayer;
  const camera=new THREE.PerspectiveCamera(80,1,.01,500);
  const webgl=new THREE.WebGLRenderer({antialias:false});webgl.setSize(96,96,false);
  const n=4,packet=new ArrayBuffer(24+n*18);
  new Uint32Array(packet,0,6).set([0x31434556,53,n,n,0,0]);
  for(let i=0;i<n;i++){
    new Float32Array(packet,24+12*i,3).set([i%3,1,-6]);
    new Uint8Array(packet,24+12*n+4*i,4).set([51,82,114,51]);
    new Uint16Array(packet,24+16*n+2*i,1)[0]=4211;
  }
  if(!arena.applyBinaryFrame(packet,"shibuya_ward_2025"))throw Error('fixture not accepted');
  const detached=layer.detached=new DetachedBatch(layer);
  const lod={parts:[{start:0,stop:n,tier:'destructible_entity',bldg_id:'fixture'}],ownerByVoxel:new Uint8Array(n)};
  detached.set([['fixture',0,[[0,2],[1,9],[2,2]]]],lod);
  arena.prepareView(camera);
  const eye=makeShapeEye(arena);
  async function observe(){
    const p=eye.capture({kind:'fracture',maxItems:3});eye.begin('calibration',camera);
    webgl.render(scene,camera);eye.end();return eye.read(await p,{maxBytes:4096});
  }
  try {
    const on=await observe();
    detached.mesh.visible=false;
    const off=await observe();
    if(on.batch!=='submitted'||!on.records.length||off.batch==='submitted'||off.records.length)throw Error('calibration +/- failed');
    const verts=detached.mesh.geometry.attributes.position;
    // Independent world vertex reference for first fixture member: unit glyph, scale 6*51/255, no yaw.
    const a=on.records[0].vertices;
    for(let i=0;i<3;i++){
      const expected=[verts.getX(i)*1.2,1+verts.getY(i)*1.2,-6+verts.getZ(i)*1.2];
      if(!expected.every((v,k)=>Math.abs(v-a[i][k])<1e-6))throw Error('incorrect world vertices');
    }
    return {source:'controlled WebGL calibration; not live combat',on,off};
  } finally {webgl.dispose();webgl.forceContextLoss();}
}
