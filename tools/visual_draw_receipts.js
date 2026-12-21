// Local /playtest fixture only: keep world, objects and camera fixed; change binding order only.
window.placeReceiptProps = () => {
  const ids = state.holdout.map(p => p.instance_id);
  let reverse = false;
  const groups = [];
  const witness = [];
  const stamped = new Map();
  for (let i = 0; i < ids.length; ++i) {
    const nodes = [];
    for (let k = 0; k < 2; ++k) {
      const mesh = new THREE.Mesh(new THREE.BoxGeometry(.18,.28,.012),
        new THREE.MeshBasicMaterial({color:0xff8239,transparent:true,depthWrite:false,
          opacity:i===1 ? 0 : .85}));
      mesh.visible = k !== 0;
      mesh.material.visible = i !== 2;
      mesh.position.set((i-1)*.3,.12,-1.5).applyMatrix4(camera.matrixWorld);
      mesh.quaternion.copy(camera.quaternion);
      mesh.onAfterRender = () => {
        witness[i]++;
        const stamp = stamped.get(i);
        stamped.set(i,{frame:evidenceRenderFrameId,n:stamp?.frame===evidenceRenderFrameId ? stamp.n+1 : 1});
      };
      scene.add(mesh);
      nodes.push(mesh);
    }
    groups.push(nodes);
    witness.push(0);
  }
  effectBindings.push(register => ids.forEach((instanceId,i) => register({
    instanceId, parts:reverse ? groups[i].slice().reverse() : groups[i], isolatedTargetOnly:true})));
  const gl = renderer.getContext();
  let reads = 0;
  const prior = gl.readPixels;
  gl.readPixels = function (...args) { ++reads; return prior.apply(this,args); };
  window.ordinaryReceiptStart = () => [evidenceRenderFrameId, reads];
  window.runReceiptCases = local => __vwDiag.withRenderedFrame(async () => {
    const originalDraws = ids.map((_,i)=>stamped.get(i)?.frame===evidenceRenderFrameId ? stamped.get(i).n : 0);
    const cases = [];
    for (const order of [false,true]) {
      reverse = order;
      console.info('receipt-fixture quick', order, evidenceRenderFrameId);
      const meta = {epoch:evidenceStateStamp?.epoch,state_seq:evidenceStateStamp?.state_seq,render_frame_id:evidenceRenderFrameId,rendered_terrain_version:evidenceAppliedTerrainVersion};
      const receipts = typeof playerDrawReceipts !== "undefined" ? playerDrawReceipts : null;
      syncVisualEvidenceTargets();
      const obs = local ? evidenceRegistry.snapshotQuickObserve(camera,meta,receipts) : await __vwDiag.quickObserve();
      if (local === "quick") {
        ids.forEach((id,i)=>cases.push({i,reverse,frame:meta,rawQuick:obs.instances.find(o=>o.instance_id===id)}));
        continue;
      }
      for (let i=0; i<ids.length; ++i) {
        witness.fill(0);
        const before = reads;
        console.info("receipt-fixture begin",order,i);
        const result = local ? null : await __vwDiag.targetedEvidence(ids[i], {includeRawCapture:true,finalCanvas:true,preferAsync:false});
        const useComposer = worldSlashFx.negative.mesh.visible || visualBench.shouldUseComposer(
          (!courseMatch && currentScene !== "tokyo_10km" && currentScene !== SCRAMBLE && currentScene !== SHIBUYA_WARD) || route.has("bloom"));
        const fpsOn = cameraMode === "player" && !skillAB.active;
        const cap = local ? await captureLockedFrameThreePass({renderer,camera,registry:evidenceRegistry,
          instanceId:ids[i],receipts,frameMeta:meta,useComposer,fpsViewmodelIncluded:fpsOn,
          sampleWidth:128,sampleHeight:72,preferAsync:false,
          renderExitToTarget:rt=>renderArenaExitToTarget(rt,useComposer,fpsOn)}) : result._raw_capture;
        const row = local ? obs.instances.find(o=>o.instance_id===ids[i]) : obs.objects.find(o=>o.id===ids[i]);
        console.info('receipt-fixture capture', order, i, result?.verdict ?? cap.mesh_submitted, reads-before);
        cases.push({i,reverse,quick:row?.render_state,rawQuick:local?row:null,rawMeta:local?{...cap,pixels:null}:null,frame:meta,source:cap.source_event_id,
          pose:cap.camera_hash_before,parts:cap.part_ids,facts:result?.facts,reads:reads-before,
          verdict:result?.verdict,draws:witness.slice(),pixels:cap.pixels});
      }
    }
    return {actual_frame_draws:originalDraws,cases};
  });
};
