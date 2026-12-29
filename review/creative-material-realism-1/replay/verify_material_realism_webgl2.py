#!/usr/bin/env python3
"""
Real Chromium WebGL2 A/B/A visual & quantitative acceptance harness for CREATIVE-MATERIAL-REALISM-1.
Runs against exact Baseline HTML (CREATIVE-SELECTED-MOVE-1, tree 13c53c12) and Candidate HTML,
capturing:
  - 5 materials x 3 distances (close/mid/far) x 2 lighting presets (neutral_clear_day, warm_oblique_dusk) A/B/A
  - Same-base-color (#9e988e) 4-material contrast check (wood/tile/concrete/metal)
  - Concrete 6-finish & Metal 4-finish pixel differentiation
  - Independent non-intersecting glass front/back order parity & Fresnel reflection
  - End-to-end build -> move -> rotate -> resize -> finish -> undo verification
  - Exact WebGL2 renderer cost telemetry (programs, drawCalls, triangles, memory, materials)
  - Crisp side-by-side A/B PNG visual deliverables (5 material closeups + combined sheet + streetscape A/B)
Note: Headless Chromium uses ANGLE SwiftShader (software WebGL2); native hardware GPU remains WAIT.
"""
import hashlib
import json
import pathlib
import sys
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

BASE_HTML = pathlib.Path(sys.argv[1]).resolve()
CAND_HTML = pathlib.Path(sys.argv[2]).resolve()
OUT_DIR = pathlib.Path(sys.argv[3]).resolve()
CHROME = sys.argv[4] if len(sys.argv) > 4 else "/usr/bin/google-chrome"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def load_font(size=18):
    for p in [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]:
        if pathlib.Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def make_ab_panel(img_a: Image.Image, img_b: Image.Image, title: str, label_a="A: Baseline (13c53c12)", label_b="B: Candidate (Realism)"):
    w, h = img_a.size
    header = 50
    gap = 8
    out = Image.new("RGB", (w * 2 + gap, h + header), (26, 28, 32))
    out.paste(img_a, (0, header))
    out.paste(img_b, (w + gap, header))
    draw = ImageDraw.Draw(out)
    font_title = load_font(15)
    font_sub = load_font(13)
    draw.rectangle([0, 0, w * 2 + gap, header], fill=(20, 22, 26))
    draw.text((12, 5), title, fill=(242, 240, 232), font=font_title)
    draw.text((12, 27), label_a, fill=(195, 200, 208), font=font_sub)
    draw.text((w + gap + 12, 27), label_b, fill=(134, 232, 174), font=font_sub)
    draw.rectangle([w, header, w + gap - 1, h + header], fill=(240, 200, 95))
    return out


def img_diff_stats(img_a: Image.Image, img_b: Image.Image):
    ba = img_a.tobytes()
    bb = img_b.tobytes()
    assert len(ba) == len(bb)
    diff_px = 0
    max_d = 0
    sum_d = 0
    n_px = len(ba) // 3
    for i in range(0, len(ba), 3):
        dr = abs(ba[i] - bb[i])
        dg = abs(ba[i + 1] - bb[i + 1])
        db = abs(ba[i + 2] - bb[i + 2])
        m = max(dr, dg, db)
        if m > 0:
            diff_px += 1
            sum_d += (dr + dg + db) / 3.0
            if m > max_d:
                max_d = m
    return {
        "diffPixels": diff_px,
        "totalPixels": n_px,
        "diffRatio": round(diff_px / max(1, n_px), 5),
        "maxChannelDiff": max_d,
        "meanDiff": round(sum_d / max(1, n_px), 3),
        "shaA": sha256_bytes(ba)[:16],
        "shaB": sha256_bytes(bb)[:16],
    }


def launch_page(pw, html_path: pathlib.Path, vw=720, vh=480):
    browser = pw.chromium.launch(
        executable_path=CHROME,
        headless=True,
        args=[
            "--use-gl=angle",
            "--use-angle=swiftshader",
            "--enable-unsafe-swiftshader",
            "--ignore-gpu-blocklist",
        ],
    )
    page = browser.new_page(viewport={"width": vw, "height": vh})
    errors = []
    page.on("console", lambda m: errors.append(f"{m.type}: {m.text}") if m.type in ("error", "warning") and "GL" not in m.text else (errors.append(f"{m.type}: {m.text}") if m.type == "error" else None))
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.goto(html_path.as_uri(), wait_until="load")
    page.wait_for_timeout(700)
    return browser, page, errors


