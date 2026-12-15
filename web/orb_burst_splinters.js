import * as THREE from "three";

// Tapered splinters on a Fibonacci sphere, submitted in one draw.
export function makeBurstSplinters(kind) {
  const count = 42;
  const palette = kind === "red" ? [0xff0829, 0xff9481, 0xff294d, 0xffefd8]
                                : [0x0f49ff, 0xb9fcff, 0x1dadff, 0xebfcff];
  const mesh = new THREE.InstancedMesh(new THREE.OctahedronGeometry(1),
    new THREE.MeshBasicMaterial({ transparent: true, depthWrite: false, toneMapped: false }), count);
  const axis = new THREE.Vector3(0, 0, 1), dir = new THREE.Vector3();
  const transform = new THREE.Object3D(), tint = new THREE.Color();
  for (let i = 0; i < count; ++i) {
    const y = (2 * i + 1) / count - 1, r = Math.sqrt(1 - y*y), a = 2.399963*i;
    dir.set(Math.sin(a)*r, y, Math.cos(a)*r);
    const length = .08 + .21*Math.sin(a*1.55)**2;
    transform.position.copy(dir).multiplyScalar(.72 + .28*Math.cos(a*4.1)**2 - length);
    transform.quaternion.setFromUnitVectors(axis, dir);
    transform.scale.set(.026, .012, length);
    transform.updateMatrix();
    mesh.setMatrixAt(i, transform.matrix);
    mesh.setColorAt(i, tint.setHex(palette[i%4]));
  }
  mesh.name = `${kind}-snap-splinters`;
  return mesh;
}
