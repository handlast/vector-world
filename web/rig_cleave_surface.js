import * as THREE from "three";

// Binds the exact body-part blood-slash shader directly onto AnimeCombatRig's
// real articulated part meshes (without replacing the character skeleton or
// normal attacks). Each part clones its material so left/right limbs stay independent.
function primaryMeshOf(group) {
  if (!group) return null;
  for (const child of group.children ?? []) {
    if (child?.isMesh && child.material && !Array.isArray(child.material) && child.material.side !== THREE.BackSide) {
      return child;
    }
    if (child?.isGroup) {
      const nested = child.children?.find(
        (c) => c?.isMesh && c.material && !Array.isArray(c.material) && c.material.side !== THREE.BackSide,
      );
      if (nested) return nested;
    }
  }
  return null;
}

export function bindRigPartCleaveSurface(group, part = "Torso") {
  const mesh = primaryMeshOf(group);
  if (!mesh) return null;
  mesh.geometry.computeBoundingBox();
  const { boundingBox } = mesh.geometry;
  if (!boundingBox || boundingBox.isEmpty()) return null;

  const bindCenter = boundingBox.getCenter(new THREE.Vector3());
  const inverseHalf = new THREE.Vector3(
    2 / Math.max(0.01, boundingBox.max.x - boundingBox.min.x),
    2 / Math.max(0.01, boundingBox.max.y - boundingBox.min.y),
    2 / Math.max(0.01, boundingBox.max.z - boundingBox.min.z),
  );
  const uniforms = {
    uCleaveCenter: { value: bindCenter },
    uCleaveInverseHalf: { value: inverseHalf },
    uCleaveFace: { value: new THREE.Vector2(0, 1) },
    uCleaveMark: { value: new THREE.Vector4() }, // time, roll, ink, glint
    uCleaveReverse: { value: 0 },
    uCleaveAnchor: { value: new THREE.Vector3() },
    uCleaveNormal: { value: new THREE.Vector3(0, 0, 1) },
    uCleaveTyped: { value: 0 },
    uSlashTraceStyle: { value: 0 },
    uSlashTraceScale: { value: 1.84 },
  };
  const material = mesh.material.clone();
  mesh.material = material;
  material.customProgramCacheKey = () => `rig-cleave-skin-v2-${part}`;
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms);
    shader.vertexShader = `
uniform vec3 uCleaveCenter,uCleaveInverseHalf;
varying vec3 vCleaveBody;
` + shader.vertexShader.replace("#include <begin_vertex>", `#include <begin_vertex>
vCleaveBody=(position-uCleaveCenter)*uCleaveInverseHalf;`);
    shader.fragmentShader = `
uniform vec2 uCleaveFace;
uniform vec4 uCleaveMark;
uniform float uCleaveReverse,uCleaveTyped,uSlashTraceStyle,uSlashTraceScale;
uniform vec3 uCleaveAnchor,uCleaveNormal;
varying vec3 vCleaveBody;
void cleaveStroke(vec2 p,vec2 a,vec2 b,float w,float delay,float light,inout vec2 mark){
  vec2 segment=b-a;
  float t=clamp(dot(p-a,segment)/dot(segment,segment),0.,1.);
  float distanceToEdge=length(p-mix(a,b,t));
  float aa=clamp(fwidth(distanceToEdge),.003,.037);
  float tail=sin(t*3.14159265);
  float f=mix(t,1.-t,uCleaveReverse);
  float sweep=(uCleaveMark.x+.016-delay)/.063;
  float revealed=smoothstep(f-.10,f+.05,sweep);
  float glint=(1.-smoothstep(.09,.36,abs(sweep-f)))*(1.-smoothstep(1.01,1.15,sweep));
  float cut=1.-smoothstep(-aa,aa,distanceToEdge-w*max(.17,tail));
  float edge=1.-smoothstep(-aa,aa,distanceToEdge-w*.77*max(.21,tail));
  mark=max(mark,vec2(cut*revealed,edge*glint*light));
}
` + shader.fragmentShader.replace("#include <opaque_fragment>", `#include <opaque_fragment>
if (uCleaveMark.z > .001) {
  vec2 face=uCleaveFace;
  float nearSide=smoothstep(-.05,.40,dot(vCleaveBody.xz,face));
  vec2 p=vec2(dot(vCleaveBody.xz,vec2(face.y,-face.x)),(vCleaveBody.y-.10)*.95);
  if(uCleaveTyped>.5){
    vec3 rel=vCleaveBody-uCleaveAnchor;
    vec3 n=uCleaveNormal;
    nearSide=smoothstep(.14,.71,dot(vCleaveBody,n));
    p=abs(n.y)>.5 ? vec2(rel.x,rel.z) : vec2(dot(rel.xz,vec2(n.z,-n.x)),rel.y);
    p*=uSlashTraceScale;
  }
  float roll=uCleaveMark.y;
  p=mat2(cos(roll),-sin(roll),sin(roll),cos(roll))*p;
  vec2 mark=vec2(0.);
  if(uSlashTraceStyle>.5){
    cleaveStroke(p,vec2(-.97,-.32),vec2(.94,.29),.096,.0,1.0,mark);
  } else {
    cleaveStroke(p,vec2(-.9,-.28),vec2(.87,.37),.079,.000,1.,mark);
    cleaveStroke(p,vec2(-.77,-.55),vec2(.68,.045),.057,.006,.76,mark);
    cleaveStroke(p,vec2(-.44,-.50),vec2(.72,.18),.032,.011,.68,mark);
    cleaveStroke(p,vec2(-.56,.26),vec2(.09,-.28),.026,.009,.43,mark);
    cleaveStroke(p,vec2(-.08,.40),vec2(.48,-.22),.025,.013,.47,mark);
    cleaveStroke(p,vec2(-.35,.41),vec2(-.04,.15),.018,.014,.32,mark);
    if(uCleaveTyped>.5 && uSlashTraceScale<1.3){
      cleaveStroke(p,vec2(-.70,.54),vec2(-.15,-.24),.027,.017,.36,mark);
      cleaveStroke(p,vec2(.21,.58),vec2(.55,.03),.025,.019,.42,mark);
      cleaveStroke(p,vec2(-.16,-.61),vec2(.57,-.29),.031,.015,.53,mark);
    }
  }
  vec3 blood=mix(vec3(.081,.012,.016),vec3(.40,.040,.049),mark.x*.73);
  gl_FragColor.rgb=mix(gl_FragColor.rgb,uCleaveTyped>.5?blood:vec3(.005,.002,.006),mark.x*uCleaveMark.z*nearSide);
  gl_FragColor.rgb+=vec3(2.5,1.72,1.04)*mark.y*uCleaveMark.w*nearSide;
}`);
  };

  let savedEvent = null;
  let paintedSeq = -1;
  const direction = new THREE.Vector3();
  const view = new THREE.Vector3();
  const inverse = new THREE.Quaternion();
  const center = new THREE.Vector3();
  return {
    part,
    mesh,
    uniforms,
    clear() {
      paintedSeq = -1;
      uniforms.uCleaveMark.value.set(0, 0, 0, 0);
    },
    paint(event, roll, age, ink, flash, camera) {
      const typed = Array.isArray(event.bodyUV) && Array.isArray(event.bodyNormal);
      uniforms.uCleaveTyped.value = typed ? 1 : 0;
      uniforms.uSlashTraceStyle.value = event.skill === "dismantle" ? 1 : 0;
      uniforms.uSlashTraceScale.value = event.skill === "dismantle"
        ? 1.22
        : event.kind === "spiderweb_actor_contact"
          ? 2.14
          : (part === "Torso" || part === "Hips" ? 1.05 : 1.3);
      if (typed) {
        uniforms.uCleaveAnchor.value.set(...event.bodyUV).multiplyScalar(2).subScalar(1);
        uniforms.uCleaveNormal.value.set(...event.bodyNormal);
      }
      if (event.seq < paintedSeq) return true;
      paintedSeq = event.seq;
      if (!typed && savedEvent !== event && camera) {
        savedEvent = event;
        group.getWorldQuaternion(inverse).invert();
        group.getWorldPosition(center);
        direction.set(...event.direction).multiplyScalar(-1).applyQuaternion(inverse);
        direction.y = 0;
        view.copy(camera.position).sub(center).applyQuaternion(inverse);
        view.y = 0;
        if (direction.lengthSq() < 0.0025) direction.copy(view);
        direction.normalize();
        view.normalize();
        if (direction.dot(view) > -0.30) direction.addScaledVector(view, 0.87).normalize();
        if (direction.lengthSq() < 0.0025) direction.set(0, 0, 1);
        uniforms.uCleaveFace.value.set(direction.x, direction.z);
      }
      uniforms.uCleaveReverse.value = event.seq % 2;
      uniforms.uCleaveMark.value.set(age, roll, ink, flash);
      return true;
    },
  };
}

