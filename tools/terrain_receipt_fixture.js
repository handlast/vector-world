// Attached by Playwright to this isolated /playtest only. Raw socket frames
// are retained verbatim, with delayed/dropped delivery explicit in the log.
const terrainTestQueue = [];
const terrainTestTrace = [];
let terrainTestHold = false, terrainTestApply = null, terrainHeldPacket = null;
window.terrainTestGate = (event, apply) => {
  if (!terrainTestHold) return false;
  const data = event.data;
  let row;
  if (data instanceof ArrayBuffer) {
    const d = new DataView(data);
    row = {kind:"vector",epoch:d.getUint32(4,true),seq:d.getUint32(8,true),
      version:d.getUint32(12,true),full:Boolean(d.getUint32(20,true)&1),bytes:data.byteLength};
  } else {
    const p = JSON.parse(data);
    if (p.type === "ack") row = {kind:"ack",scene:p.scene_id ?? null};
    else if (p.evidence) row = {kind:"state",epoch:p.evidence.epoch,seq:p.evidence.state_seq,
      version:p.evidence.terrain_version,expects:p.evidence.expects_vector_frame};
    else return false;
  }
  terrainTestQueue.push({event,row});
  terrainTestApply = apply;
  return true;
};
window.terrainTest = {
  hold:() => { terrainTestHold = true; },
  list:() => terrainTestQueue.map(v=>v.row),
  trace:() => terrainTestTrace.slice(),
  reset:() => socket.send(JSON.stringify({type:"reset"})),
  deliver:(index,skip=false) => {
    const [v] = terrainTestQueue.splice(index,1);
    if (!v) throw Error("wrong fixture queue index");
    if (!skip) terrainTestApply(v.event);
    terrainTestTrace.push({op:skip?"drop":"deliver", ...v.row});
    return v.row;
  },
  ready:() => window.practiceReady?.(),
  takeNext:() => {
    terrainHeldPacket = terrainTestQueue.shift();
    if (!terrainHeldPacket) throw Error("no queued terrain test packet");
    return terrainHeldPacket.row;
  },
  releaseHeld:() => {
    if (!terrainHeldPacket) throw Error("no held terrain test packet");
    terrainTestQueue.unshift(terrainHeldPacket);
    terrainHeldPacket = null;
    return window.terrainTest.deliver(0);
  },
  startReads:() => {
    const gl=renderer.getContext();
    let n=0;
    const prior=gl.readPixels;
    gl.readPixels=function(...args) {++n;return prior.apply(this,args);};
    return window.terrainTest.reads=()=>[evidenceRenderFrameId,n];
  },
  sample:() => __vwDiag.withRenderedFrame(async () => {
    syncVisualEvidenceTargets();
    const meta = evidenceFrameMeta();
    const quick = evidenceRegistry.snapshotQuickObserve(camera,meta,playerDrawReceipts);
    // Only here choose a non-existent target; validates both stamps without
    // inserting geometry, changing draw logic, or requiring slow RGB readback.
    const target = await captureLockedFrameThreePass({renderer,camera,registry:evidenceRegistry, instanceId:"test-absent",
      receipts:playerDrawReceipts,frameMeta:meta});
    const {segment}=__vwDiag.frameHistory();
    const history=segment ? __vwDiag.frameHistory({segment,render_frame_id:meta.render_frame_id}).frames[0]:null;
    return {meta,quick:{...quick,instances:undefined},target:{...target,part_ids:undefined,pixels:undefined},history,
      scene:currentScene,received:vectorRenderer.hasReceivedFrame,reads:window.terrainTest.reads()[1]};
  }),
};