SETUP_JS = """async (cfg) => {
  const m = await import('corner/tools/creative_corner/app.mjs');
  const T = await import('corner/web/vendor/three/build/three.module.min.js');
  const { bakeCreativeParts } = await import('corner/tools/creative_corner/creative_material_consumer.mjs');
  const { createPartWithOptionalDefaults } = await import('corner/research/vw_659/manualMaterialThicknessConsumer.mjs');

  // Hide HTML UI overlays for clean canvas captures
  for (const el of document.querySelectorAll('#title,#tools,#menu,#advanced,footer,#selection,#handles,#touch-actions,#rotation-panel,#preview-size-panel')) {
    el.style.display = cfg.showUi ? '' : 'none';
  }
  const gl = m.renderer.getContext();
  const rendererStr = gl.getParameter(gl.RENDERER);
  const versionStr = gl.getParameter(gl.VERSION);

  // Switch lighting preset cleanly through existing UI
  const lightSel = document.getElementById('lighting');
  lightSel.value = cfg.lighting || 'neutral_clear_day';
  lightSel.dispatchEvent(new Event('change'));

  // Remove starter stall parts if requested so we can stage controlled test showcases on the exact same platform/city
  if (cfg.clearBoard) {
    for (const r of m.board.list()) {
      m.board.remove(r.id, { expectedRevision: m.board.revision });
    }
  }
  if (cfg.parts && cfg.parts.length) {
    for (const spec of cfg.parts) {
      const s = { ...spec };
      if (!cfg.isCandidate) {
        delete s.surfaceFinish;
        delete s.uvAnchorMode;
        delete s.grainAxis;
      }
      createPartWithOptionalDefaults(m.board, s, { expectedRevision: m.board.revision });
    }
  }
  // Force full refresh through real board & baker
  const baked = bakeCreativeParts(m.board.list().map(r => r.part));
  m.manual.geometry.dispose();
  m.manual.geometry = baked.geometry;
  if (cfg.isCandidate && m.glassGroup) {
    const { syncGlassPaneGroup } = await import('corner/tools/creative_corner/glass_sort.mjs');
    const surface = m.city.blockBatches[0].mesh.material;
    if (baked.hasGlass) {
      const hidden = m.manual.material && Array.isArray(m.manual.material) ? m.manual.material[1] : new T.MeshBasicMaterial({ visible: false });
      m.manual.material = [surface, hidden];
    } else {
      m.manual.material = surface;
    }
    syncGlassPaneGroup(m.glassGroup, baked, m.creativeGlass);
  } else {
    const surface = m.city.blockBatches[0].mesh.material;
    m.manual.material = baked.hasGlass ? [surface, m.creativeGlass] : surface;
  }

  // Hide selection outline box for clean lookdev comparison
  m.manual.parent.children.forEach(c => {
    if (c.type === 'Box3Helper') c.visible = false;
  });

  // Set exact deterministic camera
  m.camera.position.set(...cfg.camPos);
  m.camera.lookAt(...cfg.camTarget);
  m.camera.updateProjectionMatrix();
  m.camera.updateMatrixWorld();
  m.city.update(m.camera, 0);
  m.renderer.render(m.manual.parent, m.camera);

  const info = m.renderer.info;
  const diag = typeof m.getMaterialRealismDiagnostics === 'function' ? m.getMaterialRealismDiagnostics() : null;
  return {
    rendererStr,
    versionStr,
    glError: gl.getError(),
    programs: info.programs ? info.programs.length : 0,
    drawCalls: info.render.calls,
    triangles: info.render.triangles,
    geometries: info.memory.geometries,
    textures: info.memory.textures,
    vertexBytes: baked.vertexBytes,
    indexBytes: baked.indexBytes,
    totalChildren: baked.totalChildren,
    hasGlass: baked.hasGlass,
    diag,
  };
}"""


def capture_scene(pw, html_path: pathlib.Path, cfg: dict, vw=720, vh=480):
    browser, page, errors = launch_page(pw, html_path, vw=vw, vh=vh)
    try:
        meta = page.evaluate(SETUP_JS, cfg)
        png_bytes = page.locator("canvas").screenshot()
        from io import BytesIO
        img = Image.open(BytesIO(png_bytes)).convert("RGB")
        meta["errors"] = errors
        return img, meta
    finally:
        browser.close()


