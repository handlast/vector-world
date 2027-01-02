import {
  Box3, BufferGeometry, DepthTexture, DoubleSide, Matrix4, Mesh, MeshDepthMaterial,
  NearestFilter, OrthographicCamera, Scene, UnsignedIntType, Vector3, WebGLRenderTarget,
} from 'three';
import {buildOpaqueGeometryView} from './glass_sort.mjs';

// Orthographic near-house depth map. Filtering compares depths before
// interpolation; never blurs stored depth or the rendered material image.
export const HOUSE_SHADOW_PROFILES=Object.freeze({
 legacy:Object.freeze({size:512,mode:0,reads:9,radius:1.7}),
 linear512:Object.freeze({size:512,mode:1,reads:20,radius:1.7}),
 soft1024:Object.freeze({size:1024,mode:2,reads:20,radius:3.4}),
 tent1024:Object.freeze({size:1024,mode:3,reads:25,radius:2.5}),
});
export const DEFAULT_HOUSE_SHADOW='tent1024';
export const HOUSE_SHADOW_SIZE=HOUSE_SHADOW_PROFILES[DEFAULT_HOUSE_SHADOW].size;
const PAD=.22;
const corners=[0,1,2,3,4,5,6,7];

function casterBounds(geometry){
  const result=new Box3();
  const positions=geometry.getAttribute('position');
  const count=Math.min(geometry.index.count,geometry.drawRange.count);
  const p=new Vector3();
  for(let i=0;i<count;i++)result.expandByPoint(p.fromBufferAttribute(positions,geometry.index.getX(i)));
  return result;
}

export function fitHouseShadowCamera(camera,bounds,sun,size=HOUSE_SHADOW_SIZE){
  if(bounds.isEmpty()||!sun.toArray().every(Number.isFinite)||sun.lengthSq()<1e-8)return null;
  const center=bounds.getCenter(new Vector3());
  const radius=Math.max(.1,bounds.getSize(new Vector3()).length()*.5);
  const direction=sun.clone().normalize();
  camera.up.set(0,1,0);
  if(Math.abs(direction.y)>.96)camera.up.set(0,0,1);
  camera.position.copy(center).addScaledVector(direction,radius+1);
  camera.lookAt(center);
  camera.updateMatrixWorld();
  const lightBounds=new Box3();
  const point=new Vector3();
  for(const k of corners){
    point.set(k&1?bounds.max.x:bounds.min.x,k&2?bounds.max.y:bounds.min.y,k&4?bounds.max.z:bounds.min.z);
    lightBounds.expandByPoint(point.applyMatrix4(camera.matrixWorldInverse));
  }
  camera.left=lightBounds.min.x-PAD;
  camera.right=lightBounds.max.x+PAD;
  camera.bottom=lightBounds.min.y-PAD;
  camera.top=lightBounds.max.y+PAD;
  camera.near=Math.max(.01,-lightBounds.max.z-PAD);
  camera.far=-lightBounds.min.z+PAD;
  camera.updateProjectionMatrix();
  return {texel:Math.max(camera.right-camera.left,camera.top-camera.bottom)/size,
    invDepth:1/(camera.far-camera.near)};
}

