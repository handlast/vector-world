import {createPointerTransactionController} from '../../web/tw-buildings/city/editor/pointer_transaction_events.mjs';

// One pending press across the discrete actions. Canvas and drag handles retain
// their own input. Capture routes events but says nothing about the up hit.
export function bindButtonActions({on,signal,board,readSource,actions}) {
  let owner=null, space=null, dispatching=false;
  function live(el) {
    return !signal.aborted && el.isConnected && !el.disabled && el.getClientRects().length>0;
  }
  function hit(el,e) {
    return live(el) && el.contains(document.elementFromPoint(e.clientX,e.clientY));
  }
  function snapshot(el) {
    const {x,y,width,height}=el.getBoundingClientRect();
    return [board.revision,board.historyHead,...readSource(),x,y,width,height,innerWidth,innerHeight];
  }
  function current({el,values}) {
    return live(el) && snapshot(el).every((value,i)=>value===values[i]);
  }
  function invoke(el) {
    if(dispatching || !live(el))return;
    dispatching=true;
    try { actions.get(el)(); } finally { dispatching=false; }
  }
  const tx=createPointerTransactionController({
    onCapture(id){owner.setPointerCapture(id);},
    onRelease(id){
      const el=owner;owner=null;
      if(el.hasPointerCapture(id))el.releasePointerCapture(id);
    },
    onCommit({source}){if(current(source))invoke(source.el);}
  });
  const cancel=()=>{space=null;tx.detach();};
  signal.addEventListener('abort',cancel,{once:true});
  on(window,'blur',cancel); // Moving focus between buttons must not cancel a mouse press.
  on(window,'pagehide',cancel,true);
  on(window,'resize',cancel,true);
  if(window.visualViewport)on(window.visualViewport,'resize',cancel);
  on(document,'visibilitychange',cancel);
  on(window,'keydown',e=>{if(e.key==='Escape'){space=null;tx.keyDown(e);}},true);
  on(window,'pointerdown',e=>{
    space=null;
    if(owner){cancel();return;} // A second contact invalidates the first.
    const el=e.target.closest?.('button');
    if(!actions.has(el)||dispatching||!e.isTrusted||!e.isPrimary||e.button!==0||!hit(el,e))return;
    const source={el,type:e.pointerType,values:snapshot(el)};
    owner=el;
    try {
      if(!tx.pointerDown(e,{source,rev:board.revision}).ok)owner=null;
    } catch {cancel();}
  },true);
  on(window,'pointercancel',e=>tx.pointerCancel(e),true);
  on(window,'lostpointercapture',e=>tx.lostPointerCapture(e),true);
  function release(e){
    if(!owner)return;
    const {pointerId,source}=tx.getState().active;
    if(e.pointerId!==pointerId)return;
    if(!e.isTrusted||!e.isPrimary||e.button!==0||e.pointerType!==source.type||
        owner!==e.currentTarget||!owner.hasPointerCapture(pointerId)||!hit(owner,e)||!current(source))return cancel();
    tx.pointerUp(e,{currentRev:board.revision});
  }
  for(const el of actions.keys()){
    on(el,'pointerup',release);
    on(el,'blur',()=>{if(owner===el||space?.el===el)cancel();});
    // Space activates on keyup. Keep the browser's native click unless
    // the preview changed while the key was held.
    on(el,'keydown',e=>{
      // Enter generates a native click on each keydown, including auto-repeat.
      if(e.isTrusted&&e.key==='Enter'&&e.repeat)e.preventDefault();
      if(e.key===' '&&!e.repeat)space={el,values:snapshot(el)};
    });
    on(el,'keyup',e=>{
      if(e.key!==' ')return;
      if(space?.el!==el||!current(space))e.preventDefault();
      space=null;
    });
    // Pointer actions already had their one opportunity. Leave native
    // keyboard and accessible activation independent of pointer timing.
    on(el,'click',e=>{
      if(e.isTrusted && e.detail===0 && !e.pointerType && !e.sourceCapabilities?.firesTouchEvents){
        cancel();invoke(el);
      }
    });
  }
}