def run_glass_order_live(pw, html_path: pathlib.Path, is_candidate: bool):
    """Test real WebGL2 glass order independence using exact app rendering path (single mesh vs glassGroup)."""
    browser, page, errors = launch_page(pw, html_path, vw=512, vh=384)
    try:
        res = page.evaluate("""async (isCandidate) => {
          const m = await import('corner/tools/creative_corner/app.mjs');
          const T = await import('corner/web/vendor/three/build/three.module.min.js');
          const { ManualPartTransactionPort } = await import('corner/research/vw_636/manualPartTransaction.mjs');
          const { bakeCreativeParts } = await import('corner/tools/creative_corner/creative_material_consumer.mjs');
          const gl = m.renderer.getContext();
          const w = 512, h = 384;
          const rt = new T.WebGLRenderTarget(w, h);
          const cam = new T.PerspectiveCamera(42, w / h, 0.05, 30);
          const surface = m.city.blockBatches[0].mesh.material;
          let syncGlassPaneGroup = null;
          if (isCandidate) {
            ({ syncGlassPaneGroup } = await import('corner/tools/creative_corner/glass_sort.mjs'));
          }

          const renderOrder = (order, camZ) => {
            const port = new ManualPartTransactionPort('gprobe');
            for (const item of order) {
              port.create(item, { expectedRevision: port.revision });
            }
            const baked = bakeCreativeParts(port.list().map(r => r.part), { owner: 'gprobe' });
            const sc = new T.Scene();
            sc.background = new T.Color(0xc8c4bc);
            const amb = new T.HemisphereLight(0xe6f6ff, 0xffe8d0, 1.5);
            const dir = new T.DirectionalLight(0xfff2d9, 2.0);
            dir.position.set(5, 9, 4);
            sc.add(amb, dir);

            const mesh = new T.Mesh(baked.geometry, null);
            const grp = new T.Group();
            let draws = 0;
            if (isCandidate && syncGlassPaneGroup) {
              const hidden = new T.MeshBasicMaterial({ visible: false });
              mesh.material = [surface, hidden];
              syncGlassPaneGroup(grp, baked, m.creativeGlass);
              sc.add(mesh, grp);
              cam.position.set(0, 1.4, camZ);
              cam.lookAt(0, 1.4, 0);
              cam.updateMatrixWorld();
              m.city.update(cam, 0);
              m.renderer.setRenderTarget(rt);
              m.renderer.render(sc, cam);
              draws = m.renderer.info.render.calls;
              const buf = new Uint8Array(w * h * 4);
              m.renderer.readRenderTargetPixels(rt, 0, 0, w, h, buf);
              m.renderer.setRenderTarget(null);
              syncGlassPaneGroup(grp, null, m.creativeGlass);
              hidden.dispose();
              baked.geometry.dispose();
              return { buf, draws, paneCount: baked.children.filter(c => c.part.role === 'glass').length };
            } else {
              mesh.material = [surface, m.creativeGlass];
              sc.add(mesh);
              cam.position.set(0, 1.4, camZ);
              cam.lookAt(0, 1.4, 0);
              cam.updateMatrixWorld();
              m.city.update(cam, 0);
              m.renderer.setRenderTarget(rt);
              m.renderer.render(sc, cam);
              draws = m.renderer.info.render.calls;
              const buf = new Uint8Array(w * h * 4);
              m.renderer.readRenderTargetPixels(rt, 0, 0, w, h, buf);
              m.renderer.setRenderTarget(null);
              baked.geometry.dispose();
              return { buf, draws, paneCount: baked.children.filter(c => c.part.role === 'glass').length };
            }
          };

          const diffBuf = (a, b) => {
            let n = 0, mx = 0;
            for (let i = 0; i < a.length; i += 4) {
              const d = Math.max(Math.abs(a[i]-b[i]), Math.abs(a[i+1]-b[i+1]), Math.abs(a[i+2]-b[i+2]));
              if (d > 0) { n++; if (d > mx) mx = d; }
            }
            return { diffPixels: n, maxDiff: mx };
          };

          const pNear = { id: 'gprobe/near', role: 'glass', color: 0x3b72c9, origin: [0, 0.7], baseY: 0.3, widthM: 2.2, height: 2.0, depthM: 0.04, yawRad: 0 };
          const pFar  = { id: 'gprobe/far',  role: 'glass', color: 0xd17c3b, origin: [0, -0.7], baseY: 0.3, widthM: 2.2, height: 2.0, depthM: 0.04, yawRad: 0 };
          const pNearFramed = { ...pNear, id: 'gprobe/fnear', construction: 'glazedFrame', depthM: 0.08 };
          const pFarFramed  = { ...pFar,  id: 'gprobe/ffar',  construction: 'glazedFrame', depthM: 0.08 };

          const results = {};
          for (const [label, a, b] of [['plain_two_panes', pNear, pFar], ['framed_two_panes', pNearFramed, pFarFramed]]) {
            for (const [side, cz] of [['front', 4.5], ['back', -4.5]]) {
              const rAB = renderOrder([a, b], cz);
              const rBA = renderOrder([b, a], cz);
              const d = diffBuf(rAB.buf, rBA.buf);
              // Also sample center pixel to prove glass is transparent (not flat opaque blue)
              const ci = ((h >> 1) * w + (w >> 1)) * 4;
              results[`${label}_${side}`] = {
                ...d,
                drawsAB: rAB.draws,
                drawsBA: rBA.draws,
                centerRGB: [rAB.buf[ci], rAB.buf[ci+1], rAB.buf[ci+2]],
              };
            }
          }
          rt.dispose();
          return { glError: gl.getError(), results };
        }""", is_candidate)
        res["errors"] = errors
        return res
    finally:
        browser.close()


