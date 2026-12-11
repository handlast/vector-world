import * as THREE from "three";

// A projected flame, not a model of a shaft, point, grip, bow, or fletching.
// +Z is the live projectile's heading; the long part peels backward.
const PROFILE = [[0,.01],[.08,.09],[.16,.24],[.24,.40],[.33,.55],[.43,.72],[.53,.91],[.64,1.08],[.73,1],[.82,.83],[.89,.63],[.95,.37],[1,.008]];
const VERT = `
  varying vec2 vUv;
  uniform float t;
  uniform float phase;
  void main() {
    vUv = uv;
    vec3 p=position;
    float u=uv.x, rear=pow(1.0-u,1.4);
    float edge=abs(uv.y*2.0-1.0);
    // Hot tongues crawl toward the front (+u); detached edges twist backward.
    float spine=u*13.0-t*27.0+phase*.54;
    float roll=u*13.0+t*20.0+phase;
    float shed=u*24.0+t*33.0+phase*1.7;
    float belly=sin(3.14159*u);
    float tongue=.30*sin(spine)+.16*sin(spine*1.86+1.2);
    p.xy *= 1.0 + belly*(.17+tongue)*(.42+.58*edge) + rear*.19*sin(shed)*edge;
    p.x += (.36*rear+.12*belly)*sin(roll)+.10*rear*sin(shed);
    p.y += (.30*rear+.13*belly)*cos(roll)+.13*rear*cos(shed);
    p.z += .18*rear*sin(shed+edge*2.1);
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
    float roll=sin(u*25.0+t*37.0+phase+vUv.y*3.0);
    float raw=sin(u*48.0+t*62.0-phase*1.6+roll*1.25+vUv.y*5.0);
    float front=sin(u*20.0-t*35.0+phase*.37+vUv.y*2.7);
    float crest=smoothstep(-.20,.76,roll*.60+raw*.40);
    float surge=smoothstep(-.50,.78,front);
    float width=.39+.41*crest+.10*surge;
    float tongue=1.0-smoothstep(width,1.0,edge);
    float life=smoothstep(0.0,.23,u)*(1.0-smoothstep(.96,1.0,u));
    float hot=exp(-edge*edge*7.3)*smoothstep(.14,.83,u)*(.62+.38*surge);
    vec3 cherry=vec3(.95,.025,.004), ember=vec3(1.0,.19,.018);
    vec3 gold=vec3(1.0,.62,.11), white=vec3(1.0,.97,.75);
    vec3 col=mix(cherry,ember,.30+.66*crest);
    col=mix(col,gold,hot*(.58+.42*crest));
    col=mix(col,white,core*hot*(.77+.23*crest));
    float energy=core>.5 ? (.66 + .26*hot + .08*surge) : (.43 + .52*crest);
    gl_FragColor=vec4(col,tongue*life*energy*opacity);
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

export function makeFurnacePlume(radius=1,{embers=true}={}) {
  const group=new THREE.Group();
  group.name="furnace-flame-plume";
  group.userData.radius=Number.isFinite(radius) ? THREE.MathUtils.clamp(radius,.015,8) : 1;
  for (let i=0;i<3;i++) {
    group.add(ribbon(i*Math.PI/3,i*1.9,0));
    group.add(ribbon(i*Math.PI/3+.5,i*1.9+.5,1));
  }
  if (!embers) { updateFurnacePlume(group,0); return group; }
  const PCOUNT = 24;
  const pPos = new Float32Array(PCOUNT * 3);
  const pCol = new Float32Array(PCOUNT * 3);
  const seeds = [];
  const cHot = new THREE.Color(0xff7722), cDark = new THREE.Color(0xb81a08);
  for (let i = 0; i < PCOUNT; i++) {
    seeds.push({ phase: (i * 0.173) % 1, z: -3.2 + (i / PCOUNT) * 3.8, xOff: Math.sin(i * 2.4) * 0.45, swirl: i * 1.9 });
    const c = i % 3 === 0 ? cDark : cHot;
    pCol[i * 3] = c.r; pCol[i * 3 + 1] = c.g; pCol[i * 3 + 2] = c.b;
  }
  const pGeo = new THREE.BufferGeometry();
  pGeo.setAttribute("position", new THREE.BufferAttribute(pPos, 3));
  pGeo.setAttribute("color", new THREE.BufferAttribute(pCol, 3));
  const flamePts = new THREE.Points(pGeo, new THREE.PointsMaterial({
    size: 0.14, vertexColors: true, transparent: true, opacity: 0.85,
    blending: THREE.AdditiveBlending, depthWrite: false,
  }));
  flamePts.userData.seeds = seeds;
  group.add(flamePts);
  group.userData.flamePts = flamePts;
  updateFurnacePlume(group,0);
  return group;
}

export function updateFurnacePlume(group,timeS,{opacity=1,charge=1}={}) {
  const r=group.userData.radius;
  const p=THREE.MathUtils.clamp(charge,0,1);
  group.scale.set(.58*r*(.44+.56*p), .58*r*(.44+.56*p), 1.06*r*(.34+.66*p));
  for (const mesh of group.children) {
    if (!mesh.isMesh || !mesh.material?.uniforms?.core) continue;
    const u=mesh.material.uniforms;
    u.t.value=timeS;
    u.opacity.value=THREE.MathUtils.clamp(opacity,0,1)*(u.core.value ? 1 : .77);
  }
  const fPts = group.userData.flamePts;
  if (fPts && fPts.userData.seeds) {
    const arr = fPts.geometry.attributes.position.array;
    const seeds = fPts.userData.seeds;
    for (let i = 0; i < seeds.length; i++) {
      const s = seeds[i];
      const prog = (s.phase + timeS * 1.8) % 1;
      arr[i * 3] = s.xOff + Math.sin(timeS * 8.0 + s.swirl + prog * 5.0) * 0.28 * (0.4 + prog);
      arr[i * 3 + 1] = prog * .84 - 0.15;
      arr[i * 3 + 2] = .55 + s.z*.25 - prog*3.6;
    }
    fPts.geometry.attributes.position.needsUpdate = true;
    fPts.material.opacity = THREE.MathUtils.clamp(opacity, 0, 1) * 0.58;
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


// Preview follows two hand anchors, then disappears on real release.
// Flight is a separate, authoritative plume: this never launches a projectile.
const DRAW_AXIS = new THREE.Vector3(0,0,1);
export function makeDrawnFurnace(){
  const g=makeFurnacePlume(1,{embers:false});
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
