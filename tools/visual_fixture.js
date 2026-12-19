// Appended only in the local acceptance browser. No game commands or events.
window.practiceReady = () => Boolean(playerActorId && evidenceStateStamp?.state_seq >= 55 && evidenceRenderFrameId && !sceneFramePending());
window.practiceWall = () => {
  const wall = new THREE.Mesh(new THREE.BoxGeometry(6, 20, .3),
    new THREE.MeshBasicMaterial({color:0x404040}));
  wall.position.copy(camera.position).addScaledVector(camera.getWorldDirection(new THREE.Vector3()), 6);
  wall.quaternion.copy(camera.quaternion);
  scene.add(wall);
};
window.practiceBloom = strength => {
  if (strength !== undefined) bloom.strength = strength;
  return {enabled: bloom.enabled && composer.passes.includes(bloom), strength:bloom.strength};
};
window.practiceProp = () => {
  const prop = state.practice_prop;
  const box = new THREE.Mesh(new THREE.BoxGeometry(.8,.8,.8),
    new THREE.MeshBasicMaterial({color:0x00ffcc}));
  box.position.fromArray(prop.position);
  scene.add(box);
  const bind = register => register({instanceId:prop.instance_id, node:box, isolatedTargetOnly:true});
  effectBindings.push(bind);
  window.retireProp = () => {
    effectBindings.splice(effectBindings.indexOf(bind), 1);
    scene.remove(box);
    box.geometry.dispose();
    box.material.dispose();
  };
};
window.readyForNext = () => state?.actors.find(a => a.id === playerActorId)
  ?.gojo_technique?.cooldowns?.reversal_red === 0;
window.practiceRenderer = () => {
  const gl = renderer.getContext();
  const ext = gl.getExtension("WEBGL_debug_renderer_info");
  return gl.getParameter(ext ? ext.UNMASKED_RENDERER_WEBGL : gl.RENDERER);
};