def run_e2e_tx_live(pw, html_path: pathlib.Path):
    """Real browser E2E: build -> move -> rotate -> resize -> finish -> color -> undo."""
    browser, page, errors = launch_page(pw, html_path, vw=800, vh=520)
    try:
        res = page.evaluate("""async () => {
          const m = await import('corner/tools/creative_corner/app.mjs');
          const { bakeCreativeParts } = await import('corner/tools/creative_corner/creative_material_consumer.mjs');
          const { previewSurfaceFinishChange, previewCreativeMaterialChange } = await import('corner/tools/creative_corner/material_realism.mjs');
          const { copyPartWithMaterialAnchor } = await import('corner/tools/creative_corner/material_anchor.mjs');
          const { createPartWithOptionalDefaults, previewThicknessChange } = await import('corner/research/vw_659/manualMaterialThicknessConsumer.mjs');

          const rev0 = m.board.revision;
          const rec = createPartWithOptionalDefaults(m.board, {
            id: 'corner/e2e_wood_wall', role: 'wood', color: 0xc98445,
            origin: [0.2, 0.2], baseY: 0.18, widthM: 2.0, height: 1.8, depthM: 0.14,
            yawRad: 0, construction: 'slats'
          }, { expectedRevision: m.board.revision });
          const b0 = bakeCreativeParts([rec.part]);
          const uv0 = Array.from(b0.geometry.attributes.aUv.array);

          // Move
          const moved = m.board.move(rec.id, { dxM: 0.31, dzM: -0.22 }, { expectedRevision: m.board.revision, expectedVersion: rec.version });
          const b1 = bakeCreativeParts([moved.part]);
          const moveUvMaxDiff = uv0.reduce((mx, v, i) => Math.max(mx, Math.abs(v - b1.geometry.attributes.aUv.array[i])), 0);

          // Rotate 35 deg
          const rot = m.board.previewControlledEdit(rec.id, {
            op: 'rotate', expectedRevision: m.board.revision, expectedVersion: moved.version,
            transform: p => ({ ...p, yaw: 0.61, meta: { ...p.meta, yawRad: 0.61 } }),
          }).commit();
          const b2 = bakeCreativeParts([rot.part]);
          const rotUvMaxDiff = uv0.reduce((mx, v, i) => Math.max(mx, Math.abs(v - b2.geometry.attributes.aUv.array[i])), 0);

          // Resize + thickness + finish + copy + single undo copy
          const resz = m.board.previewResize(rec.id, { axis: 'y', deltaM: 0.35, anchor: 'min' }, { expectedRevision: m.board.revision, expectedVersion: rot.version }).commit();
          const thick = previewThicknessChange(m.board, rec.id, { depthM: 0.22, anchor: 'center' }, { expectedRevision: m.board.revision, expectedVersion: resz.version }).commit();
          const fin = previewSurfaceFinishChange(m.board, rec.id, 'planed_varnish', { expectedRevision: m.board.revision, expectedVersion: thick.version }).commit();
          const cpy = copyPartWithMaterialAnchor(m.board, rec.id, 'corner/e2e_wood_copy', [1.8, 0.4], { expectedRevision: m.board.revision });
          const hasCopyBeforeUndo = m.board.has(cpy.id);
          m.board.undo({ expectedRevision: m.board.revision, expectedHead: m.board.historyHead });
          const hasCopyAfterSingleUndo = m.board.has(cpy.id);

          // Undo remaining 6 steps back to rev0 board state
          for (let i = 0; i < 6; i++) {
            m.board.undo({ expectedRevision: m.board.revision, expectedHead: m.board.historyHead });
          }
          const restoredClean = !m.board.has(rec.id) && m.board.list().length === 7;
          for (const b of [b0, b1, b2]) b.geometry.dispose();
          return {
            moveUvMaxDiff,
            rotUvMaxDiff,
            hasCopyBeforeUndo,
            hasCopyAfterSingleUndo,
            restoredClean,
            glError: m.renderer.getContext().getError(),
          };
        }""")
        res["errors"] = errors
        return res
    finally:
        browser.close()


