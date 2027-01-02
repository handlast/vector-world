import { Euler, Vector3 } from 'three';
import {resolveWalk,reconcileSnapshotWalk} from './walk_collision.mjs';
import {beginSeatMotion,requestSeatMotionExit,advanceSeatMotion,seatPlanLive} from './seat_interaction.mjs';
import {seatedEyeHeight} from '../fancy_rat_step14/rat_seat_pose.mjs';
import { cameraPanDelta, CAMERA_SPEED_MPS } from './camera_keyboard.mjs';

const WALK_SPEED = 3.6;
// Keep the legacy builder lens available. The low lens uses the rat
// rig's eye centre (.135 m torso + .055 m head + .018 m eye offset).
const BUILDER_EYE_HEIGHT = 1.62;
const RAT_EYE_HEIGHT = .208;
const LOOK_SENSITIVITY = .003;
const PITCH_LIMIT = Math.PI / 2 - .09;
const WALK_KEYS = new Set(['KeyW', 'KeyA', 'KeyS', 'KeyD']);
const textEntry = target => target?.closest?.('input,select,textarea,[contenteditable],[role="textbox"]');

export function bindFirstPerson({
  on, canvas, camera, controls, ui, floorY, extent, canNavigate, onChange, onReset,
  bindAction = (button, run) => on(button, 'click', run),
  onTravel = () => {}, onRest = () => {}, getWalkWorld = null,getSeatContext=null,onSeatStatus=()=>{},
}) {
  const keys = new Set();
  const touchKeys = new Map();
  const aim = new Euler(-.27, .38, 0, 'YXZ');
  let playerX = 2.6, playerZ = 4.45;
  let walk={x:playerX,z:playerZ,footY:floorY,bodyYaw:aim.y,grounded:true,fallVelocity:0,blocked:null};
  let eyeHeight = BUILDER_EYE_HEIGHT;
  let seat=null,afterSeatExit=null;
  const effectiveEye=()=>seat?seatedEyeHeight(seat.weight):eyeHeight;
  const forward = new Vector3();
  const limit = v => Math.max(-extent, Math.min(extent, v));
  let orbit = null;
  let edit = false;
  let look = null;
  let frame = 0;
  let traveling = false;
  let time = 0;
  let lockRequest = 0;
  let lockPending = false;
  let locked = false;
  let firstLockedMove = false;
  const isLocked = () => document.pointerLockElement === canvas;
  const canEdit = () => !seat&&(!orbit || (edit && !isLocked() && !lockPending));
  const allowsMovement = () => orbit && !document.hidden && canNavigate() && !textEntry(document.activeElement);

  function renderUi() {
    document.body.dataset.view = orbit ? (edit ? 'first-edit' : 'first-look') : 'orbit';
    const viewLabel=orbit?'鸟瞰':'第一人称';
    const viewText=ui.toggle.querySelector?.('.sr-only');
    if(viewText)viewText.textContent=viewLabel;
    else ui.toggle.textContent=viewLabel;
    ui.toggle.setAttribute('aria-label',viewLabel);
    ui.toggle.setAttribute('title',viewLabel);
    ui.toggle.setAttribute('aria-pressed', String(!!orbit));
    ui.tools.hidden = !orbit;
    ui.edit.textContent = edit ? '观察' : '建造';
    ui.edit.setAttribute('aria-pressed', String(edit));
    ui.lock.hidden = edit;
    if (ui.eye) {
      ui.eye.hidden = edit;
      ui.eye.textContent = eyeHeight === RAT_EYE_HEIGHT ? '鼠眼' : '建造眼高';
      ui.eye.setAttribute('aria-pressed', String(eyeHeight === RAT_EYE_HEIGHT));
    }
    ui.lock.textContent = isLocked() ? '释放鼠标' : '锁定鼠标';
    ui.hint.textContent = edit
      ? 'WASD 移动 · 左键建造 · 右键观察 · Tab 切换'
      : isLocked() ? 'WASD 移动 · 鼠标转头 · Tab 建造'
      : 'WASD 移动 · 拖动画面转头 · Tab 建造';
  }
  function stopTravel() {
    if (!traveling) return;
    traveling = false;
    onRest();
  }
  function restIfReleased() {
    if (!keys.size && !touchKeys.size) stopTravel();
  }
  function clearKeys() {
    keys.clear();
    touchKeys.clear();
    cancelAnimationFrame(frame);
    frame = 0;
    stopTravel();
  }
  function unlock() {
    lockRequest++;
    if (isLocked()) document.exitPointerLock();
  }
  function reset() {
    clearKeys();
    look = null;
    unlock();
  }
  function orient() {
    camera.quaternion.setFromEuler(aim);
    camera.getWorldDirection(forward);
    controls.target.copy(camera.position).add(forward);
    camera.updateMatrixWorld();
  }
  function refreshCamera(reason, event) {
    orient();
    onChange(reason, event, !!look?.temporary);
  }
  function setSeatLabel(){
    if(ui.walkStatus&&seat)ui.walkStatus.textContent=seat.phase==='seated'?'已坐下 · E 起身':seat.phase==='rising'||seat.phase==='leaving'?'正在安全起身':'正在登上木凳';
  }
  function seatLive(){
    const c=getSeatContext?.();return c&&seatPlanLive(seat?.plan,c.board,c.baked,getWalkWorld());
  }
  function startSeat(plan){
    if(!orbit||edit||seat||!getWalkWorld||!getSeatContext||!allowsMovement())return false;
    const c=getSeatContext();if(!seatPlanLive(plan,c.board,c.baked,getWalkWorld()))return false;
    clearKeys();eyeHeight=RAT_EYE_HEIGHT;seat=beginSeatMotion(plan);
    setSeatLabel();renderUi();camera.position.set(playerX,walk.footY+effectiveEye(),playerZ);refreshCamera('seat');scheduleWalk();return true;
  }
  function requestSeatExit(after=null){
    if(!seat)return false;
    try{
      if(!seatLive())throw Error('SEAT_STALE_REQUEST');
      seat=requestSeatMotionExit(seat,getWalkWorld(),walk);
      if(after)afterSeatExit=after;setSeatLabel();scheduleWalk();return true;
    }catch(e){onSeatStatus('无法安全起身，请保持场地或先撤回障碍');return false;}
  }
  // All ordinary app scene mutations are guarded while this transient action
  // is live. A stale geometry diagnostic still falls back to ordinary real
  // collision rather than leaving a false occupied-seat state or teleport.
  function staleSeat(){
    seat=null;afterSeatExit=null;clearKeys();eyeHeight=RAT_EYE_HEIGHT;
    walk=resolveWalk(getWalkWorld(),walk,{yaw:aim.y,seconds:0});
    playerX=walk.x;playerZ=walk.z;camera.position.set(playerX,walk.footY+eyeHeight,playerZ);
    if(ui.walkStatus)ui.walkStatus.textContent=walk.blocked==='BODY_INSIDE_CONSTRUCT'?'角色被新构件占据 · 请撤销':walk.grounded?'脚底贴地':'下落中';
    onSeatStatus('木凳或场地已变化 · 已退出坐姿');refreshCamera('seat');
    if(!walk.grounded&&walk.blocked!=='BODY_INSIDE_CONSTRUCT')scheduleWalk();
  }
  function tickSeat(now){
    if(document.hidden)return;
    if(!seatLive())return staleSeat();
    const dt=Math.max(0,(now-time)/1000);time=now;
    const prev=walk;
    let result;
    try{result=advanceSeatMotion(seat,getWalkWorld(),walk,dt);}catch(e){onSeatStatus('木凳路径出现阻挡 · 请撤回障碍');return;}
    seat=result.session;walk=result.walk;playerX=walk.x;playerZ=walk.z;
    const distance=Math.hypot(walk.x-prev.x,walk.z-prev.z);
    if(distance>1e-9){traveling=true;onTravel(distance,dt);}else stopTravel();
    camera.position.set(playerX,walk.footY+effectiveEye(),playerZ);
    setSeatLabel();refreshCamera('seat');
    if(result.done){
      const after=afterSeatExit;afterSeatExit=null;stopTravel();if(ui.walkStatus)ui.walkStatus.textContent='脚底贴地';
      renderUi();if(after){clearKeys();after();return;}if(keys.size||touchKeys.size)scheduleWalk();return;
    }
    if(seat?.phase!=='seated')frame=requestAnimationFrame(tick);
  }
  function tick(now) {
    frame = 0;
    if(seat)return tickSeat(now);
    if(!allowsMovement()){
      // UI focus blocks intentional walking, not gravity after a support edit.
      keys.clear();touchKeys.clear();stopTravel();
      if(!getWalkWorld||!orbit||document.hidden||walk.grounded||walk.blocked==='BODY_INSIDE_CONSTRUCT')return clearKeys();
    }
    const held = new Set([...keys, ...touchKeys.values()]);
    if (!held.size&&(!getWalkWorld||walk.grounded||walk.blocked==='BODY_INSIDE_CONSTRUCT')) return stopTravel();
    const seconds = (now - time) / 1000;
    const [x, z] = cameraPanDelta(held, camera.position, controls.target, seconds);
    time = now;
    let nextX,nextZ,footY=floorY;
    if(getWalkWorld){
      walk=resolveWalk(getWalkWorld(),walk,{dx:x*WALK_SPEED/CAMERA_SPEED_MPS,dz:z*WALK_SPEED/CAMERA_SPEED_MPS,yaw:aim.y,seconds:Math.max(0,seconds)});
      nextX=walk.x;nextZ=walk.z;footY=walk.footY;
      if(ui.walkStatus)ui.walkStatus.textContent=walk.blocked==='BODY_INSIDE_CONSTRUCT'?'角色被新构件占据 · 请编辑或撤销':walk.grounded?'脚底贴地':'下落中';
    }else{
      nextX=limit(camera.position.x+x*WALK_SPEED/CAMERA_SPEED_MPS);
      nextZ=limit(camera.position.z+z*WALK_SPEED/CAMERA_SPEED_MPS);
    }
    const distance=Math.hypot(nextX-playerX,nextZ-playerZ),heightChanged=Math.abs(camera.position.y-footY-eyeHeight)>1e-8;
    if(distance>1e-9||heightChanged){
      playerX=nextX;playerZ=nextZ;
      camera.position.set(playerX,footY+eyeHeight,playerZ);
      if(distance>1e-9&&(!getWalkWorld||walk.grounded)){traveling=true;onTravel(distance,seconds);}else stopTravel();
      refreshCamera('walk');
    }else stopTravel();
    if(keys.size||touchKeys.size||getWalkWorld&&!walk.grounded&&walk.blocked!=='BODY_INSIDE_CONSTRUCT')frame=requestAnimationFrame(tick);
  }
  // Reconcile actual authored geometry changes, never the transient preview.
  function updateWorld({restoreSupport=false}={}){
    if(!getWalkWorld)return false;
    if(seat){if(!seatLive())staleSeat();else setSeatLabel();return false;}
    const old=walk;walk=restoreSupport?reconcileSnapshotWalk(getWalkWorld(),walk,{yaw:aim.y}).state:resolveWalk(getWalkWorld(),walk,{yaw:aim.y,seconds:0});
    playerX=walk.x;playerZ=walk.z;
    if(ui.walkStatus)ui.walkStatus.textContent=walk.blocked==='BODY_INSIDE_CONSTRUCT'?'角色被新构件占据 · 请编辑或撤销':walk.grounded?'脚底贴地':'下落中';
    if(orbit){
      camera.position.set(playerX,walk.footY+eyeHeight,playerZ);orient();
      if(!walk.grounded&&walk.blocked!=='BODY_INSIDE_CONSTRUCT')scheduleWalk();
    }
    return old.footY!==walk.footY;
  }
  function scheduleWalk() {
    if (frame) return;
    time = performance.now();
    frame = requestAnimationFrame(tick);
  }
  function toggle() {
    if(seat){requestSeatExit(toggle);return;}
    onReset();
    reset();
    edit = false;
    if (orbit) {
      const saved = orbit;
      orbit = null;
      camera.position.copy(saved.position);
      camera.quaternion.copy(saved.quaternion);
      controls.target.copy(saved.target);
      Object.assign(controls, saved.options);
      camera.updateMatrixWorld();
    } else {
      orbit = {
        position: camera.position.clone(), quaternion: camera.quaternion.clone(), target: controls.target.clone(),
        options: {enableRotate: controls.enableRotate, enableZoom: controls.enableZoom, enablePan: controls.enablePan},
      };
      Object.assign(controls, {enableRotate:false, enableZoom:false, enablePan:false});
      updateWorld();
      camera.position.set(playerX, (getWalkWorld?walk.footY:floorY) + eyeHeight, playerZ);
      orient();
    }
    renderUi();
    onChange('mode');
  }
  function toggleEdit() {
    if (!orbit) return;
    if(seat){requestSeatExit(toggleEdit);return;}
    onReset();
    reset();
    edit = !edit;
    updateWorld();
    renderUi();
    onChange('mode');
  }
  function consume(event) {
    event.preventDefault();
    event.stopImmediatePropagation();
  }
  bindAction(ui.toggle, toggle);
  bindAction(ui.edit, toggleEdit);
  if (ui.eye) bindAction(ui.eye, () => {
    if (!orbit || edit) return;
    if(seat){onSeatStatus('请先起身再切换眼高');return;}
    onReset();
    reset();
    eyeHeight = eyeHeight === RAT_EYE_HEIGHT ? BUILDER_EYE_HEIGHT : RAT_EYE_HEIGHT;
    updateWorld();
    camera.position.set(playerX, (getWalkWorld?walk.footY:floorY) + eyeHeight, playerZ);
    renderUi();
    refreshCamera('mode');
  });
  on(ui.lock, 'click', async () => {
    if (!orbit || edit || lockPending || !canvas.requestPointerLock) return;
    if (isLocked()) return unlock();
    const request = ++lockRequest;
    lockPending = true;
    try {
      const pending = canvas.requestPointerLock();
      if (pending) await pending;
      // Legacy browsers report completion only through pointerlockchange/error.
      if (isLocked() && request !== lockRequest) document.exitPointerLock();
    } catch {
      lockPending = false;
      renderUi();
      ui.hint.textContent = '可直接拖动画面转头 · Tab 建造';
    }
  });
  on(document, 'pointerlockchange', () => {
    const owned = isLocked();
    lockPending = false;
    if (owned && (!orbit || edit)) return unlock();
    if (locked && !owned) {
      clearKeys();
      look = null;
    }
    firstLockedMove = owned && !locked;
    locked = owned;
    if (orbit) renderUi();
  });
  on(document, 'pointerlockerror', () => {
    lockPending = false;
    if (orbit && !edit) ui.hint.textContent = '可直接拖动画面转头 · Tab 建造';
  });

  on(window, 'keydown', e => {
    if (!orbit || !e.isTrusted) return;
    if (e.key === 'Escape') {
      if(seat){consume(e);requestSeatExit();return;}
      reset();
      if (edit) onReset();
      return;
    }
    if (e.key === 'Tab' && !e.shiftKey && !e.ctrlKey && !e.altKey && !e.metaKey &&
        !textEntry(e.target) && allowsMovement()) {
      consume(e);
      if (!e.repeat) toggleEdit();
      return;
    }
    if (!WALK_KEYS.has(e.code) || !allowsMovement() || e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return;
    consume(e);
    if (e.repeat && !keys.has(e.code)) return;
    keys.add(e.code);
    if(seat)requestSeatExit();
    scheduleWalk();
  }, true);
  on(window, 'keyup', e => {
    keys.delete(e.code);
    restIfReleased();
  }, true);
  on(window, 'blur', reset);
  on(window, 'pagehide', reset);
  on(document, 'visibilitychange', () => { if (document.hidden) reset(); else if(seat&&seat.phase!=='seated')scheduleWalk(); });
  on(window,'focus',()=>{if(seat&&seat.phase!=='seated')scheduleWalk();});
  on(document, 'focusin', e => { if (textEntry(e.target)) clearKeys(); });

  // Pointer Events report only the first pressed mouse button and the last
  // release. Capture mousedown/up as well for right-over-left observation.
  function startObservation(e) {
    if (!orbit || !edit || e.target !== canvas || e.button !== 2 || !e.isTrusted || !canNavigate()) return;
    consume(e);
    if (look) return;
    look = {temporary:true, x:e.clientX, y:e.clientY};
    onChange('observe', e, true);
  }
  function finishObservation(e) {
    look = null;
    onChange('resume', e);
  }
  on(window, 'mousedown', startObservation, true);
  on(window, 'mouseup', e => {
    if (!look?.temporary || !e.isTrusted) return;
    if (e.button === 0) {
      consume(e);
      onChange('abort');
    } else if (e.button === 2) {
      consume(e);
      finishObservation(e);
    }
  }, true);

  on(window, 'pointerdown', e => {
    if (!orbit || !e.isTrusted || e.target !== canvas) return;
    if (edit) {
      if (!canEdit()) return consume(e);
      return startObservation(e);
    }
    consume(e);
    if (!e.isPrimary || (e.button !== 0 && e.button !== 2) || !canNavigate() || isLocked()) return;
    look = {id:e.pointerId, x:e.clientX, y:e.clientY};
  }, true);
  function turn(dx, dy, e) {
    if (!Number.isFinite(dx + dy) || (dx === 0 && dy === 0)) return;
    aim.y = (aim.y - dx * LOOK_SENSITIVITY) % (2 * Math.PI);
    aim.x = Math.max(-PITCH_LIMIT, Math.min(PITCH_LIMIT, aim.x - dy * LOOK_SENSITIVITY));
    refreshCamera('look', e);
  }
  on(window, 'mousemove', e => {
    if (!orbit || edit || !e.isTrusted || !isLocked()) return;
    // Chromium can issue a recentering move immediately after acquisition.
    if (firstLockedMove) { firstLockedMove = false; return; }
    turn(e.movementX, e.movementY, e);
  }, true);
  on(window, 'pointermove', e => {
    if (edit && e.isTrusted && e.pointerType === 'mouse' && e.button === 2) {
      if (e.buttons & 2) startObservation(e);
      else if (look?.temporary) {
        consume(e);
        finishObservation(e);
        return;
      }
    }
    const isLook = look?.temporary ? e.pointerType === 'mouse' : look?.id === e.pointerId;
    if (!orbit || !e.isTrusted || !isLook || isLocked()) return;
    consume(e);
    if (!look.temporary && e.buttons === 0) { look = null; return; }
    if (look.temporary && e.button === 0 && (e.buttons & 1) === 0) onChange('abort');
    const dx = e.clientX - look.x;
    const dy = e.clientY - look.y;
    Object.assign(look, {x:e.clientX, y:e.clientY});
    turn(dx, dy, e);
  }, true);
  on(window, 'pointerup', e => {
    if (look?.temporary && e.pointerType === 'mouse') {
      consume(e);
      if (e.button === 2) finishObservation(e);
      else if (e.button === 0) {
        look = null;
        onChange('abort');
      }
      return;
    }
    if (!orbit || edit || e.target !== canvas) return;
    consume(e);
    if (look?.id === e.pointerId) look = null;
  }, true);
  for (const type of ['pointercancel', 'lostpointercapture']) {
    on(window, type, e => {
      if (look?.temporary && e.pointerType === 'mouse' && type === 'lostpointercapture' && (e.buttons & 2)) return;
      if (look?.id === e.pointerId || (look?.temporary && e.pointerType === 'mouse')) {
        look = null;
        onChange('abort');
      }
    }, true);
  }
  for (const button of ui.walk.querySelectorAll('button')) {
    on(button, 'pointerdown', e => {
      if (!allowsMovement() || !e.isTrusted || e.button !== 0) return;
      consume(e);
      try { button.setPointerCapture(e.pointerId); } catch { return; }
      touchKeys.set(e.pointerId, button.dataset.key);
      if(seat)requestSeatExit();
      scheduleWalk();
    });
    for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) {
      on(button, type, e => {
        touchKeys.delete(e.pointerId);
        restIfReleased();
      });
    }
  }

  return {
    toggle, reset, updateWorld,startSeat,requestSeatExit,seatActive:()=>!!seat,previewSnapshotSupport:world=>seat?{ok:false,reason:'SEAT_STAND_FIRST'}:reconcileSnapshotWalk(world,walk,{yaw:aim.y}), canEdit, enterEdit(){if(orbit&&!edit)toggleEdit();},
    state: () => ({active:!!orbit, edit, locked:isLocked(), canEdit:canEdit(), observing:!!look?.temporary}),
    playerPose: () => ({active:!!orbit, x:playerX, z:playerZ, floorY:getWalkWorld?walk.footY:floorY, yaw:aim.y, pitch:aim.x, eyeHeight:effectiveEye(),seatedWeight:seat?.weight??0,seatPhase:seat?.phase??null,seatId:seat?.plan.id??null, ...(getWalkWorld?{bodyYaw:walk.bodyYaw,grounded:walk.grounded,blocked:walk.blocked,fallVelocity:walk.fallVelocity}:{})}),
  };
}
