// Horizontal drag of the selected parent on the existing creative mesh.
import {Box3} from 'three';
import {pointerToCameraRay} from '../../web/tw-buildings/city/editor/pointer_viewport_ray.mjs';
import {createPlaneDragSession,updatePlaneDragMetric} from '../../web/tw-buildings/city/editor/plane_drag_metric.mjs';
import {createPointerTransactionController} from '../../web/tw-buildings/city/editor/pointer_transaction_events.mjs';
import {createOrbitEditArbitrator} from '../../web/tw-buildings/city/editor/orbit_edit_arbitration.mjs';
import {manualTiltFrame} from './manual_tilt.mjs';
import {bakeCreativeParts} from './creative_material_consumer.mjs';

function horizontalDraft(board,record,rev,dxM,dzM){
  const {id,part,version}=record;
  const options={expectedRevision:rev,expectedVersion:version};
  const ticket=board.previewMove(id,{dxM,dzM},options);
  // VW-636 remeasures the sloping edges. Even 1 ULP of dimension drift
  // could change a family subdivision. Retain the source metadata verbatim.
  const moved=ticket.part;
  if(['widthM','height','depthM','baseY'].every(k=>moved.meta[k]===part.meta[k]))return ticket;
  ticket.cancel();
  return board.previewControlledEdit(id,{...options,op:'move',
    transform:()=>({...moved,meta:{...part.meta,origin:moved.origin}})});
}


// E1/F2 (18:50 fix): Frame-aligned preview coalescing for direct horizontal move.
// Multiple pointermove samples inside one frame trigger at most 1 full-board preview bake
// using the latest coordinates; pointerup flushes synchronously so the final sample is never lost.
export function createMovePreviewCoalescer({ onPreview, schedule = cb => requestAnimationFrame(cb), cancelSchedule = id => cancelAnimationFrame(id) } = {}) {
  let pending = null;
  let frameId = null;
  let disposed = false;
  let scheduledCount = 0;
  let flushedCount = 0;
  function run() {
    frameId = null;
    if (disposed || !pending) return;
    const sample = pending;
    pending = null;
    flushedCount++;
    onPreview?.(sample.x, sample.y);
  }
  return {
    enqueue(x, y) {
      if (disposed || !Number.isFinite(x) || !Number.isFinite(y)) return false;
      pending = { x, y };
      if (frameId === null) {
        scheduledCount++;
        frameId = schedule(run);
      }
      return true;
    },
    flush(x, y) {
      if (disposed) return false;
      if (Number.isFinite(x) && Number.isFinite(y)) pending = { x, y };
      if (frameId !== null) {
        cancelSchedule(frameId);
        frameId = null;
      }
      if (!pending) return false;
      const sample = pending;
      pending = null;
      flushedCount++;
      onPreview?.(sample.x, sample.y);
      return true;
    },
    cancel() {
      if (frameId !== null) {
        cancelSchedule(frameId);
        frameId = null;
      }
      pending = null;
    },
    dispose() {
      this.cancel();
      disposed = true;
    },
    stats() {
      return { hasPending: pending !== null, scheduledCount, flushedCount, disposed };
    },
  };
}