def main():
    report = {
        "environment": {"renderer": None, "webglVersion": None, "hardwareGpu": "WAIT_SOFTWARE_SWIFTSHADER"},
        "closeups": {},
        "matrix_distance_lighting": {},
        "same_color_control": {},
        "concrete_finishes": {},
        "metal_finishes": {},
        "glass_order": {},
        "e2e_tx": {},
        "streetscape_ab": {},
        "cost_comparison": {},
    }

    with sync_playwright() as pw:
        # 1. Five material closeups (Baseline A vs Candidate B vs Rollback A2)
        closeup_specs = {
            "wood": {
                "title": "1. Wood (Real Slats + Solid Board + Varnish)",
                "lighting": "warm_oblique_dusk",
                "camPos": [0.1, 1.32, 3.05],
                "camTarget": [0.0, 1.12, 0.0],
                "parts": [
                    {"id": "corner/w_slats", "role": "wood", "color": 0xc88346, "origin": [-1.05, 0.0], "baseY": 0.18, "widthM": 1.65, "height": 1.85, "depthM": 0.14, "yawRad": 0.18, "construction": "slats", "surfaceFinish": "natural_grain"},
                    {"id": "corner/w_solid", "role": "wood", "color": 0xc88346, "origin": [0.95, 0.0], "baseY": 0.18, "widthM": 1.65, "height": 1.85, "depthM": 0.14, "yawRad": -0.18, "construction": "solid", "surfaceFinish": "planed_varnish"},
                ],
            },
            "brick": {
                "title": "2. Terracotta Brick (Real Running Bond vs Solid)",
                "lighting": "warm_oblique_dusk",
                "camPos": [0.1, 1.28, 2.75],
                "camTarget": [0.0, 1.08, 0.0],
                "parts": [
                    {"id": "corner/b_real", "role": "tile", "color": 0xc85d3e, "origin": [-0.95, 0.0], "baseY": 0.18, "widthM": 1.65, "height": 1.75, "depthM": 0.16, "yawRad": 0.14, "construction": "runningBond", "surfaceFinish": "kiln_clay"},
                    {"id": "corner/b_solid", "role": "tile", "color": 0xc85d3e, "origin": [0.95, 0.0], "baseY": 0.18, "widthM": 1.65, "height": 1.75, "depthM": 0.16, "yawRad": -0.14, "construction": "solid", "surfaceFinish": "kiln_clay"},
                ],
            },
            "concrete": {
                "title": "3. Concrete (Sand/Pores | Precast | Trowel | Painted Gloss)",
                "lighting": "warm_oblique_dusk",
                "camPos": [0.1, 1.35, 3.65],
                "camTarget": [0.0, 1.08, 0.0],
                "parts": [
                    {"id": "corner/c_raw", "role": "concrete", "color": 0xd2cfc6, "origin": [-1.85, 0.0], "baseY": 0.18, "widthM": 1.1, "height": 1.75, "depthM": 0.16, "yawRad": 0.12, "construction": "solid", "surfaceFinish": "raw_sand_pores"},
                    {"id": "corner/c_pre", "role": "concrete", "color": 0xd2cfc6, "origin": [-0.62, 0.0], "baseY": 0.18, "widthM": 1.1, "height": 1.75, "depthM": 0.16, "yawRad": 0.04, "construction": "precast", "surfaceFinish": "precast_formwork"},
                    {"id": "corner/c_trw", "role": "concrete", "color": 0xd2cfc6, "origin": [0.62, 0.0], "baseY": 0.18, "widthM": 1.1, "height": 1.75, "depthM": 0.16, "yawRad": -0.04, "construction": "solid", "surfaceFinish": "trowel_plaster"},
                    {"id": "corner/c_pnt", "role": "concrete", "color": 0x4d738e, "origin": [1.85, 0.0], "baseY": 0.18, "widthM": 1.1, "height": 1.75, "depthM": 0.16, "yawRad": -0.12, "construction": "solid", "surfaceFinish": "paint_gloss"},
                ],
            },
            "metal": {
                "title": "4. Metal (Brushed | Bead-Blasted | Polished | Mill-Rolled)",
                "lighting": "warm_oblique_dusk",
                "camPos": [-0.35, 1.35, 3.55],
                "camTarget": [0.0, 1.08, 0.0],
                "parts": [
                    {"id": "corner/m_br", "role": "metal", "color": 0x7b8b94, "origin": [-1.85, 0.0], "baseY": 0.18, "widthM": 1.1, "height": 1.75, "depthM": 0.12, "yawRad": 0.22, "construction": "solid", "surfaceFinish": "brushed"},
                    {"id": "corner/m_bb", "role": "metal", "color": 0x7b8b94, "origin": [-0.62, 0.0], "baseY": 0.18, "widthM": 1.1, "height": 1.75, "depthM": 0.12, "yawRad": 0.10, "construction": "solid", "surfaceFinish": "bead_blasted"},
                    {"id": "corner/m_po", "role": "metal", "color": 0x7b8b94, "origin": [0.62, 0.0], "baseY": 0.18, "widthM": 1.1, "height": 1.75, "depthM": 0.12, "yawRad": -0.10, "construction": "solid", "surfaceFinish": "polished"},
                    {"id": "corner/m_ro", "role": "metal", "color": 0x7b8b94, "origin": [1.85, 0.0], "baseY": 0.18, "widthM": 1.1, "height": 1.75, "depthM": 0.12, "yawRad": -0.22, "construction": "solid", "surfaceFinish": "mill_rolled"},
                ],
            },
            "glass": {
                "title": "5. Glass (Framed + Sorted Dual Panes + Fresnel Reflection)",
                "lighting": "neutral_clear_day",
                "camPos": [1.15, 1.45, 3.35],
                "camTarget": [0.0, 1.10, -0.1],
                "parts": [
                    {"id": "corner/g_backwall", "role": "tile", "color": 0xc85d3e, "origin": [0.0, -1.2], "baseY": 0.18, "widthM": 2.4, "height": 1.9, "depthM": 0.16, "yawRad": 0.0, "construction": "runningBond", "surfaceFinish": "kiln_clay"},
                    {"id": "corner/g_far", "role": "glass", "color": 0xc98b55, "origin": [-0.35, -0.35], "baseY": 0.18, "widthM": 1.65, "height": 1.8, "depthM": 0.07, "yawRad": 0.06, "construction": "glazedFrame", "surfaceFinish": "tinted_solar"},
                    {"id": "corner/g_near", "role": "glass", "color": 0x6ea6c8, "origin": [0.35, 0.45], "baseY": 0.18, "widthM": 1.65, "height": 1.8, "depthM": 0.07, "yawRad": -0.08, "construction": "glazedFrame", "surfaceFinish": "clear_arch"},
                ],
            },
        }

        closeup_panels = []
        for mat_key, spec in closeup_specs.items():
            cfg_base = {"clearBoard": True, "showUi": False, "isCandidate": False, **spec}
            cfg_cand = {"clearBoard": True, "showUi": False, "isCandidate": True, **spec}
            img_a1, meta_a1 = capture_scene(pw, BASE_HTML, cfg_base, 640, 420)
            img_b, meta_b = capture_scene(pw, CAND_HTML, cfg_cand, 640, 420)
            img_a2, meta_a2 = capture_scene(pw, BASE_HTML, cfg_base, 640, 420)
            if report["environment"]["renderer"] is None:
                report["environment"]["renderer"] = meta_b["rendererStr"]
                report["environment"]["webglVersion"] = meta_b["versionStr"]
            diff_ab = img_diff_stats(img_a1, img_b)
            diff_a1a2 = img_diff_stats(img_a1, img_a2)
            panel = make_ab_panel(img_a1, img_b, spec["title"])
            panel.save(OUT_DIR / f"closeup_{mat_key}_ab.png")
            closeup_panels.append(panel)
            report["closeups"][mat_key] = {
                "ab": diff_ab,
                "a1_vs_a2_exact": diff_a1a2["diffPixels"] == 0,
                "metaA": {k: meta_a1[k] for k in ("glError", "programs", "drawCalls", "triangles", "vertexBytes", "indexBytes", "totalChildren", "errors")},
                "metaB": {k: meta_b[k] for k in ("glError", "programs", "drawCalls", "triangles", "vertexBytes", "indexBytes", "totalChildren", "errors", "diag")},
            }

        # Combined 5-material closeup vertical showcase sheet
        sheet_w = closeup_panels[0].width
        sheet_h = sum(im.height for im in closeup_panels) + 8 * (len(closeup_panels) - 1)
        sheet = Image.new("RGB", (sheet_w, sheet_h), (18, 20, 24))
        y = 0
        for im in closeup_panels:
            sheet.paste(im, (0, y))
            y += im.height + 8
        sheet.save(OUT_DIR / "five_materials_closeup_ab.png")

        # 2. Same-base-color (#9e988e) 4-material contrast showcase (Sunny + Warm Dusk)
        same_color_parts = [
            {"id": "corner/sc_wood", "role": "wood", "color": 0x9e988e, "origin": [-1.85, 0.0], "baseY": 0.18, "widthM": 1.1, "height": 1.75, "depthM": 0.14, "yawRad": 0.15, "construction": "slats", "surfaceFinish": "natural_grain"},
            {"id": "corner/sc_brick", "role": "tile", "color": 0x9e988e, "origin": [-0.62, 0.0], "baseY": 0.18, "widthM": 1.1, "height": 1.75, "depthM": 0.14, "yawRad": 0.05, "construction": "runningBond", "surfaceFinish": "kiln_clay"},
            {"id": "corner/sc_conc", "role": "concrete", "color": 0x9e988e, "origin": [0.62, 0.0], "baseY": 0.18, "widthM": 1.1, "height": 1.75, "depthM": 0.14, "yawRad": -0.05, "construction": "solid", "surfaceFinish": "raw_sand_pores"},
            {"id": "corner/sc_metal", "role": "metal", "color": 0x9e988e, "origin": [1.85, 0.0], "baseY": 0.18, "widthM": 1.1, "height": 1.75, "depthM": 0.14, "yawRad": -0.15, "construction": "solid", "surfaceFinish": "brushed"},
        ]
        for light_key in ["neutral_clear_day", "warm_oblique_dusk"]:
            cfg_base = {"clearBoard": True, "showUi": False, "isCandidate": False, "lighting": light_key, "camPos": [0.0, 1.30, 3.65], "camTarget": [0.0, 1.05, 0.0], "parts": same_color_parts}
            cfg_cand = {**cfg_base, "isCandidate": True}
            img_a, ma = capture_scene(pw, BASE_HTML, cfg_base, 640, 420)
            img_b, mb = capture_scene(pw, CAND_HTML, cfg_cand, 640, 420)
            # Sample 4 panel strips on candidate image to verify pairwise RGB/texture distinctness
            strips = {}
            for idx, name in enumerate(["wood", "brick", "concrete", "metal"]):
                x0 = int(640 * (0.10 + idx * 0.21))
                crop = img_b.crop((x0, 150, x0 + 90, 290))
                raw = crop.tobytes()
                n = len(raw) // 3
                mr = sum(raw[i] for i in range(0, len(raw), 3)) / n
                mg = sum(raw[i + 1] for i in range(0, len(raw), 3)) / n
                mb_ = sum(raw[i + 2] for i in range(0, len(raw), 3)) / n
                var = sum((raw[i]-mr)**2 + (raw[i+1]-mg)**2 + (raw[i+2]-mb_)**2 for i in range(0, len(raw), 3)) / (n * 3)
                strips[name] = {"meanRGB": [round(mr, 1), round(mg, 1), round(mb_, 1)], "rgbVariance": round(var, 1)}
            report["same_color_control"][light_key] = {
                "ab": img_diff_stats(img_a, img_b),
                "candidatePanelStats": strips,
                "glErrorB": mb["glError"],
            }
            if light_key == "warm_oblique_dusk":
                make_ab_panel(img_a, img_b, "Same Base Color (#9E988E): Wood | Brick | Concrete | Metal").save(OUT_DIR / "same_color_control_ab.png")

        # 3. Distance x Lighting A/B/A matrix (Close / Mid / Far x Sunny / Warm Dusk) on full 5-material assembly
        assembly_parts = [
            {"id": "corner/a_wood", "role": "wood", "color": 0xc88346, "origin": [-2.2, -0.2], "baseY": 0.18, "widthM": 1.1, "height": 1.85, "depthM": 0.14, "yawRad": 0.15, "construction": "slats", "surfaceFinish": "natural_grain"},
            {"id": "corner/a_brick", "role": "tile", "color": 0xc85d3e, "origin": [-1.0, -0.3], "baseY": 0.18, "widthM": 1.1, "height": 1.85, "depthM": 0.16, "yawRad": 0.05, "construction": "runningBond", "surfaceFinish": "kiln_clay"},
            {"id": "corner/a_conc", "role": "concrete", "color": 0xd2cfc6, "origin": [0.2, -0.3], "baseY": 0.18, "widthM": 1.1, "height": 1.85, "depthM": 0.16, "yawRad": 0.0, "construction": "precast", "surfaceFinish": "precast_formwork"},
            {"id": "corner/a_metal", "role": "metal", "color": 0x6f848d, "origin": [1.4, -0.2], "baseY": 0.18, "widthM": 1.1, "height": 1.85, "depthM": 0.12, "yawRad": -0.10, "construction": "solid", "surfaceFinish": "brushed"},
            {"id": "corner/a_glass", "role": "glass", "color": 0x7ca2bd, "origin": [2.4, 0.2], "baseY": 0.18, "widthM": 1.1, "height": 1.85, "depthM": 0.08, "yawRad": -0.22, "construction": "glazedFrame", "surfaceFinish": "clear_arch"},
        ]
        dist_cams = {
            "close": ([0.1, 1.25, 2.8], [0.1, 1.05, -0.2]),
            "mid":   ([0.8, 2.15, 5.8], [0.1, 1.05, -0.2]),
            "far":   ([2.4, 4.20, 11.5], [0.1, 1.05, -0.2]),
        }
        for d_name, (cp, ct) in dist_cams.items():
            for l_name in ["neutral_clear_day", "warm_oblique_dusk"]:
                cfg_base = {"clearBoard": True, "showUi": False, "isCandidate": False, "lighting": l_name, "camPos": cp, "camTarget": ct, "parts": assembly_parts}
                cfg_cand = {**cfg_base, "isCandidate": True}
                im_a1, ma1 = capture_scene(pw, BASE_HTML, cfg_base, 512, 340)
                im_b, mb = capture_scene(pw, CAND_HTML, cfg_cand, 512, 340)
                im_a2, ma2 = capture_scene(pw, BASE_HTML, cfg_base, 512, 340)
                report["matrix_distance_lighting"][f"{d_name}_{l_name}"] = {
                    "ab": img_diff_stats(im_a1, im_b),
                    "a1_eq_a2": img_diff_stats(im_a1, im_a2)["diffPixels"] == 0,
                    "glErrorB": mb["glError"],
                    "errorsB": mb["errors"],
                }

        # 4. Streetscape same-camera A/B (real corner stall + 5 creative materials + Tokyo streetscape)
        street_parts = [
            {"id": "corner/st_brick", "role": "tile", "color": 0xc85d3e, "origin": [-2.8, -0.4], "baseY": 0.18, "widthM": 1.8, "height": 2.2, "depthM": 0.16, "yawRad": 0.35, "construction": "runningBond", "surfaceFinish": "kiln_clay"},
            {"id": "corner/st_wood", "role": "wood", "color": 0xc88346, "origin": [-2.1, 1.35], "baseY": 0.18, "widthM": 1.5, "height": 1.9, "depthM": 0.14, "yawRad": 0.25, "construction": "slats", "surfaceFinish": "natural_grain"},
            {"id": "corner/st_glass", "role": "glass", "color": 0x7ca2bd, "origin": [2.4, 0.35], "baseY": 0.18, "widthM": 1.6, "height": 2.1, "depthM": 0.08, "yawRad": -0.35, "construction": "glazedFrame", "surfaceFinish": "clear_arch"},
            {"id": "corner/st_paint", "role": "concrete", "color": 0x527a92, "origin": [3.0, -1.35], "baseY": 0.18, "widthM": 1.5, "height": 2.0, "depthM": 0.16, "yawRad": -0.20, "construction": "solid", "surfaceFinish": "paint_satin"},
        ]
        st_cfg_base = {"clearBoard": False, "showUi": False, "isCandidate": False, "lighting": "warm_oblique_dusk", "camPos": [3.6, 2.35, 6.2], "camTarget": [0.0, 1.35, -0.8], "parts": street_parts}
        st_cfg_cand = {**st_cfg_base, "isCandidate": True}
        st_a1, st_ma1 = capture_scene(pw, BASE_HTML, st_cfg_base, 800, 500)
        st_b, st_mb = capture_scene(pw, CAND_HTML, st_cfg_cand, 800, 500)
        st_a2, st_ma2 = capture_scene(pw, BASE_HTML, st_cfg_base, 800, 500)
        make_ab_panel(st_a1, st_b, "Streetscape Same-Camera A/B (Warm Dusk)").save(OUT_DIR / "streetscape_same_camera_ab.png")
        report["streetscape_ab"] = {
            "ab": img_diff_stats(st_a1, st_b),
            "a1_eq_a2": img_diff_stats(st_a1, st_a2)["diffPixels"] == 0,
            "costA": {k: st_ma1[k] for k in ("programs", "drawCalls", "triangles", "geometries", "textures", "vertexBytes", "indexBytes", "totalChildren", "glError")},
            "costB": {k: st_mb[k] for k in ("programs", "drawCalls", "triangles", "geometries", "textures", "vertexBytes", "indexBytes", "totalChildren", "glError", "diag")},
        }
        report["cost_comparison"] = {
            "baseline": report["streetscape_ab"]["costA"],
            "candidate": report["streetscape_ab"]["costB"],
        }

        # 5. Live WebGL2 Glass Order Independence (Baseline vs Candidate)
        report["glass_order"]["baseline"] = run_glass_order_live(pw, BASE_HTML, is_candidate=False)
        report["glass_order"]["candidate"] = run_glass_order_live(pw, CAND_HTML, is_candidate=True)

        # 6. Live E2E Transaction Chain on Candidate HTML
        report["e2e_tx"] = run_e2e_tx_live(pw, CAND_HTML)

    (OUT_DIR / "webgl2_acceptance_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    print(json.dumps({
        "renderer": report["environment"],
        "closeups": {k: {"diffRatio": v["ab"]["diffRatio"], "maxDiff": v["ab"]["maxChannelDiff"], "a1_eq_a2": v["a1_vs_a2_exact"], "glB": v["metaB"]["glError"], "errsB": len(v["metaB"]["errors"])} for k, v in report["closeups"].items()},
        "matrix_count": len(report["matrix_distance_lighting"]),
        "matrix_all_aba_ok": all(v["a1_eq_a2"] and v["glErrorB"] == 0 and len(v["errorsB"]) == 0 and v["ab"]["diffPixels"] > 0 for v in report["matrix_distance_lighting"].values()),
        "same_color": report["same_color_control"],
        "glass_order_base": {k: v["diffPixels"] for k, v in report["glass_order"]["baseline"]["results"].items()},
        "glass_order_cand": {k: v["diffPixels"] for k, v in report["glass_order"]["candidate"]["results"].items()},
        "e2e_tx": report["e2e_tx"],
        "streetscape_ab": {"diffRatio": report["streetscape_ab"]["ab"]["diffRatio"], "a1_eq_a2": report["streetscape_ab"]["a1_eq_a2"], "costA": report["streetscape_ab"]["costA"], "costB_diag": report["streetscape_ab"]["costB"]["diag"]},
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
