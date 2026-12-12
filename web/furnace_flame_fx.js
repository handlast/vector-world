import * as THREE from "three";

// A projected flame, not a model of a shaft, point, grip, bow, or fletching.
// +Z is the live projectile's heading; the long part peels backward.
const PROFILE = [[0, .015], [.12, .11], [.26, .23], [.43, .48], [.58, .73], [.70, 1], [.82, .77], [.94, .33], [1, .008]];
const VERT = `
  varying vec2 vUv;
  uniform float t;
  uniform float phase;
  void main() {
    vUv = uv;
    vec3 p=position;
    float rear = pow(1.0 - uv.x, 1.8);
    p.x += .115 * sin(uv.x * 14.0 + t * 27.0 + phase) * rear;
    p.y += .10 * sin(uv.x * 11.0 + t * 19.0 + phase) * rear;
    gl_Position=projectionMatrix * modelViewMatrix * vec4(p, 1.0);
  }
`;
const FRAG = `
  varying vec2 vUv;
  uniform float t;
  uniform float phase;
  uniform float opacity;
  uniform float core;
  void main() {
    float u=vUv.x, edge=abs(vUv.y-.5)*2.0;
    float current = sin(u*18.0 + t*32.0 + phase + 2.0*vUv.y) * .15;
    float a = (1.0-smoothstep(.44+current,1.0,edge)) * smoothstep(0.0,.20,u) * (1.0-smoothstep(.96,1.0,u));
    vec3 red=vec3(1.0,.06,.012), orange=vec3(1.0,.37,.04);
    vec3 pale=vec3(1.0,.90,.56);
    vec3 col=mix(red,orange,smoothstep(0.15,.88,u));
    col=mix(col,pale,(1.0-edge)*core*(.55+.45*u));
    gl_FragColor=vec4(col, a*opacity*(.83+current));
  }
`;

function ribbon(angle, phase, core) {
  const positions=[], uv=[], indices=[];
  for (let i=0; i<PROFILE.length; ++i) {
    const [u,width]=PROFILE[i];
    // Bow the ribbon's centre toward the viewer. Three flat, intersecting
    // planes vanish edge-on when the POV looks straight down its own shot.
    const turn=angle + .58*(1-u) + .16*Math.sin(phase+u*4.5);
    const thickness=width*(core ? .34 : 1);
    for (const side of [-1,0,1]) {
      const l=thickness*side, belly=(1-Math.abs(side))*.51*thickness;
      positions.push(Math.cos(turn)*l-Math.sin(turn)*belly,Math.sin(turn)*l+Math.cos(turn)*belly,-3.8+4.5*u);
      uv.push(u,(side+1)/2);
    }
    if (i) {
      const k=(i-1)*3;
      indices.push(k,k+1,k+3,k+3,k+1,k+4,k+1,k+2,k+4,k+4,k+2,k+5);
    }
  }
  const geo=new THREE.BufferGeometry();
  geo.setAttribute("position",new THREE.Float32BufferAttribute(positions,3));
  geo.setAttribute("uv",new THREE.Float32BufferAttribute(uv,2));
  geo.setIndex(indices);
  const material=new THREE.ShaderMaterial({
    vertexShader:VERT, fragmentShader:FRAG,
    uniforms:{t:{value:0},phase:{value:phase},core:{value:core},opacity:{value:core ? 1 : .74}},
    side:THREE.DoubleSide, transparent:true, depthWrite:false,
    blending:core ? THREE.AdditiveBlending : THREE.NormalBlending,
    toneMapped:false,
  });
  const mesh=new THREE.Mesh(geo,material);
  mesh.renderOrder=core ? 7 : 6;
  return mesh;
}

export function makeFurnacePlume(radius=1) {
  const group=new THREE.Group();
  group.name="furnace-flame-plume";
  group.userData.radius=Number.isFinite(radius) ? THREE.MathUtils.clamp(radius,.015,8) : 1;
  for (let i=0;i<3;i++) {
    group.add(ribbon(i*Math.PI/3,i*1.9,0));
    group.add(ribbon(i*Math.PI/3+.5,i*1.9+.5,1));
  }
  updateFurnacePlume(group,0);
  return group;
}