export function bindRigCleaveParts(rig) {
  const partMap = {
    Torso: rig.chest,
    Hips: rig.hips,
    Head: rig.head,
    UpperArm_L: rig.leftShoulder,
    UpperArm_R: rig.rightShoulder,
    Forearm_L: rig.leftElbow,
    Forearm_R: rig.rightElbow,
    Hand_L: rig.leftHand ?? rig.leftElbow,
    Hand_R: rig.rightHand ?? rig.rightElbow,
    Thigh_L: rig.leftHip,
    Thigh_R: rig.rightHip,
    Shin_L: rig.leftKnee,
    Shin_R: rig.rightKnee,
    Foot_L: rig.leftFoot ?? rig.leftKnee,
    Foot_R: rig.rightFoot ?? rig.rightKnee,
  };
  const bound = new Map();
  const byGroup = new Map();
  for (const [part, group] of Object.entries(partMap)) {
    if (!group) continue;
    if (byGroup.has(group)) {
      bound.set(part, byGroup.get(group));
      continue;
    }
    const surface = bindRigPartCleaveSurface(group, part);
    if (surface) {
      bound.set(part, surface);
      byGroup.set(group, surface);
    }
  }
  return {
    parts: bound,
    clear() {
      for (const surface of byGroup.values()) surface.clear();
    },
    paint(event, roll, age, ink, flash, camera) {
      const key = event?.bodyPart && bound.has(event.bodyPart) ? event.bodyPart : "Torso";
      const surface = bound.get(key);
      if (!surface) return false;
      return surface.paint(event, roll, age, ink, flash, camera);
    },
  };
}