export function bindSelectedMove({on,canvas,camera,controls,board,manual,platform,selectButton,button,
  read,draw,tell,outline,drawEdges,clearEdges,commitChecked,refresh,onPreviewDisplay,bakeParts=bakeCreativeParts}){
  let enabled=false,drag=null;
  const orbit=createOrbitEditArbitrator({orbitControls:controls,camera,isEditHit:()=>!!drag});
  function mode(value){
    enabled=value;
    button.setAttribute('aria-pressed',String(value));
    selectButton.setAttribute('aria-pressed',String(!value));
    canvas.style.cursor=value?'move':'grab';
  }
  function signature(){
    const r=canvas.getBoundingClientRect();
    camera.updateMatrixWorld();
    return [r.left,r.top,r.width,r.height,
      ...camera.matrixWorld.elements,...camera.projectionMatrix.elements].join('/');
  }
  function ray(x,y){
    return pointerToCameraRay({clientX:x,clientY:y,camera,rect:canvas.getBoundingClientRect()});
  }
  function current(g){
    const state=read();
    return enabled && drag===g && state.ready && g.record.id===state.selected &&
      board.revision===g.rev && board.historyHead===g.head && board.get(state.selected)===g.record &&
      state.baked===g.baked && manual.geometry===(g.preview?.geometry??g.baked.geometry) &&
      g.view===signature();
  }
  function restore(g){
    if(g.preview){
      if(manual.geometry===g.preview.geometry){manual.geometry=g.baked.geometry;onPreviewDisplay?.(g.baked);}
      g.preview.geometry.dispose();g.preview=null;
    }
    clearEdges();outline.visible=true;
  }
  function finish(commit,message){
    const g=drag;
    if(!g)return;
    const apply=commit && g.ticket && current(g);
    drag=null;
    if(apply)orbit.onPointerUp(g);else orbit.onPointerCancel(g);
    restore(g);mode(false);
    if(apply){
      try{commitChecked(g.ticket);}
      catch{tell('移动未应用，请重新选择。',true);draw();return;}
      refresh();tell('已水平移动 · 可撤销');
    }else{
      g.ticket?.cancel();
      tell(message||'已取消移动');draw();
    }
  }
  let reason='';
  const coalescer=createMovePreviewCoalescer({onPreview:(x,y)=>{
    try{preview(x,y);}catch{cancel('无法移动，已保留原件');}
  }});
  const tx=createPointerTransactionController({
    onCapture:id=>canvas.setPointerCapture(id),
    onRelease:id=>{if(canvas.hasPointerCapture(id))canvas.releasePointerCapture(id);},
    onCancel:()=>{coalescer.cancel();finish(false,reason);},
    onPreview:({x,y})=>coalescer.enqueue(x,y),
    onCommit:()=>{coalescer.flush();finish(true);}
  });
  function cancel(message='已取消移动'){
    coalescer.cancel();
    if(!enabled)return;
    if(drag){
      reason=message;
      tx.detach();
      if(drag)finish(false,message);
    }else{mode(false);tell(message);draw();}
  }
  function preview(x,y){
    const g=drag;
    if(!current(g)||document.elementFromPoint(x,y)!==canvas)return cancel('移出工作区，已取消');
    if(g.x===x && g.y===y)return;
    const r=ray(x,y);
    const result=r.ok && updatePlaneDragMetric(g.session,r);
    if(!result.ok)return cancel('超出平台或视角过低，已取消');
    g.x=x;g.y=y;
    g.ticket?.cancel();g.ticket=null;
    restore(g);
    const [dx,,dz]=result.deltaMeters;
    if(Math.hypot(x-g.startX,y-g.startY)<=3 || Math.hypot(dx,dz)<1e-9){
      tell('拖动选中件 · 原处松开取消');draw();return;
    }
    g.ticket=horizontalDraft(board,g.record,g.rev,dx,dz);
    const part=g.ticket.part;
    // Show the same parent/child bake as refresh(), including material groups.
    // Only the displayed geometry changes. The committed bake remains owned by the app.
    const replacements=new Map((g.ticket.parts??[part]).map(p=>[p.id,p]));
    g.preview=bakeParts(board.list().map(r=>replacements.get(r.id)??r.part));
    manual.geometry=g.preview.geometry;
    onPreviewDisplay?.(g.preview);
    outline.visible=false;drawEdges(part,true);
    tell('水平移动 '+Math.hypot(dx,dz).toFixed(2)+' m · 松开应用，拖回原处取消');
    draw();
  }
  function begin(e){
    if(!enabled||drag||!e.isTrusted||!e.isPrimary||e.button!==0||e.buttons!==1)return;
    const {ready,selected,baked,city}=read();
    if(!ready || manual.geometry!==baked.geometry)return cancel();
    const start=ray(e.clientX,e.clientY);
    if(!start.ok||document.elementFromPoint(e.clientX,e.clientY)!==canvas)return;
    const hit=start.raycaster.intersectObjects([manual,platform,...city.blockBatches.map(b=>b.mesh)],false)[0];
    if(hit?.object!==manual||baked.memberAt(hit)!==selected)return; // normal orbit or selection
    e.preventDefault();e.stopImmediatePropagation();
    const record=board.get(selected);
    const bounds=new Box3().setFromObject(platform);
    // As for placement, limit the lowest edge/face centre, not the whole footprint.
    const result=createPlaneDragSession({objectOrigin:manualTiltFrame(record.part).lowestCenter,
      planePoint:hit.point.toArray(),planeNormal:[0,1,0],startRay:start,
      bounds:{minX:bounds.min.x,maxX:bounds.max.x,minZ:bounds.min.z,maxZ:bounds.max.z}});
    if(!result.ok)return cancel('视角过低，请转动视角后重新移动');
    drag={record,baked,rev:board.revision,head:board.historyHead,view:signature(),session:result.session,
      pointerId:e.pointerId,type:e.pointerType,startX:e.clientX,startY:e.clientY};
    reason='';
    orbit.onPointerDown(e);
    try{
      if(!tx.pointerDown(e,{source:record.id,rev:drag.rev}).ok||!canvas.hasPointerCapture(e.pointerId))return cancel();
      canvas.style.cursor='grabbing';
    }catch{cancel();}
  }
  function sample(e){
    if(!drag||drag.pointerId!==e.pointerId)return;
    e.stopImmediatePropagation();
    const up=e.type==='pointerup';
    if(!e.isTrusted||!e.isPrimary||e.pointerType!==drag.type||!canvas.hasPointerCapture(e.pointerId)||
        (up?e.button!==0||e.buttons!==0:e.buttons!==1))return cancel();
    try{
      const opts={currentRev:board.revision};
      if(!tx.pointerMove(e,opts).ok)return cancel();
      if(up&&drag)tx.pointerUp(e,opts);
    }catch{cancel('无法移动，已保留原件');}
  }
  on(window,'pointerdown',e=>{
    if(!drag)return;
    if(e.target===canvas)e.stopImmediatePropagation();
    cancel('多点操作，已取消移动');
  },true);
  on(canvas,'pointerdown',begin,true);
  on(canvas,'pointermove',sample,true);
  on(canvas,'pointerup',sample,true);
  on(canvas,'pointercancel',e=>tx.pointerCancel(e),true);
  on(canvas,'lostpointercapture',e=>tx.lostPointerCapture(e),true);
  on(window,'resize',()=>cancel(),true);
  on(window,'pagehide',()=>cancel());
  on(document,'visibilitychange',()=>{if(document.hidden)cancel();});
  return {
    get enabled(){return enabled;},
    get preview(){return drag?.ticket?.part??null;},
    toggle(){
      if(enabled)return cancel();
      if(!read().ready)return;
      mode(true);draw();
      tell('拖动选中件 · 保持高度，不检测承重 · 再点移动取消');
    },
    cancel,
    close(){cancel();orbit.dispose();}
  };
}
