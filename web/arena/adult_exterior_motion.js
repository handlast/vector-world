// These are presentation-space steps. Wire yaw still belongs to the opponent /
// aiming system, even during a retreat. Never rotate the camera or the actor.
import {Quaternion, Vector3} from "three";
import {ExteriorGroundPlayback} from "./exterior_ground_playback.js";

const wrap = angle => Math.atan2(Math.sin(angle), Math.cos(angle));
const travelActions = new Set(["idle", "walk", "run", "sprint", "dash", "duel_stride", "duel_read"]);

export class ExteriorStride {
  path = new ExteriorGroundPlayback();
  phase = 0;
  flight = 0;
  weight = 0;
  turn = 0;
  age = 0;
  running = 0;

  apply(rig, actor, action, dt) {
    // Pose and visible body travel on the same clock, even at 240 Hz.
    const {x,z} = rig.root.position;
    this.flight = 0;
    const height = actor.body_height || 5.9 * (actor.scale || 1);
    const dx = x - this.x, dz = z - this.z;
    const distance = Math.hypot(dx, dz);
    this.x = x;
    this.z = z;
    this.age += dt;
    // A reset, blink or a hit must not turn a correction into a sprint.
    if (!Number.isFinite(distance) || distance > height * 1.5 || actor.id !== this.id
        || !travelActions.has(action) || actor.skill_windup || actor.skill_release
        || /^(?:hit|stun|launch|slam|combo|cast|chant|windup)/.test(actor.pose)
        || rig.basicMotion || actor.void_control?.active || actor.void_controlled
        || Math.abs(actor.vertical_speed || 0) > .5) {
      this.id = actor.id;
      this.weight = this.turn = this.running = this.age = this.speed = 0;
      return;
    }
    if (distance > .0001) {
      this.heading = Math.atan2(dx,dz);
      const velocity = distance / (Math.max(1/240,this.age) * height);
      this.speed += (velocity-this.speed) * (1-Math.exp(-28*this.age));
      // Lengthen the fastest stride rather than spinning through four full
      // cycles per second at the authored sprint speed.
      this.phase += Math.min(.95, distance / height * 3.6, this.age*16.5);
      this.age = 0;
    }
    // A frame repeated by WebSocket holds the planted boot rather than
    // advancing a loop. A brief backward shuffle keeps the guard forward;
    // after committing to flight the entire silhouette turns away.
    const moving = this.age < .105 && this.speed > .14;
    this.running = moving && this.speed > 1.65 ? this.running + dt : 0;
    this.weight += (Number(moving)-this.weight) * (1-Math.exp(-18*dt));
    if (this.weight < .005) { this.turn = 0; return; }
    const relative = wrap(this.heading - rig.root.rotation.y);
    const run = Math.min(1, Math.max(0, (this.running-.055)*7));
    const sprint = run*Math.min(1, Math.max(0,(this.speed-4)*.8));
    const sideStep = .42*Math.sin(relative);
    // Near the rear seam, commit to the same shoulder until the turn
    // completes. A +/-pi sign flip must not reverse the head or spine.
    let offset = wrap(relative-sideStep);
    if (Math.abs(offset)>2.8 && Math.abs(this.turn)>.1 && Math.sign(offset)!==Math.sign(this.turn)) {
      offset += Math.sign(this.turn)*2*Math.PI;
    }
    const turn = moving ? sideStep + run*offset : 0;
    this.turn += wrap(turn-this.turn)*(1-Math.exp(-13*dt));
    this.turn = wrap(this.turn);
    const glance = Math.sin(this.turn);
    const fwd = Math.cos(relative-this.turn), side = Math.sin(relative-this.turn);
    const swing = Math.sin(this.phase), rise = Math.cos(this.phase);
    const lead = rig.preset==="gojo_satoru" ? -1 : 1;
    const w = this.weight;
    // A sprint has a brief flight after toe-off. The landing phase still
    // plants exactly, and gameplay roots/eye height remain on the support.
    this.flight = .029 * sprint * w * Math.max(0, (Math.abs(swing)-.64)/.36);
    const mix = (a,b) => a+(b-a)*w;
    // Hip turn is kept separate from the root used by aim/hand effects.
    rig.hips.rotation.set(0,this.turn+.16*swing*w,.045*rise*w);
    rig.spine.rotation.set(mix(rig.spine.rotation.x,(.16+.30*run+.08*sprint)*fwd),
      mix(rig.spine.rotation.y,.13*lead-.36*swing-.25*glance),
      mix(rig.spine.rotation.z,-.24*side-.06*rise));
    rig.neck.rotation.set(-.29*run*fwd*w,.17*swing*w-.27*glance,.12*side*w);
    for (const sign of [-1,1]) {
      const thigh = sign<0 ? rig.leftHip : rig.rightHip;
      const knee = sign<0 ? rig.leftKnee : rig.rightKnee;
      const arm = sign<0 ? rig.leftShoulder : rig.rightShoulder;
      const elbow = sign<0 ? rig.leftElbow : rig.rightElbow;
      const beat = sign*swing;
      // Fold the heel early in recovery, drive the knee through and
      // extend the opposite leg at push-off. A walk retains low clearance.
      const recovery = Math.max(0,sign*rise-.18*beat*run);
      const bend = .24-.08*run + recovery*(.52+1.14*run+.13*sprint);
      thigh.rotation.set(mix(thigh.rotation.x,-.39*bend-(.43+.23*run+.025*sprint)*beat*fwd),0,
        mix(thigh.rotation.z,.35*beat*side+.04*sign));
      knee.rotation.x = mix(knee.rotation.x,bend);
      arm.rotation.set(mix(arm.rotation.x,-.46+.46*run+beat*(.33+.68*run)+.09*lead*sign),
        mix(arm.rotation.y,-.18*sign),mix(arm.rotation.z,sign*(.2+.12*run)-.18*side));
      elbow.rotation.x = mix(elbow.rotation.x,-1.03-.35*run+.26*beat);
    }
  }
}

