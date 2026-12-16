import * as THREE from "three";

// A single double-sided draw, not a particle system. Neighbouring triangular
// panes share the same jittered corners until the fracture front reaches them.
function tessellate() {
  const sphere = new THREE.IcosahedronGeometry(1, 3);
  const p = sphere.getAttribute("position");
  const centre = new Float32Array(p.count * 3);
  const bary = new Float32Array(p.count * 3);
  const corner = new THREE.Vector3(), midpoint = new THREE.Vector3();
  for (let i = 0; i < p.count; i += 3) {
    midpoint.set(0, 0, 0);
    for (let j = 0; j < 3; j++) {
      const {x, y, z} = corner.fromBufferAttribute(p, i+j);
      corner.set(x + .058*Math.sin(27*y + 19*z), y + .058*Math.sin(23*z + 12*x),
                 z + .058*Math.sin(21*x + 15*y)).normalize();
      midpoint.add(corner);
      p.setXYZ(i+j, corner.x, corner.y, corner.z);
      bary[3*(i+j)+j] = 1;
    }
    midpoint.multiplyScalar(1/3);
    for (let j = 0; j < 3; j++) midpoint.toArray(centre, 3*(i+j));
  }
  const positions = p.array;
  sphere.dispose();
  return {positions, centre, bary};
}

let template;
export function fracturedShell() {
  template ??= tessellate();
  const geometry = new THREE.BufferGeometry();
  for (const [name, array] of [["position", template.positions], ["mid", template.centre], ["bary", template.bary]]) {
    geometry.setAttribute(name, new THREE.BufferAttribute(array, 3));
  }
  const material = new THREE.ShaderMaterial({
    side: THREE.DoubleSide, transparent: true, depthWrite: false, toneMapped: false,
    uniforms: {progress: {value: 0}, origin: {value: new THREE.Vector3(0, 1, 0)}},
    vertexShader: `
      attribute vec3 mid,bary;
      uniform float progress;
      uniform vec3 origin;
      varying vec3 edge;
      varying float part,seed;
      void main() {
        vec3 n=normalize(mid);
        seed=fract(sin(dot(mid,vec3(27.63,13.19,53.42)))*918.73);
        float front=.13*distance(n,origin)+.038*seed;
        part=clamp((progress-front)/.69,0.,1.);
        float t=smoothstep(.05,.92,part);
        vec3 axis=normalize(cross(n,abs(n.y)>.92 ? vec3(1.,0.,0.) : vec3(0.,1.,0.)));
        float angle=(.4+seed*4.4)*t;
        vec3 r=position-mid;
        vec3 turned=r*cos(angle)+cross(axis,r)*sin(angle)+axis*dot(axis,r)*(1.-cos(angle));
        vec3 p=mid+n*(.02+.34*seed)*t + turned*(1.-smoothstep(.04,.93,part));
        p.y+=.08*t-.60*t*t;
        edge=bary;
        gl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.);
      }`,
    fragmentShader: `
      varying vec3 edge;
      varying float part,seed;
      void main() {
        float d=min(edge.x,min(edge.y,edge.z));
        float rim=1.-smoothstep(.012,.03+fwidth(d),d);
        float crack=smoothstep(0.,.05,part);
        float pulse=crack*(1.-smoothstep(.18,.56,part));
        vec3 face=mix(vec3(.012,.025,.08),vec3(.09,.21,.43),seed)+vec3(.07,.25,.42)*pulse;
        vec3 col=mix(face,vec3(.53,.94,1.),rim*crack);
        float opacity=(.20+.20*seed+.15*pulse+.7*rim*crack)*(1.-smoothstep(.48,.90,part));
        gl_FragColor=vec4(col,min(.98,opacity));
        #include <colorspace_fragment>
      }`,
  });
  material.forceSinglePass = true;
  const mesh = new THREE.Mesh(geometry,material);
  mesh.name = "fracturing-closed-domain";
  mesh.renderOrder = 4;
  mesh.frustumCulled = false;
  return mesh;
}

export function placeFracture(mesh, radius, centre, event) {
  mesh.scale.setScalar(radius);
  // Caster failure has no contact on the shell. Unzip from above instead
  // of treating the domain's centre as a point on the wall.
  const origin = mesh.material.uniforms.origin.value;
  if (Array.isArray(event.point) && event.point.length === 3 && event.point.every(Number.isFinite)) {
    const relative = new THREE.Vector3().fromArray(event.point).sub(centre);
    if (Math.abs(relative.length()-radius) < .02) origin.copy(relative).normalize();
  }
}
