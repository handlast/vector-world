// Test-only meshes in the existing player view. No changes to the game renderer.
window.placeHoldout = () => {
  const props = state.holdout;
  const material = new THREE.MeshBasicMaterial({color: new THREE.Color(0x43e9ff).multiplyScalar(3)});
  const depth = 1.6;
  const halfY = depth * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
  const halfX = halfY * camera.aspect;
  const parts = new Map();
  const draws = new Map();
  for (const p of props) {
    const root = new THREE.Group();
    root.position.set(0, halfY * p.y, -depth).applyMatrix4(camera.matrixWorld);
    root.quaternion.copy(camera.quaternion);
    scene.add(root);
    const count = p.shape === "pieces" ? p.rotations.length : 1;
    const pitch = p.span * halfX / count;
    const meshes = [];
    for (let i = 0; i < count; i++) {
      const geo = new THREE.BoxGeometry(pitch * (count === 1 ? 1 : .59), halfY * p.thickness, .012);
      const mesh = new THREE.Mesh(geo, material);
      mesh.position.x = (i - (count - 1) / 2) * pitch;
      if (count > 1) {
        mesh.rotation.z = p.rotations[i];
        mesh.position.y = (i % 2 ? .037 : -.037) * halfY;
      }
      mesh.onAfterRender = () => draws.set(mesh.uuid, (draws.get(mesh.uuid) || 0) + 1);
      meshes.push(mesh);
      root.add(mesh);
    }
    parts.set(p.instance_id, meshes);
    if (p.shape === "screened") {
      // External depth occluder. The registered geometry still draws behind it.
      const panel = new THREE.Mesh(new THREE.BoxGeometry(pitch * 1.12, halfY * .21, .02),
        new THREE.MeshBasicMaterial({color:0x353e50}));
      panel.position.z = .04;
      root.add(panel);
    }
  }
  effectBindings.push(register => {
    for (const [instanceId, nodes] of parts) {
      register({instanceId, parts:nodes, isolatedTargetOnly:true});
    }
  });
  window.readBloomSeries = strengths => __vwDiag.withRenderedFrame(async () => {
    const obs = await __vwDiag.quickObserve();
    const row = obs.objects.find(o => parts.has(o.id) && o.render_state === "submitted_isolated" &&
      o.event_id && o.event_id === o.source_event_id);
    if (!row || parts.size !== 1) throw new Error("Expected a single isolated target");
    const original = bloom.strength;
    const captures = [];
    try {
      for (const strength of strengths) {
        bloom.strength = strength;
        draws.clear();
        const result = await __vwDiag.targetedEvidence(row.id, {
          includeRawCapture:true, finalCanvas:true, preferAsync:false,
        });
        const settings = {
          radius:bloom.radius, threshold:bloom.threshold, exposure:renderer.toneMappingExposure,
          projection:camera.projectionMatrix.toArray(), view:camera.matrixWorldInverse.toArray(),
          meshes:parts.get(row.id).map(m => ({
            id:m.uuid, matrix:m.matrixWorld.toArray(), color:m.material.color.toArray(),
            dimensions:m.geometry.parameters,
          })),
        };
        captures.push({obs, row, result, settings, draws:Object.fromEntries(draws), bloom:practiceBloom()});
      }
      return captures;
    } finally {
      bloom.strength = original;
    }
  });
  // Same locked frame, two requests in flight. A reply for the visible object
  // must never supply measurements for a second, unsubmitted object.
  window.readOverlappingEvidence = async () => {
    const visible = props.find(p => p.shape === "band").instance_id;
    const hidden = props.find(p => p.shape === "pieces").instance_id;
    const nodes = parts.get(hidden);
    const prior = nodes.map(n => n.visible);
    try {
      for (const n of nodes) n.visible = false;
      return await __vwDiag.withRenderedFrame(async () => {
        await __vwDiag.quickObserve();
        const first = __vwDiag.targetedEvidence(visible, {preferAsync:false});
        // Synchronous readback completes in microtasks, before the socket reply.
        for (let i = 0; evidenceCaptureBusy && i < 64; ++i) await Promise.resolve();
        const second = __vwDiag.targetedEvidence(hidden, {includeRawCapture:true});
        const [a, b] = await Promise.all([first, second]);
        return {visible, hidden, a, b};
      });
    } finally {
      nodes.forEach((n, i) => { n.visible = prior[i]; });
    }
  };
  window.readHoldout = () => __vwDiag.withRenderedFrame(async () => {
    // Pin the engine frame before the potentially slow canvas readback.
    const observe = __vwDiag.quickObserve();
    const canvas = renderer.domElement.toDataURL();
    const obs = await observe;
    const captures = [];
    for (const row of obs.objects) {
      if (!parts.has(row.id) || row.render_state !== "submitted_isolated" ||
          !row.event_id || row.event_id !== row.source_event_id) continue;
      draws.clear();
      const result = await __vwDiag.targetedEvidence(row.id, {
        includeRawCapture:true, preferAsync:false, sampleWidth:256, sampleHeight:144,
      });
      captures.push({obs, row, result, draws:Object.fromEntries(draws), bloom:practiceBloom()});
    }
    return {canvas, captures};
  });
};
