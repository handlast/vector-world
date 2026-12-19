/**
 * Frontend Zero-Multimodal FX Sight Probe (Layer 1 + Layer 2 with strict attribution).
 *
 * Strictly on-demand (invoked only by window.__vwDiag.translate()):
 * - Layer 1: Three.js render-tree projection of live skill projectiles & FX groups
 *   into NDC screen space (9-zone placement, viewport % coverage, mesh/opacity stats).
 * - Layer 2: WebGL2 3x3 local pixel probe via gl.readPixels:
 *   - Single-pass samples are ALWAYS marked source="unattributed_screen_sample"
 *     (never attributed to an FX behind a white or black wall).
 *   - Only same-camera A/B toggling (FX ON vs FX OFF) can prove pixel ownership:
 *     delta_max >= 12 or delta_luma >= 0.04 -> attribution="pixel_delta_confirmed".
 */
import * as THREE from "three";

const _box = new THREE.Box3();
const _vec = new THREE.Vector3();
const _corners = Array.from({ length: 8 }, () => new THREE.Vector3());

const DELTA_MAX_THRESHOLD = 12;
const DELTA_LUMA_THRESHOLD = 0.04;

function gridZone9(nx, ny) {
  const col = nx < -0.33 ? "L" : (nx > 0.33 ? "R" : "C");
  const row = ny > 0.33 ? "T" : (ny < -0.33 ? "B" : "M");
  return (row === "M" && col === "C") ? "C" : `${row}${col}`;
}

function classifyHue(r, g, b) {
  const rn = r / 255, gn = g / 255, bn = b / 255;
  const max = Math.max(rn, gn, bn);
  const min = Math.min(rn, gn, bn);
  const d = max - min;
  const luma = 0.2126 * rn + 0.7152 * gn + 0.0722 * bn;
  const sat = max > 1e-5 ? d / max : 0;
  if (luma < 0.05) return { luma, sat, hue: "dark" };
  if (sat < 0.14) return { luma, sat, hue: "neutral" };
  let h = 0;
  if (d > 1e-5) {
    if (max === rn) h = ((gn - bn) / d + (gn < bn ? 6 : 0)) * 60;
    else if (max === gn) h = ((bn - rn) / d + 2) * 60;
    else h = ((rn - gn) / d + 4) * 60;
  }
  let hue = "neutral";
  if (h < 18 || h >= 335) hue = "red";
  else if (h < 45) hue = "orange";
  else if (h < 72) hue = "yellow";
  else if (h < 165) hue = "green";
  else if (h < 205) hue = "cyan";
  else if (h < 258) hue = "blue";
  else hue = "purple";
  return { luma, sat, hue };
}

function inspectObject3D(obj) {
  let meshCount = 0;
  let maxOpacity = 0;
  let anyVisible = false;
  obj.traverse((child) => {
    if (!child.visible) return;
    if (child.isMesh || child.isPoints || child.isLine || child.isSprite) {
      meshCount += 1;
      anyVisible = true;
      const mats = Array.isArray(child.material) ? child.material : (child.material ? [child.material] : []);
      for (const m of mats) {
        if (!m) continue;
        const visU = m.uniforms?.visibility?.value;
        const op = typeof visU === "number" ? visU : (typeof m.opacity === "number" ? m.opacity : 1.0);
        if (op > maxOpacity) maxOpacity = op;
      }
    }
  });
  return { meshCount, maxOpacity: Number(maxOpacity.toFixed(2)), anyVisible };
}

function projectBoxToScreen(box, camera) {
  if (box.isEmpty()) return null;
  const min = box.min, max = box.max;
  let idx = 0;
  for (const x of [min.x, max.x]) {
    for (const y of [min.y, max.y]) {
      for (const z of [min.z, max.z]) {
        _corners[idx++].set(x, y, z);
      }
    }
  }
  let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
  let anyInFront = false;
  for (let i = 0; i < 8; i++) {
    const p = _corners[i].clone().applyMatrix4(camera.matrixWorldInverse);
    if (p.z < -camera.near) anyInFront = true;
    const ndc = _corners[i].clone().project(camera);
    if (ndc.z >= -1 && ndc.z <= 1) {
      if (ndc.x < x0) x0 = ndc.x;
      if (ndc.x > x1) x1 = ndc.x;
      if (ndc.y < y0) y0 = ndc.y;
      if (ndc.y > y1) y1 = ndc.y;
    }
  }
  if (!anyInFront || !Number.isFinite(x0)) {
    return { in_frustum: false };
  }
  const cx0 = Math.max(-1, x0), cx1 = Math.min(1, x1);
  const cy0 = Math.max(-1, y0), cy1 = Math.min(1, y1);
  if (cx1 <= cx0 || cy1 <= cy0) {
    return { in_frustum: false };
  }
  const nx = 0.5 * (cx0 + cx1);
  const ny = 0.5 * (cy0 + cy1);
  return {
    in_frustum: true,
    zone: gridZone9(nx, ny),
    cov: [Number(((cx1 - cx0) * 50).toFixed(1)), Number(((cy1 - cy0) * 50).toFixed(1))],
    ndc: [Number(nx.toFixed(3)), Number(ny.toFixed(3))],
  };
}

