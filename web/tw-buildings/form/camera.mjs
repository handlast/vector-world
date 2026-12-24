import * as THREE from 'three';
export function frameCamera(cam,item){
 const lo=new THREE.Vector3(...item.bounds.min),hi=new THREE.Vector3(...item.bounds.max),target=lo.clone().add(hi).multiplyScalar(.5);
 const span=hi.sub(lo).addScalar(1),dist=Math.max(span.x,span.z,span.y)*2.04/Math.min(1,cam.aspect);
 cam.position.copy(target).add(new THREE.Vector3(-.85,.55,-1.5).normalize().multiplyScalar(dist));
 cam.lookAt(target);cam.updateMatrixWorld();return target;
}
