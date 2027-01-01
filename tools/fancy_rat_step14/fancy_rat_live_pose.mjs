// Local pose curves adapted from the tested Group R motion prerequisite.
// The player controller supplies distance phase. This module has no clock,
// input, camera, or construction authority.
const REST_TAIL = [.22, .19, .14, .08, 0, -.14, -.18];

export function sampleFancyRatPose(phase, stride, confirm) {
  const swing = Math.sin(phase) * .018 * stride;
  const leftLift = Math.max(0, swing) * .45;
  const rightLift = Math.max(0, -swing) * .45;
  return {
    leftOffset: [0, leftLift, swing * .6],
    rightOffset: [0, rightLift + confirm * .028, -swing * .6 - confirm * .034],
    leftPalmPitch: -leftLift * 8,
    rightPalmPitch: -rightLift * 8 - confirm * .34,
    headPitch: -confirm * .045,
    leftForeRotX: swing * 8,
    rightForeRotX: -swing * 8 - confirm * .22,
    tailYaws: REST_TAIL.map((rest,i)=>rest +
      Math.sin(phase - i * .52) * .19 * stride * (.55 + i * .12)),
  };
}

export function composeFpPose(anchors, pose) {
  return {
    leftPos: anchors.left.position.map((value,i)=>value + pose.leftOffset[i]),
    rightPos: anchors.right.position.map((value,i)=>value + pose.rightOffset[i]),
    leftRot: anchors.left.rotation,
    rightRot: anchors.right.rotation,
    leftPalmPitch: pose.leftPalmPitch,
    rightPalmPitch: pose.rightPalmPitch,
  };
}