function samplePatch3x3(gl, width, height, nx, ny) {
  const cx = Math.max(1, Math.min(width - 2, Math.round((nx + 1) * 0.5 * width)));
  const cy = Math.max(1, Math.min(height - 2, Math.round((ny + 1) * 0.5 * height)));
  const buf = new Uint8Array(3 * 3 * 4);
  gl.readPixels(cx - 1, cy - 1, 3, 3, gl.RGBA, gl.UNSIGNED_BYTE, buf);
  let rSum = 0, gSum = 0, bSum = 0, maxLuma = 0;
  for (let i = 0; i < 9; i++) {
    const r = buf[i * 4], g = buf[i * 4 + 1], b = buf[i * 4 + 2];
    rSum += r;
    gSum += g;
    bSum += b;
    const lum = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255;
    if (lum > maxLuma) maxLuma = lum;
  }
  const rAvg = Math.round(rSum / 9);
  const gAvg = Math.round(gSum / 9);
  const bAvg = Math.round(bSum / 9);
  const cls = classifyHue(rAvg, gAvg, bAvg);
  return {
    source: "unattributed_screen_sample",
    rgb: [rAvg, gAvg, bAvg],
    luma: Number(cls.luma.toFixed(3)),
    max_luma: Number(maxLuma.toFixed(3)),
    sat: Number(cls.sat.toFixed(3)),
    hue: cls.hue,
  };
}

/**
 * Capture Layer 1 (Three.js FX render-tree projection) + Layer 2 (WebGL2 3x3 pixel probe
 * with optional same-camera A/B isolation to prove pixel attribution).
 */