export function updateFurnacePlume(group,timeS,{opacity=1,charge=1}={}) {
  const r=group.userData.radius;
  const p=THREE.MathUtils.clamp(charge,0,1);
  group.scale.set(.40*r*(.44+.56*p), .40*r*(.44+.56*p), 1.06*r*(.34+.66*p));
  for (const mesh of group.children) {
    if (!mesh.isMesh || !mesh.material?.uniforms?.core) continue;
    const u=mesh.material.uniforms;
    u.t.value=timeS;
    u.opacity.value=THREE.MathUtils.clamp(opacity,0,1)*(u.core.value ? 1 : .77);
  }
}

// The charging ember has no launch direction. Three curled, unequal tongues
// lift from a round white-hot base between the palms; this object is never
// carried forward. The flight mesh above starts only on a live projectile.
export function makeFurnaceEmber(radius) {
  const g=new THREE.Group(); g.name="furnace-palm-ember";g.userData.radius=radius;
  const colors=[0xff5a0a,0xffac1e,0xffe5a0];
  for(let i=0;i<3;i++){
    const pos=[],ix=[],phase=i*2.1;
    const rings=10,sides=7;
    for(let k=0;k<=rings;k++){
      const u=k/rings;
      const w=(.04+Math.sin(Math.PI*u)**.72)*(.49-.25*u)*(1-i*.17);
      const l=.16+i*.11, y=-.30+u*(1.35-i*.20);
      const x=l*Math.cos(phase)*(1-u)+u*u*.26*Math.sin(u*5+phase);
      const z=l*Math.sin(phase)*(1-u)+u*u*.19*Math.cos(phase+u*4);
      for(let j=0;j<sides;j++){
        const a=j*2*Math.PI/sides;pos.push(x+w*Math.cos(a),y,z+w*.78*Math.sin(a));
        if(k){const n=(j+1)%sides,cur=k*sides,prev=cur-sides;ix.push(prev+j,cur+j,prev+n,prev+n,cur+j,cur+n);}
      }
    }
    const geo=new THREE.BufferGeometry().setAttribute("position",new THREE.Float32BufferAttribute(pos,3));
    geo.setIndex(ix);
    const mat=new THREE.MeshBasicMaterial({color:colors[i],toneMapped:false,side:THREE.DoubleSide,transparent:true,opacity:.86,depthWrite:false});
    const m=new THREE.Mesh(geo,mat);m.renderOrder=i+7;m.userData.phase=phase;
    m.position.z=i*.12;m.position.x=(i-1)*.105;
    g.add(m);
  }
  updateFurnaceEmber(g,0);
  return g;
}
export function updateFurnaceEmber(g,timeS,{opacity=1,charge=1}={}){
  const load=THREE.MathUtils.clamp(charge,0,1),s=g.userData.radius*(.5+.5*load);
  g.scale.setScalar(s);
  for(const m of g.children){
    const p=m.userData.phase;
    m.rotation.z=.20*Math.sin(timeS*7+p);
    m.rotation.y=.40*Math.cos(timeS*5+p);
    m.scale.y=.92+.13*Math.sin(timeS*12+p);
    m.material.opacity=opacity*(.82+.14*Math.sin(timeS*9+p));
  }
}

const DRAW_AXIS = new THREE.Vector3(0,0,1);
export function makeDrawnFurnace(){
  const g=makeFurnacePlume(1);
  g.name="drawn-furnace-fire";
  g.userData.drawDirection=new THREE.Vector3();
  return g;
}
export function placeDrawnFurnace(group,pull,guide,time,draw,width){
  const span=group.userData.drawDirection.subVectors(guide,pull);
  const length=span.length();
  group.visible=length>.012;
  if (!group.visible) return;
  updateFurnacePlume(group,time,{charge:.45+.55*draw,opacity:.72+.28*draw});
  group.position.copy(pull).lerp(guide,.83);
  group.quaternion.setFromUnitVectors(DRAW_AXIS,span.normalize());
  group.scale.set(width*(.49+.51*draw),width*(.49+.51*draw),length*.226);
}
