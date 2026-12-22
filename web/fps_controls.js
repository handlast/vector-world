// Resolve both edges by the physical number row: Shift+2 can go down as
// "@" but come up as "2" when sprint is released first (and vice versa).
export function arenaKey({ code, key }) {
  return /^Digit[1-9]$/.test(code) ? code.slice(-1) : key.toLowerCase();
}

// All duel commands, including shortcuts that implicitly take control.
// R and N have separate routing below: neither can transfer control.
export function isDuelKey(key) {
  return /^[wasdqezjb1-9 ]$|^shift$|^arrow/.test(key);
}

export function roundKeyCommand(key, mode, state, playerId) {
  if (key === "n") return { type: "reset" };
  if (key !== "r" || mode !== "player" || state?.winner || !playerId) return null;
  const status = state?.actors?.find(a => a.id === playerId)?.domain_status;
  const repair = status?.arm_rct && !(status.burnout_remaining > 0);
  return { type: repair ? "rct_arm_recovery" : "rct_ct_recovery", actor_id: playerId };
}

// Input intent only. The bridge always owns the player's position and sweeps:
// no client-side blink, movement extrapolation or collision proxy.
export class FpsControls {
  constructor() { this.clear(); }
  clear() {
    this.stopWalkClock();
    this.contacts = new Map();
    this.forward = 0;
    this.strafe = 0;
    this.nextStep = 0;
  }
  // Keep refreshing live intent at the old 45 ms cadence. Carry fractional
  // frame time across steps, without replaying a backlog after a stall.
  stepDue(now) {
    if (now < this.nextStep) return false;
    const interval = 45;
    this.nextStep = (now - this.nextStep >= interval ? now : this.nextStep) + interval;
    return true;
  }
  // Fill gaps between renders with one wake-up, never a queue of movement
  // packets. The wake-up must sample current input (including yaw) again.
  walkDue(now, wake) {
    const due = this.stepDue(now);
    if (due) this.stopWalkClock(); // a frame/key event beat the timer
    if (this.walkTimer == null) {
      this.walkTimer = setTimeout(() => {
        this.walkTimer = null;
        wake();
      }, Math.ceil(this.nextStep - now));
    }
    return due;
  }
  stopWalkClock() {
    if (this.walkTimer != null) clearTimeout(this.walkTimer);
    this.walkTimer = null;
  }
  axes(keys) {
    const f = Number(keys.has("w")) - Number(keys.has("s")) + this.forward;
    const s = Number(keys.has("d")) - Number(keys.has("a")) + this.strafe;
    const n = Math.max(1, Math.hypot(f, s));
    return { forward: f / n, strafe: s / n };
  }
  start(id, role, x, y) {
    if ([...this.contacts.values()].some(c => c.role === role)) return false;
    this.contacts.set(id, { role, x, y, lastX:x, lastY:y, dragged:false });
    return true;
  }
  motion(id, x, y) {
    const c = this.contacts.get(id);
    if (!c) return null;
    const dx = x - c.x, dy = y - c.y, len = Math.hypot(dx, dy);
    const wasDragging = c.dragged;
    if (len > 6) c.dragged = true; // out and back is still a drag
    const mx=x-c.lastX, my=y-c.lastY;
    c.lastX=x; c.lastY=y;
    if (c.role === "walk") {
      const speed = Math.min(1, Math.max(0, (len-7)/43));
      this.strafe = len ? speed*dx/len : 0;
      this.forward = len ? -speed*dy/len : 0;
    }
    if (!c.dragged || !["look","mouseAim","mouseClick"].includes(c.role)) return null;
    // Restore motion accumulated while distinguishing a tap from a drag.
    return wasDragging ? [mx, my] : [dx, dy];
  }
  end(id) {
    const c = this.contacts.get(id);
    this.contacts.delete(id);
    if (c?.role === "walk") { this.forward=0; this.strafe=0; }
    return c && !c.dragged ? c.role : null;
  }
}

// The wire carries intent only. The server takes the eye origin from its actor.
export function fpsSight(yaw,pitch) {
  return {view:"first_person", yaw, pitch:Math.max(-1.25,Math.min(1.25,pitch))};
}

export function lookAfterDelta(yaw,pitch,dx,dy,touch=false) {
  const sx=touch ? .005 : .0024, sy=touch ? .0045 : .0022;
  return [yaw-dx*sx, Math.min(1.25,Math.max(-1.25,pitch-dy*sy))];
}