const channels = {
  Hips:["hips"], Torso:["spine","chest"], Head:["neck"],
  UpperArm_L:["leftShoulder"], Forearm_L:["leftElbow"], Hand_L:["leftHand"],
  UpperArm_R:["rightShoulder"], Forearm_R:["rightElbow"], Hand_R:["rightHand"],
  Thigh_L:["leftHip"], Shin_L:["leftKnee"], Thigh_R:["rightHip"], Shin_R:["rightKnee"],
};

// Both visible adult skins use the same joint vocabulary, not the preview
// gallery's idle/cast loop. Retarget against each mesh's own bind rotations.
export function bindAdultExterior(rig,bones) {
  rig.rigBinding.resetCorePose();
  const mirror=bones.get("UpperArm_L").position.x*rig.leftShoulder.position.x<0;
  const stages=Object.entries(channels).map(([name,sources])=>{
    const bone = bones.get(name);
    const drivers=sources.map(key=>rig[mirror ? key.replace(/^(left|right)/,k=>k==="left"?"right":"left") : key]);
    return {bone,drivers,bind:bone.quaternion.clone(),neutral:drivers.map(d=>d.quaternion.clone().invert())};
  });
  const q=new Quaternion(), delta=new Quaternion(), ankle=new Vector3();
  const hip=bones.get("Hips"), rest=hip.position.y;
  const legs=["L","R"].map(s=>[bones.get("Thigh_"+s),bones.get("Shin_"+s),bones.get("Foot_"+s)]);
  return {mirror, update(actor) {
    for(const {bone,drivers,bind,neutral} of stages){
      q.identity();
      for(let i=0;i<drivers.length;i++)q.multiply(delta.copy(drivers[i].quaternion).multiply(neutral[i]));
      bone.quaternion.multiplyQuaternions(q,bind);
    }
    // Counter-rotate both boots, offset the pelvis by the stance leg's rise.
    // Do not transfer the hidden proxy's absolute dimensions or scan a mesh.
    const flying = /^(jump|airborne|launched|slammed|climb)$/.test(actor.pose);
    let plant=Infinity;
    for (const [thigh,shin,foot] of legs) {
      foot.quaternion.identity();
      if (flying) continue;
      foot.quaternion.copy(hip.quaternion).multiply(thigh.quaternion).multiply(shin.quaternion).invert();
      // Restore facing while keeping the soles horizontal.
      foot.quaternion.multiply(q.setFromAxisAngle(hip.up,rig.hips.rotation.y));
      const y=ankle.copy(foot.position).applyQuaternion(shin.quaternion)
        .add(shin.position).applyQuaternion(thigh.quaternion).add(thigh.position).applyQuaternion(hip.quaternion).y;
      plant=Math.min(plant,y-foot.position.y-shin.position.y-thigh.position.y);
    }
    const flight = actor.void_control?.active || actor.void_controlled ? 0 : (rig.stride?.flight ?? 0);
    hip.position.y = flying ? rest : rest-plant + 2*rest*flight;
  }};
}
