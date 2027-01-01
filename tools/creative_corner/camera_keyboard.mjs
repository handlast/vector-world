// Keyboard pan of the existing orbit camera; never owns a part, edit or scene.
export const CAMERA_SPEED_MPS = 8;
export const MAX_CAMERA_FRAME_S = .1;
const KEYS = new Set(['KeyW','KeyA','KeyS','KeyD']);
const textEntry = target => !!target?.closest?.('input,select,textarea,[contenteditable]:not([contenteditable="false"]),[role="textbox"]');

// Horizontal axes use actual camera heading, not world axes or projected screen Y.
export function cameraPanDelta(keys,position,target,dt){
  if(!Number.isFinite(dt)||dt<=0)return [0,0];
  const x=target.x-position.x,z=target.z-position.z,heading=Math.hypot(x,z);
  const f=Number(keys.has('KeyW'))-Number(keys.has('KeyS'));
  const r=Number(keys.has('KeyD'))-Number(keys.has('KeyA'));
  const length=Math.hypot(f,r);
  if(!Number.isFinite(heading)||heading<1e-8||!length)return [0,0];
  const step=CAMERA_SPEED_MPS*Math.min(dt,MAX_CAMERA_FRAME_S)/(heading*length);
  return [(f*x-r*z)*step,(f*z+r*x)*step];
}

export function bindCameraKeyboard({on,win,doc,camera,controls,canNavigate,
  pointerNavigation=()=>false,onPan=()=>{},
  requestFrame=fn=>requestAnimationFrame(fn),cancelFrame=id=>cancelAnimationFrame(id),
  now=()=>performance.now()}){
  const held=new Set(),pointers=new Map();
  let frame=null,last=null,closed=false;
  function clear(){
    held.clear();last=null;
    if(frame!==null)cancelFrame(frame);
    frame=null;
  }
  function allowed(target){
    const shared=pointers.size===1&&pointerNavigation(pointers.values().next().value);
    return !closed&&!doc.hidden&&(!pointers.size||shared)&&(controls.enabled||shared)&&canNavigate()&&
      !textEntry(target)&&!textEntry(doc.activeElement);
  }
  function tick(t){
    frame=null;
    if(!held.size||!allowed()){clear();return;}
    const dt=(t-last)/1000;last=t;
    const [x,z]=cameraPanDelta(held,camera.position,controls.target,dt);
    if(x||z){
      camera.position.x+=x;camera.position.z+=z;
      controls.target.x+=x;controls.target.z+=z;
      // Existing OrbitControls change listener reprojects handles/placement & draws.
      controls.update();
      onPan();
    }
    if(held.size)frame=requestFrame(tick);
  }
  function down(e){
    // Existing edit shortcuts own their actions; they also end current panning.
    if(e.code==='Escape'||e.code==='Delete'||e.code==='Backspace'||
        e.code==='KeyZ'&&(e.ctrlKey||e.metaKey)){clear();return;}
    if(!KEYS.has(e.code))return;
    if(!e.isTrusted||e.defaultPrevented||e.isComposing||e.ctrlKey||e.metaKey||e.altKey||!allowed(e.target)){
      clear();return;
    }
    // A held key stopped by focus/gesture must be released before moving again.
    if(e.repeat&&!held.has(e.code))return;
    e.preventDefault();
    held.add(e.code);
    if(frame===null){last=now();frame=requestFrame(tick);}
  }
  function up(e){
    if(!KEYS.has(e.code))return;
    held.delete(e.code);
    if(!held.size)clear();
  }
  function release(e){pointers.delete(e.pointerId);}
  function reset(){pointers.clear();clear();}
  on(win,'keydown',down);
  on(win,'keyup',up);
  on(win,'pointerdown',e=>{pointers.set(e.pointerId,e);if(pointers.size!==1||!pointerNavigation(e))clear();},true);
  on(win,'pointerup',release,true);
  on(win,'pointercancel',release,true);
  on(win,'lostpointercapture',release,true);
  on(win,'pointermove',e=>{if(e.pointerType==='mouse'&&e.buttons===0) release(e);},true);
  on(win,'wheel',clear,true);
  on(win,'blur',reset);
  on(win,'pagehide',reset);
  on(doc,'visibilitychange',()=>{if(doc.hidden)reset();});
  on(doc,'focusin',e=>{if(textEntry(e.target))clear();});
  return {stop:clear,close(){closed=true;reset();}};
}