// A deliberate play gesture captures only. The first actual canvas tap
// also swings once, even when the browser denies lock. An unlocked drag
// only aims; locked clicks already dispatch on pointerdown.
export function bindFpsPointers(canvas, input, { enabled, look, attack, secondary, releaseKeys, releaseWalk, hoverAim }) {
  const doc=canvas.ownerDocument, win=doc.defaultView;
  let fallback=false, wasLocked=false;
  const clear=()=>{ input.clear(); releaseKeys(); };
  const capture=()=>{
    if (!enabled() || doc.pointerLockElement===canvas || fallback) return;
    if (!canvas.requestPointerLock) { fallback=true; return; }
    try { canvas.requestPointerLock()?.catch?.(()=>{fallback=true;}); }
    catch { fallback=true; }
  };
  doc.addEventListener("pointerlockerror",()=>{ fallback=true; });
  doc.addEventListener("pointerlockchange",()=>{
    const locked=doc.pointerLockElement===canvas;
    if (locked && (!enabled() || doc.hidden)) { doc.exitPointerLock?.(); return; }
    if(wasLocked&&!locked) {clear(); fallback=false;}
    if(locked) fallback=false;
    wasLocked=locked;
  });
  const releasePage = () => {
    clear();
    if (doc.pointerLockElement === canvas) doc.exitPointerLock?.();
  };
  win.addEventListener("blur",releasePage);
  win.addEventListener("pagehide",releasePage);
  doc.addEventListener("visibilitychange",()=>{if(doc.hidden)releasePage();});
  doc.addEventListener("focusin",e=>{
    if(e.target.closest?.("input,textarea,select,[contenteditable=true],dialog")) clear();
  });
  // Mouse pointer lock intentionally uses mousemove (relative deltas are not
  // reliably available on pointermove in all browsers).
  win.addEventListener("mousemove",e=>{
    // A held steering key can aim immediately after play=1, before the first
    // capture click. Drags already deliver pointermove; never consume twice.
    if (enabled() && (doc.pointerLockElement===canvas ||
        (!doc.pointerLockElement && !e.buttons && hoverAim?.()))) {
      look(e.movementX,e.movementY,false);
    }
  });
  canvas.addEventListener("contextmenu",e=>{if(enabled())e.preventDefault();});
  canvas.addEventListener("pointerdown",e=>{
    if(!enabled())return;
    if(e.pointerType==="touch") {
      const bounds=canvas.getBoundingClientRect();
      const role=e.clientX-bounds.left<bounds.width*.44?"walk":"look";
      if(!input.start(e.pointerId,role,e.clientX,e.clientY))return;
      canvas.setPointerCapture(e.pointerId);e.preventDefault();
    } else if(doc.pointerLockElement===canvas){
      if(e.button===0)attack(); else if(e.button===2)secondary();
    } else if(e.button===2||e.button===0){
      canvas.focus?.({preventScroll:true});
      input.start(e.pointerId,e.button===2?"mouseAim":"mouseClick",e.clientX,e.clientY);
      canvas.setPointerCapture(e.pointerId);
    }
  });
  canvas.addEventListener("pointermove",e=>{
    if(!enabled()||doc.pointerLockElement===canvas)return;
    const delta=input.motion(e.pointerId,e.clientX,e.clientY);
    if(delta)look(...delta,e.pointerType==="touch");
  });
  canvas.addEventListener("pointerup",e=>{
    if(!enabled()){input.end(e.pointerId);return;}
    const delta=input.motion(e.pointerId,e.clientX,e.clientY);
    if(delta && (delta[0] || delta[1]))look(...delta,e.pointerType==="touch");
    const walked=input.contacts.get(e.pointerId)?.role==="walk";
    const role=input.end(e.pointerId);
    if(walked)releaseWalk?.();
    if(role==="look")attack();
    else if(role==="mouseAim")secondary();
    else if(role==="mouseClick") { attack(); capture(); }
  });
  for(const type of ["pointercancel","lostpointercapture"])canvas.addEventListener(type,e=>{
    const walked=input.contacts.get(e.pointerId)?.role==="walk";
    input.end(e.pointerId);
    if(walked)releaseWalk?.();
  });
  return { capture };
}