export function captureFxSightProbe({
  renderer,
  camera,
  renderFrame,
  projectiles,
  stateProjectiles,
  fxRoots,
  domainDiag = null,
  pixelProbe = true,
  pixelAb = true,
}) {
  const t0 = performance.now();
  camera.updateMatrixWorld(true);

  const projMeta = new Map();
  if (Array.isArray(stateProjectiles)) {
    for (const sp of stateProjectiles) {
      if (sp && sp.id != null) projMeta.set(sp.id, sp);
    }
  }

  // Layer 1: collect active projectiles + FX system roots (keep node refs for optional A/B toggle)
  const items = [];
  const nodeRefs = [];

  if (projectiles && typeof projectiles.entries === "function") {
    for (const [id, entry] of projectiles.entries()) {
      const grp = entry?.group;
      if (!grp || !grp.visible) continue;
      grp.updateMatrixWorld(true);
      _box.setFromObject(grp);
      if (_box.isEmpty()) continue;
      _box.getCenter(_vec);
      const stats = inspectObject3D(grp);
      const proj = projectBoxToScreen(_box, camera);
      const meta = projMeta.get(id);
      items.push({
        id: String(id),
        kind: "projectile",
        skill: meta?.skill ? String(meta.skill) : "unknown",
        world_pos: [Number(_vec.x.toFixed(2)), Number(_vec.y.toFixed(2)), Number(_vec.z.toFixed(2))],
        visible: stats.anyVisible,
        meshes: stats.meshCount,
        max_opacity: stats.maxOpacity,
        ...(proj || { in_frustum: false }),
      });
      nodeRefs.push(grp);
    }
  }

  for (const entry of fxRoots || []) {
    const { kind, root, sharedInstanced = false, instanceStats = null } = entry || {};
    if (!root || !root.visible) continue;
    root.updateMatrixWorld(true);
    _box.setFromObject(root);
    if (_box.isEmpty()) continue;
    _box.getCenter(_vec);
    const stats = inspectObject3D(root);
    if (!stats.anyVisible || stats.meshCount === 0) continue;
    const proj = projectBoxToScreen(_box, camera);
    items.push({
      id: kind,
      kind,
      skill: kind,
      world_pos: [Number(_vec.x.toFixed(2)), Number(_vec.y.toFixed(2)), Number(_vec.z.toFixed(2))],
      visible: stats.anyVisible,
      meshes: stats.meshCount,
      max_opacity: stats.maxOpacity,
      ...(sharedInstanced ? {
        shared_instanced: true,
        attribution_scope: "shared_instanced_batch",
        per_entity_pixel_attribution: false,
      } : {}),
      ...(instanceStats && typeof instanceStats === "object" ? { instance_stats: instanceStats } : {}),
      ...(proj || { in_frustum: false }),
    });
    nodeRefs.push(root);
  }

  // Layer 2: WebGL2 3x3 local pixel probe + strict same-camera A/B attribution
  const pixelReport = { enabled: Boolean(pixelProbe), ab_enabled: Boolean(pixelAb), ok: false };
  if (pixelProbe && renderer) {
    try {
      const gl = renderer.getContext();
      const w = gl?.drawingBufferWidth || renderer.domElement.width || 0;
      const h = gl?.drawingBufferHeight || renderer.domElement.height || 0;
      if (gl && w >= 4 && h >= 4) {
        // Pass 1: render once with ALL FX visible and capture every baseline sample
        // before toggling any individual node, so earlier OFF passes cannot pollute
        // later items' ON baselines when FX overlap.
        if (typeof renderFrame === "function") renderFrame();
        pixelReport.crosshair = samplePatch3x3(gl, w, h, 0, 0);
        for (let i = 0; i < items.length; i++) {
          const it = items[i];
          if (!it.in_frustum || !Array.isArray(it.ndc)) continue;
          it.px = samplePatch3x3(gl, w, h, it.ndc[0], it.ndc[1]);
          it.attribution = "unattributed_screen_sample";
        }

        // Pass 2: toggle each FX OFF one at a time against the untouched all-ON baseline.
        let ranAb = false;
        if (pixelAb && typeof renderFrame === "function") {
          for (let i = 0; i < items.length; i++) {
            const it = items[i];
            const node = nodeRefs[i];
            if (!it.px || !node) continue;
            const prevVis = node.visible;
            let pxOff = null;
            try {
              node.visible = false;
              renderFrame();
              ranAb = true;
              pxOff = samplePatch3x3(gl, w, h, it.ndc[0], it.ndc[1]);
            } finally {
              node.visible = prevVis;
            }
            if (pxOff) {
              const pxOn = it.px;
              const dr = pxOn.rgb[0] - pxOff.rgb[0];
              const dg = pxOn.rgb[1] - pxOff.rgb[1];
              const db = pxOn.rgb[2] - pxOff.rgb[2];
              const deltaMax = Math.max(Math.abs(dr), Math.abs(dg), Math.abs(db));
              const deltaLuma = Number(Math.abs(pxOn.luma - pxOff.luma).toFixed(3));
              const confirmed = deltaMax >= DELTA_MAX_THRESHOLD || deltaLuma >= DELTA_LUMA_THRESHOLD;
              it.ab = {
                confirmed,
                delta_rgb: [dr, dg, db],
                delta_max: deltaMax,
                delta_luma: deltaLuma,
              };
              it.attribution = confirmed
                ? (it.shared_instanced ? "shared_batch_pixel_delta_confirmed" : "pixel_delta_confirmed")
                : "no_pixel_change_occluded_or_invisible";
            }
          }
        }
        // Restore framebuffer with all FX visible after any A/B passes
        if (ranAb && typeof renderFrame === "function") {
          renderFrame();
        }
        pixelReport.ok = true;
        pixelReport.buffer = [w, h];
      } else {
        pixelReport.error = "drawing_buffer_unavailable";
      }
    } catch (err) {
      pixelReport.error = String(err?.message || err || "readpixels_failed");
    }
  }

  return {
    layer1_three_fx: items,
    layer2_pixel_probe: pixelReport,
    ...(domainDiag && typeof domainDiag === "object" ? { domain_diag: domainDiag } : {}),
    probe_ms: Number((performance.now() - t0).toFixed(2)),
  };
}