export function createWoodlandHouseShadow(){
  const scene=new Scene();
  const camera=new OrthographicCamera();
  const material=new MeshDepthMaterial({side:DoubleSide,colorWrite:false});
  const empty=new BufferGeometry();
  const mesh=new Mesh(empty,material);
  mesh.frustumCulled=false;
  scene.add(mesh);
  const uniforms={
    uHouseShadowOn:{value:0},uHouseShadow:{value:null},uHouseShadowClip:{value:new Matrix4()},
    uHouseShadowFilterMode:{value:HOUSE_SHADOW_PROFILES[DEFAULT_HOUSE_SHADOW].mode},
    uHouseShadowTexel:{value:0},uHouseShadowInvDepth:{value:0},
  };
  let target=null, source=null, ownedView=null, bounds=null, drawnSun=null;
  let enabled=true, disposed=false, passes=0, triangles=0, profile=DEFAULT_HOUSE_SHADOW;

  function releaseCaster(){
    mesh.geometry=empty;
    // The opaque view owns only its index. The authoritative bake owns the attributes.
    if(ownedView){
      for(const name of Object.keys(ownedView.attributes))ownedView.deleteAttribute(name);
      ownedView.dispose();
      ownedView=null;
    }
    source=null;
    bounds=null;
    triangles=0;
    drawnSun=null;
  }
  function inactive(){
    uniforms.uHouseShadowOn.value=0;
    return false;
  }
  function leave(){
    inactive();
    releaseCaster();
    if(target)target.dispose();
    target=null;
    uniforms.uHouseShadow.value=null;
  }
  function update(renderer,baked,sun,woodland,{hold=false}={}){
    if(disposed)return false;
    if(!woodland){if(target||source)leave();return false;}
    if(!enabled||renderer.getContext().isContextLost())return inactive();
    // Keep the existing silhouette while a newly committed piece animates in.
    // A light change during that animation still reprojects the existing caster.
    if(!hold){
      if(!baked?.geometry?.index)return inactive();
      if(source!==baked.geometry){
        releaseCaster();
        source=baked.geometry;
        ownedView=buildOpaqueGeometryView(baked);
        mesh.geometry=ownedView??source;
        triangles=Math.min(mesh.geometry.index.count,mesh.geometry.drawRange.count)/3;
        bounds=casterBounds(mesh.geometry);
      }
    }
    if(!triangles)return inactive();
    if(drawnSun?.equals(sun)){
      uniforms.uHouseShadowOn.value=1;
      return false;
    }
    inactive();
    const size=HOUSE_SHADOW_PROFILES[profile].size;
    const fit=fitHouseShadowCamera(camera,bounds,sun,size);
    if(!fit)return false;
    if(!target){
      const depth=new DepthTexture(size,size,UnsignedIntType);
      depth.minFilter=depth.magFilter=NearestFilter;
      target=new WebGLRenderTarget(size,size,{depthTexture:depth,stencilBuffer:false});
    }
    const previous=renderer.getRenderTarget(),face=renderer.getActiveCubeFace(),mip=renderer.getActiveMipmapLevel();
    const autoClear=renderer.autoClear;
    try{
      renderer.setRenderTarget(target);
      renderer.autoClear=false;
      renderer.clear(false,true,false);
      renderer.render(scene,camera);
    }finally{
      renderer.autoClear=autoClear;
      renderer.setRenderTarget(previous,face,mip);
    }
    uniforms.uHouseShadow.value=target.depthTexture;
    uniforms.uHouseShadowClip.value.multiplyMatrices(camera.projectionMatrix,camera.matrixWorldInverse);
    uniforms.uHouseShadowTexel.value=fit.texel;
    uniforms.uHouseShadowInvDepth.value=fit.invDepth;
    uniforms.uHouseShadowOn.value=1;
    drawnSun=sun.clone();
    passes++;
    return true;
  }
  function setEnabled(value){
    if(typeof value!=='boolean')throw TypeError('HOUSE_SHADOW_BOOLEAN_REQUIRED');
    enabled=value;
    if(!value)inactive();
  }
  function setProfile(key){
    if(disposed)throw Error('HOUSE_SHADOW_DISPOSED');
    if(typeof key!=='string'||!Object.hasOwn(HOUSE_SHADOW_PROFILES,key))throw Error('UNKNOWN_HOUSE_SHADOW_PROFILE');
    if(profile===key)return false;
    const before=HOUSE_SHADOW_PROFILES[profile],after=HOUSE_SHADOW_PROFILES[key];
    profile=key;uniforms.uHouseShadowFilterMode.value=after.mode;
    if(before.size!==after.size){
      if(target)target.dispose();target=null;uniforms.uHouseShadow.value=null;drawnSun=null;inactive();
    }
    return true;
  }
  function invalidate(){drawnSun=null;inactive();}
  function dispose(){
    if(disposed)return;
    disposed=true;
    leave();
    empty.dispose();
    material.dispose();
  }
  function info(){
    return {enabled,active:uniforms.uHouseShadowOn.value===1,passes,triangles,
      profile,reads:HOUSE_SHADOW_PROFILES[profile].reads,size:target?HOUSE_SHADOW_PROFILES[profile].size:0,texel:uniforms.uHouseShadowTexel.value,disposed};
  }
  return {uniforms,update,setEnabled,setProfile,invalidate,dispose,info};
}
