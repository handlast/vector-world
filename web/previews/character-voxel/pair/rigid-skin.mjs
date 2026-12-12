import * as T from '../vendor/three.module.min.js';

export function bindVoxelParts(source) {
  source.updateMatrixWorld(true);
  const target=new T.Group();target.name=source.name;target.userData={...source.userData};
  const base=new T.Bone();base.name='Root';target.add(base);
  const bones=[base], meshes=[];
  function walk(node,parentBone) {
    for (const child of node.children) {
      if (child.isMesh) {
        meshes.push({geometry:child.geometry.clone().applyMatrix4(child.matrixWorld),material:child.material,
          joint:bones.indexOf(parentBone),name:child.name});
      } else if (child.isGroup || child.isBone) {
        const bone=new T.Bone();bone.name=child.name;
        bone.position.copy(child.position);bone.quaternion.copy(child.quaternion);bone.scale.copy(child.scale);
        parentBone.add(bone);bones.push(bone);walk(child,bone);
      } else if (child.isObject3D) {
        const socket=new T.Object3D();socket.name=child.name;
        socket.position.copy(child.position);socket.quaternion.copy(child.quaternion);parentBone.add(socket);
      }
    }
  }
  walk(source,base);
  // Add stable socket origins where the author has corresponding pins.
  for (const [boneName,name] of [
    ['Hand_L','Socket_Cast_L'],['Hand_R','Socket_Cast_R'],['Head','Socket_Head'],
    ['Tail','Socket_Tail'],['Tail_01','Socket_Tail'],['AdaptationWheel','Socket_Wheel']
  ]) {
    const joint=bones.find(b=>b.name===boneName);
    if(joint && !target.getObjectByName(name)){
      const socket=new T.Object3D();socket.name=name;joint.add(socket);
    }
  }
  target.updateMatrixWorld(true);
  const skeleton=new T.Skeleton(bones);
  for (const {geometry,material,joint,name} of meshes) {
    const count=geometry.getAttribute('position').count, ids=new Uint16Array(count*4), weights=new Float32Array(count*4);
    for(let i=0;i<count;i++){ids[4*i]=joint;weights[4*i]=1;}
    geometry.setAttribute('skinIndex',new T.BufferAttribute(ids,4));geometry.setAttribute('skinWeight',new T.BufferAttribute(weights,4));
    const mesh=new T.SkinnedMesh(geometry,material);mesh.name=name;mesh.castShadow=true;mesh.frustumCulled=false;
    target.add(mesh);mesh.bind(skeleton,new T.Matrix4());
  }
  return target;
}

export function makeJointCheck(model){
  const keys=model.userData.characterProfile?.kind==='creature' ? ['HeadWingUpper_L','TailMid','TailHead','Jaw','TailTip'] : [];
  const bone=[...keys,'Forearm_R','Forearm_L','UpperArm_R','Head'].map(n=>model.getObjectByName(n)).find(n=>n?.isBone);
  if(!bone)return [];
  const q=bone.quaternion.clone(), swung=q.clone().multiply(new T.Quaternion().setFromAxisAngle(new T.Vector3(1,0,0),-.52));
  return [new T.AnimationClip('Rig_Check',1,[new T.QuaternionKeyframeTrack(bone.name+'.quaternion',[0,.5,1],[...q.toArray(),...swung.toArray(),...q.toArray()])])];
}
