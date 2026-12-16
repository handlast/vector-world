import { bindSummonPerformance } from "./arena/combat_performance.js";

// The approved voxel skins already have volume. Their gallery clips have no
// walking cycle, and the gallery halo spins independently of adaptation.
// Drive only the existing joints; never turn the mesh to face the camera.
export function bindSummonCombatMotion({bones:b, mesh, update, root}, rig) {
  const guardian = Boolean(b.AdaptationWheel);
  const perform = bindSummonPerformance(b, guardian);
  const h = root.userData.height, restY = b.Hips.position.y;
  const ankle = b.Hips.position.clone();
  const limbs = ["L", "R"].map(side => ({
    sign: side === "L" ? 1 : -1,
    thigh: b["Thigh_"+side], shin: b["Shin_"+side], foot: b["Foot_"+side],
    upper: b["UpperArm_"+side], fore: b["Forearm_"+side],
  }));

  // Soft cool bounce on the unlit faces, with directional separation under
  // the jaw and limbs. Keep the scene lights, depth writes and original AO.
  // The ordinary rig's wheel marker is hidden under the voxel skin. Light
  // the actual wheel vertices and one leading spoke in the same draw call.
  const wheelLight = {value:0};
  if (guardian) mesh.material.customProgramCacheKey = () => "summon-wheel-v1";
  mesh.material.onBeforeCompile = shader => {
    if (guardian) {
      const index = mesh.skeleton.bones.indexOf(b.AdaptationWheel);
      shader.uniforms.wheelLight = wheelLight;
      shader.vertexShader = "varying float vWheel;\n" + shader.vertexShader.replace(
        "#include <begin_vertex>", `
        #include <begin_vertex>
        vWheel = skinIndex.x == ${index}.0 ? (abs(position.x) < 0.13 && position.z > 0.55 ? 2.2 : 0.64) : 0.0;
      `);
      shader.fragmentShader = "varying float vWheel; uniform float wheelLight;\n" +
        shader.fragmentShader.replace("#include <emissivemap_fragment>", `
        #include <emissivemap_fragment>
        totalEmissiveRadiance += vec3(1., .67, .16) * vWheel * wheelLight;
      `);
    }
    shader.fragmentShader = shader.fragmentShader.replace("#include <emissivemap_fragment>", `
      #include <emissivemap_fragment>
      vec3 nWorld = inverseTransformDirection(normal, viewMatrix);
      float bounce = clamp(0.14 + dot(nWorld, vec3(0.050,0.12,0.066)), 0.025, 0.28);
      totalEmissiveRadiance += diffuseColor.rgb * vec3(0.88,0.96,1.1) * bounce;
    `);
  };

  function poseWheel() {
    // Cancel torso lean so the wheel remains horizontal, even during a hit.
    b.AdaptationWheel.quaternion.copy(b.Torso.quaternion).invert();
    b.AdaptationWheel.rotateY(b.Torso.rotation.y + (rig.wheelCue?.rotation ?? 0));
    wheelLight.value = rig.wheelCue?.pulse ?? 0;
  }

  let phase = 0, stride = 0, dx = 0, dz = 1, lastX, lastZ, previous, since = 0;
  return (actor, time, dt) => {
    const [x,,z] = actor.pos;
    const pose = actor.pose || "idle";
    const distance = Math.hypot(x - lastX, z - lastZ);
    const height = actor.body_height || h * (actor.scale ?? 1);
    const moved = distance > .0001 && distance < height;
    if (moved) {
      const yaw = actor.yaw ?? 0;
      dx = ((x-lastX)*Math.cos(yaw) - (z-lastZ)*Math.sin(yaw))/distance;
      dz = ((x-lastX)*Math.sin(yaw) + (z-lastZ)*Math.cos(yaw))/distance;
    }
    lastX = x;
    lastZ = z;
    if (actor.void_control?.active ?? actor.void_controlled) {
      if (guardian) poseWheel();
      return;
    }
    since = previous === pose ? since + dt : 0;
    previous = pose;
    const running = pose === "run" || pose === "dash" || pose === "sprint";
    const airborne = pose === "jump" || Math.abs(actor.vertical_speed || 0) > .5;
    stride += ((running && !airborne ? 1 : 0) - stride) * (1 - Math.exp(-20*dt));
    // Websocket frames may repeat. Travel, not render count, advances the
    // step. Cap large corrections so a snapshot snap never skips a cycle.
    if (running && moved) phase += Math.min(.95, distance / height * (guardian ? 5.4 : 4.7));
    const step = Math.sin(phase)*stride, lift = Math.cos(phase)*stride;
    const hit = pose === "hit_heavy" ? 1 : pose === "hit" ? .62 : 0;
    const brace = pose === "windup" ? 1 : 0;
    const stun = pose === "stun" ? 1 : 0;
    const strike = /attack|combo|slash|strike|cast/.test(pose)
      ? Math.sin(Math.PI*Math.min(1, .2 + since/.36)) : 0;
    const reach = pose === "dash" ? .20 : 0;
    const breath = Math.sin(time*3.2);
    update(time, "idle"); // secondary motion of head wings, jaw and tail
    const turn = guardian ? -.18 : .19;
    const lean = (guardian ? .05 : .17) + stride*(guardian ? .21 : .33) +
      reach + .23*stun - .32*hit + .13*strike + .012*breath;
    b.Torso.rotation.set(lean, turn + .21*step*dz - .51*brace + .64*strike, -.18*stride*dx + .1*hit);
    b.Head.rotation.x -= lean*.66 - stun*.35;
    b.Head.rotation.y = -b.Torso.rotation.y*.7;
    if (guardian) {
      poseWheel();
    } else {
      b.Jaw.rotation.x += .33*strike + .17*brace;
      b.Tail_01.rotation.x = -.18*step;
    }
    // A basic kick uses the same clip clock as the human proxy. A missing
    // right leg transfers the strike to the intact left leg.
    const kickSide = rig.basicMotion === "aerial_downward_kick"
      ? (actor.severed_parts?.some(name => /leg[-_]right$/.test(name)) ? 1 : -1) : 0;
    let plant = Infinity;
    for (const {sign:s, thigh, shin, foot, upper, fore} of limbs) {
      const swing = s*step;
      const active = Math.max(0,s*lift);
      const bend = .16 + .84*active + .42*brace + .36*stun + (airborne ? .58 : 0);
      const thighPitch = -.5*bend - .58*swing*dz - .13*s - (airborne ? .37*s : 0);
      thigh.rotation.set(thighPitch,0,.32*swing*dx);
      shin.rotation.x = bend;
      if (s === kickSide) {
        thigh.rotation.copy(rig.rightHip.rotation);
        shin.rotation.copy(rig.rightKnee.rotation);
      }
      foot.quaternion.multiplyQuaternions(thigh.quaternion,shin.quaternion).invert();
      // Correct only the hip pivot by the lower of the two animated ankles.
      // No terrain scans / per-frame skinned geometry bounds are needed.
      const rise = ankle.copy(foot.position).applyQuaternion(shin.quaternion)
        .add(shin.position).applyQuaternion(thigh.quaternion).y - shin.position.y - foot.position.y;
      plant = Math.min(plant, rise);
      upper.rotation.set(-.21 + .52*swing*dz + (s<0 ? .51*brace-1.43*strike : -.28*brace+.22*strike)
        - reach - .25*hit, -.15*s, s*(.13 + .07*breath + .27*hit + .19*brace));
      fore.rotation.x = (guardian ? -.32 : -.54) - .26*stride - .43*brace + .22*strike;
    }
    perform(actor, kickSide);
    if (guardian) poseWheel();
    b.Hips.position.y = restY - (airborne ? 0 : plant);
  };
}
