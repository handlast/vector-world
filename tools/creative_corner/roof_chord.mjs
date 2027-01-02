// Pointer Events report only the first pressed and last released mouse button.
// Preserve the single original roof-drag owner across FPS right observation.
// The fallback is bounded to that same trusted mouse pointer and an observed
// L+R chord; it never reacquires capture, starts a new draft, or accepts a new
// owner. Blur/cancel/exit/stale source are still fail-closed in the consumer.
export function createRoofChord(pointerId,{fps=false,pointerType='mouse'}={}){
  return {pointerId,eligible:fps&&pointerType==='mouse',phase:'drag',fallback:false};
}
export function roofChordStep(state,event){
  const ignore={state,action:'ignore'};
  if(!state||!state.eligible||!event?.trusted)return ignore;
  if(event.pointerId!==undefined&&event.pointerId!==state.pointerId)return ignore;
  const buttons=event.buttons??0, left=!!(buttons&1),right=!!(buttons&2);
  const next=(phase,fallback,action)=>({state:{...state,phase,fallback},action});
  if(event.kind==='observe'){
    if(!left||!right||buttons&~3)return next('cancelled',false,'cancel');
    if(state.phase==='paused')return ignore;
    return next('paused',state.fallback,'pause');
  }
  if(event.kind==='resume'){
    if(state.phase!=='paused')return ignore;
    if(!left||right||buttons&~1)return next('cancelled',false,'cancel');
    return next('resumed',state.fallback,'rebase');
  }
  if(event.kind==='lost'){
    if((state.phase==='paused'||state.phase==='resumed')&&left&&!(buttons&~3))
      return next(state.phase,true,'hold');
    return next('cancelled',false,'cancel');
  }
  if(event.kind==='move'){
    if(!state.fallback)return ignore;
    if(!left||buttons&~3)return next('cancelled',false,'cancel');
    if(state.phase==='paused'||right)return next(state.phase,true,'hold');
    return next(state.phase,true,'move');
  }
  if(event.kind==='release'){
    if(!state.fallback)return ignore;
    if(event.button!==0||left||right||buttons)return next('cancelled',false,'cancel');
    if(state.phase==='paused')return next('cancelled',false,'cancel');
    return next('ended',false,'commit');
  }
  if(['cancel','leave','newowner','stale'].includes(event.kind))return next('cancelled',false,'cancel');
  return ignore;
}
