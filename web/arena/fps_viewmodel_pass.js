import * as THREE from "three";

// First-person hands are an overlay, not another object standing in the street.
// Walls and actors occlude one another in the world pass, not the player's rig.
export class FpsViewmodelPass {
  constructor(worldCamera, root) {
    this.worldCamera = worldCamera;
    this.root = root;
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(worldCamera.fov, worldCamera.aspect, .025, 5);
    this.scene.add(this.camera, new THREE.HemisphereLight(0xe1eaff, 0x8a6864, 1.25));
    const fill = new THREE.DirectionalLight(0xffede2, 1.65);
    fill.position.set(-1.6, 2, 1);
    this.scene.add(fill);
  }

  select(playerControlled) {
    const parent = playerControlled ? this.camera : this.worldCamera;
    if (this.root.parent !== parent) parent.add(this.root);
  }

  render(renderer) {
    if (this.root.parent !== this.camera || !this.root.visible) return;
    const { fov, aspect } = this.worldCamera;
    if (fov !== this.camera.fov || aspect !== this.camera.aspect) {
      this.camera.fov = fov;
      this.camera.aspect = aspect;
      this.camera.updateProjectionMatrix();
    }
    const autoClear = renderer.autoClear;
    renderer.autoClear = false;
    try {
      renderer.clearDepth();
      renderer.render(this.scene, this.camera);
    } finally {
      renderer.autoClear = autoClear;
    }
  }
}
