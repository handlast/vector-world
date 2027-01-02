import * as T from 'three';
import {computeAdaptivePawAnchors} from '../fancy_rat_step14/camera_paw_adapter.mjs';
import {composeFpPose,sampleFancyRatPose} from '../fancy_rat_step14/fancy_rat_live_pose.mjs';
import {createFirstPersonPawRig,createThirdPersonRatRig,TP_AVATAR_LAYER,VIEWMODEL_LAYER}
  from '../fancy_rat_step14/fancy_rat_rig.mjs';

/** Camera-local foreground, independent of the world camera and its raycaster. */
function renderViewmodelPass(renderer, foreground, camera) {
  const autoClear=renderer.autoClear;
  try {
    renderer.autoClear=false;
    renderer.clearDepth();
    renderer.render(foreground,camera);
  } finally {
    renderer.autoClear=autoClear;
  }
}

const STEP_CYCLE_M = 1.2;
const SETTLE_SECONDS = .18;
const CONFIRM_SECONDS = .28;

export function createRatView(world,draw) {
  const body=createThirdPersonRatRig();
  body.applyLocalPose(sampleFancyRatPose(0,0,0));
  // Only the two broad masses cast onto the platform. Details stay in the color pass.
  body.root.getObjectByName('rat_torso').castShadow=true;
  body.root.getObjectByName('rat_head').castShadow=true;
  world.add(body.root);

  const paws=createFirstPersonPawRig();
  const foreground=new T.Scene();
  foreground.name='fancy_rat_viewmodel_scene';
  const lens=new T.PerspectiveCamera(52,1,.045,5);
  lens.layers.set(VIEWMODEL_LAYER);
  const key=new T.DirectionalLight(0xfff4e6,1.55);
  key.position.set(1.2,1.8,1.6);
  const fill=new T.HemisphereLight(0xe9f3ff,0xa68b77,1.05);
  key.layers.set(VIEWMODEL_LAYER);
  fill.layers.set(VIEWMODEL_LAYER);
  foreground.add(key,fill,paws.root);

  let phase=0, stride=0, walking=false, settle=0;
  let cue=null, lastSample=0, frame=0, confirmCount=0;

  function queueSettle() {
    if(frame||walking||(!settle&&!cue))return;
    frame=requestAnimationFrame(()=>{
      frame=0;
      draw();
    });
  }
  function cancelFrame() {
    if(frame)cancelAnimationFrame(frame);
    frame=0;
  }
  function travel(distance,seconds) {
    // The navigation sampler clips long stalls to 0.1 s. Only its actual
    // post-clamp travel advances the step phase, including at platform edges.
    const speed=distance/Math.max(.001,Math.min(.1,seconds));
    phase=(phase+distance/STEP_CYCLE_M*2*Math.PI)%(2*Math.PI);
    stride=Math.min(1,speed/3.6)*.72;
    walking=true;
    settle=0;
    cancelFrame(); // The movement owner is already drawing this frame.
  }
  function rest() {
    if(!walking)return;
    walking=false;
    settle=SETTLE_SECONDS;
    lastSample=performance.now();
    queueSettle();
  }
  function confirm(isCurrent) {
    cue={isCurrent,elapsed:0};
    confirmCount++;
    lastSample=performance.now();
    queueSettle();
  }
  function cancelConfirmation() {
    cue=null;
    if(!settle)cancelFrame();
  }
  function resetMotion() {
    cancelFrame();
    cue=null;
    walking=false;
    settle=0;
    stride=0;
    phase=0;
  }
  function localPose() {
    const now=performance.now();
    // Leave multiple visible samples in a short feedback gesture even when
    // software WebGL blocks a frame. Only the easing envelope uses time.
    const dt=Math.min(.05,Math.max(0,(now-lastSample)/1000));
    lastSample=now;
    settle=Math.max(0,settle-dt);
    if(cue&&!cue.isCurrent())cue=null;
    if(cue){
      cue.elapsed+=dt;
      if(cue.elapsed>=CONFIRM_SECONDS)cue=null;
    }
    const weight=walking?stride:stride*settle/SETTLE_SECONDS;
    const tap=cue?Math.sin(Math.PI*cue.elapsed/CONFIRM_SECONDS)*.68:0;
    if(!walking&&!settle&&!cue)cancelFrame();
    return sampleFancyRatPose(phase,weight,tap);
  }

  function render(renderer,camera,player) {
    const ordinary=localPose(),stable=player.seatPhase==='seating'||player.seatPhase==='seated'||player.seatPhase==='rising';
    const pose={...(stable?sampleFancyRatPose(0,0,0):ordinary),seated:player.seatedWeight??0};
    queueSettle();
    body.applyLocalPose(pose);
    body.root.visible=!player.active;
    body.root.position.set(player.x,player.floorY,player.z);
    body.root.rotation.y=player.bodyYaw??player.yaw;
    if(player.active)camera.layers.disable(TP_AVATAR_LAYER);
    else camera.layers.enable(TP_AVATAR_LAYER);
    renderer.render(world,camera);
    if(!player.active)return;

    if(lens.fov!==camera.fov||lens.aspect!==camera.aspect||lens.near!==camera.near){
      lens.fov=camera.fov;
      lens.aspect=camera.aspect;
      lens.near=camera.near;
      lens.updateProjectionMatrix();
    }
    // The camera and fur stay in local view space. Real sizes below the world
    // floor or near a wall cannot clip the foreground or change a build ray.
    if(camera.aspect<=.1||camera.aspect>10)return;
    paws.applyLocalPose(composeFpPose(computeAdaptivePawAnchors(lens),pose));
    renderViewmodelPass(renderer,foreground,lens);
  }
  return {
    render,travel,rest,confirm,cancelConfirmation,resetMotion,
    motionState:()=>({phase,walking,settling:settle>0,confirming:!!cue,confirmCount,pending:!!frame}),
    dispose(){resetMotion();body.dispose();paws.dispose();foreground.clear();},
  };
}
