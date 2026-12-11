import * as THREE from "three";

// Recolor the actual torso triangles in bind space. The rigid skinned mesh
// moves both the cloth and its cuts together; there is no free-facing decal.
export function bindVoxelCleaveSurface(model, torso, part = torso?.name ?? "Torso") {
  const mesh = model.getObjectByName(part+"_voxel");
  if (!torso || !mesh?.isSkinnedMesh || !mesh.material || Array.isArray(mesh.material)) return null;
  mesh.geometry.computeBoundingBox();
  const { boundingBox } = mesh.geometry;
  if (!boundingBox || boundingBox.isEmpty()) return null;

  const bindCenter = boundingBox.getCenter(new THREE.Vector3());
  const inverseHalf = new THREE.Vector3(
      2 / Math.max(.01, boundingBox.max.x - boundingBox.min.x),
      2 / Math.max(.01, boundingBox.max.y - boundingBox.min.y),
      2 / Math.max(.01, boundingBox.max.z - boundingBox.min.z),
    );
  const uniforms = {
    uCleaveCenter: { value: bindCenter },
    uCleaveInverseHalf: { value: inverseHalf },
    uCleaveFace: { value: new THREE.Vector2(0, 1) },
    uCleaveMark: { value: new THREE.Vector4() }, // time, roll, ink, glint
    uCleaveReverse: { value: 0 },
    uCleaveAnchor: { value: new THREE.Vector3() },
    uCleaveNormal: { value: new THREE.Vector3(0,0,1) },
    uCleaveTyped: { value: 0 },
    uSlashTraceStyle: { value: 0 },
    uSlashTraceScale: { value: 1.84 },
  };
  const material = mesh.material.clone(); // The source palette is shared by the whole actor.
  mesh.material = material;
  material.customProgramCacheKey = () => "voxel-cleave-skin-v2";
  material.onBeforeCompile = shader => {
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
    // 解 : one decisive, longer straight stroke for this confirmed contact.
    // The wide charge lattice still has a separate scene-space visual.
    cleaveStroke(p,vec2(-.97,-.32),vec2(.94,.29),.096,.0,1.0,mark);
  } else {
    cleaveStroke(p,vec2(-.9,-.28),vec2(.87,.37),.079,.000,1.,mark);
    cleaveStroke(p,vec2(-.77,-.55),vec2(.68,.045),.057,.006,.76,mark);
    cleaveStroke(p,vec2(-.44,-.50),vec2(.72,.18),.032,.011,.68,mark);
    cleaveStroke(p,vec2(-.56,.26),vec2(.09,-.28),.026,.009,.43,mark);
    cleaveStroke(p,vec2(-.08,.40),vec2(.48,-.22),.025,.013,.47,mark);
    cleaveStroke(p,vec2(-.35,.41),vec2(-.04,.15),.018,.014,.32,mark);
    if(uCleaveTyped>.5 && uSlashTraceScale<1.3){
      // A full ordinary Cleave reads as a wider cluster, with shorter
      // crossing cuts breaking up the three primary diagonal strokes.
      cleaveStroke(p,vec2(-.70,.54),vec2(-.15,-.24),.027,.017,.36,mark);
      cleaveStroke(p,vec2(.21,.58),vec2(.55,.03),.025,.019,.42,mark);
      cleaveStroke(p,vec2(-.16,-.61),vec2(.57,-.29),.031,.015,.53,mark);
    }
  }
  // Blood stays in the actual cuts; no spray or detached card.
  vec3 blood=mix(vec3(.081,.012,.016),vec3(.40,.040,.049),mark.x*.73);
  gl_FragColor.rgb=mix(gl_FragColor.rgb,uCleaveTyped>.5?blood:vec3(.005,.002,.006),mark.x*uCleaveMark.z*nearSide);
  gl_FragColor.rgb+=vec3(2.5,1.72,1.04)*mark.y*uCleaveMark.w*nearSide;
}`);
  };

  let savedEvent = null, paintedSeq = -1;
  const direction = new THREE.Vector3(), view = new THREE.Vector3(), inverse = new THREE.Quaternion();
  const center = new THREE.Vector3();
  return {
    clear() {
      paintedSeq = -1;
      uniforms.uCleaveMark.value.set(0, 0, 0, 0);
    },
    paint(event, roll, age, ink, flash, camera) {
      const typed=Array.isArray(event.bodyUV)&&Array.isArray(event.bodyNormal);
      uniforms.uCleaveTyped.value=typed?1:0;
      uniforms.uSlashTraceStyle.value=event.skill==="dismantle"?1:0;
      uniforms.uSlashTraceScale.value=event.skill==="dismantle"?1.22:
        event.kind==="spiderweb_actor_contact"?2.14:(part==="Torso"||part==="Hips"?1.05:1.3);
      if(typed){
        uniforms.uCleaveAnchor.value.set(...event.bodyUV).multiplyScalar(2).subScalar(1);
        uniforms.uCleaveNormal.value.set(...event.bodyNormal);
      }
      if (event.seq < paintedSeq) return true; // Newest hit owns the one visible mark.
      paintedSeq = event.seq;
      if (!typed && savedEvent !== event) {
        savedEvent = event;
        torso.getWorldQuaternion(inverse).invert();
        torso.getWorldPosition(center);
        direction.set(...event.direction).multiplyScalar(-1).applyQuaternion(inverse);
        direction.y=0;
        view.copy(camera.position).sub(center).applyQuaternion(inverse);
        view.y=0;
        if (direction.lengthSq()<.0025) direction.copy(view);
        direction.normalize();
        // Use the same facing projection for the entire mark, not one
        // that turns or slides when the player moves the camera afterward.
        view.normalize();
        if (direction.dot(view)>-.30) direction.addScaledVector(view,.87).normalize();
        if (direction.lengthSq()<.0025) direction.set(0,0,1);
        uniforms.uCleaveFace.value.set(direction.x,direction.z);
      }
      uniforms.uCleaveReverse.value = event.seq % 2;
      uniforms.uCleaveMark.value.set(age,roll,ink,flash);
      return true;
    },
  };
}
