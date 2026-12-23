"""Optional browser QA. Start engine/web_bridge.py first, then run this with
--base-url http://127.0.0.1:8765 . No external art, packet injection or image mocks.
Requires Playwright Chromium, Pillow and NumPy. No evidence goes into the repo.
"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import tempfile

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright


GPU_PARITY = r"""async () => {
  const {NightLightField,NIGHT_LIGHT_FIELD_GLSL}=await import('/night_light_field.js');
  const canvas=document.createElement('canvas');canvas.width=canvas.height=1;
  const gl=canvas.getContext('webgl',{antialias:false,alpha:false});
  const f=new NightLightField({enabled:true,emitters:[{x:6,z:2,r:.2,g:.8,b:.3,radius:28}]});
  f.updateFocus(0,0);
  function shader(type,text){const s=gl.createShader(type);gl.shaderSource(s,text);gl.compileShader(s);
    if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));return s;}
  const p=gl.createProgram();
  gl.attachShader(p,shader(gl.VERTEX_SHADER,'attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}'));
  gl.attachShader(p,shader(gl.FRAGMENT_SHADER,'precision highp float;\n'+NIGHT_LIGHT_FIELD_GLSL+
    'uniform vec4 q;void main(){gl_FragColor=vec4(sampleNightLightField(q.xyz,vec3(0.,q.w,0.),0.),1.);}'));
  gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p));gl.useProgram(p);
  const a=gl.getAttribLocation(p,'a'), b=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,b);
  gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,3,-1,-1,3]),gl.STATIC_DRAW);
  gl.vertexAttribPointer(a,2,gl.FLOAT,false,0,0);gl.enableVertexAttribArray(a);
  const t=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,t);
  for(const name of [gl.TEXTURE_MIN_FILTER,gl.TEXTURE_MAG_FILTER])gl.texParameteri(gl.TEXTURE_2D,name,gl.LINEAR);
  for(const name of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(gl.TEXTURE_2D,name,gl.CLAMP_TO_EDGE);
  gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,f.windowGridSize,f.windowGridSize,0,gl.RGBA,gl.UNSIGNED_BYTE,f.windowData);
  gl.disable(gl.DITHER);
  for(const [name,val] of Object.entries(f.getUniforms())){
    const loc=gl.getUniformLocation(p,name);
    if(val.length===3)gl.uniform3fv(loc,val);else gl.uniform4fv(loc,val);
  }
  const q=gl.getUniformLocation(p,'q'), pixels=new Uint8Array(4);
  const cases=[[0,0,0,1],[1.63,.53,2.75,1],[-9.19,1,2.22,0],[8.36,5.27,7.44,-.9],
      [17.51,3,-8.41,1],[52.82,0,17.8,1],[65,0,5,1],[300,0,3,1]];
  const rows=cases.map(v=>{gl.uniform4fv(q,v);gl.drawArrays(gl.TRIANGLES,0,3);
    gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixels);
    const gpu=Array.from(pixels.slice(0,3)), cpu=f.sampleWorld(...v).map(s=>Math.round(255*s));
    return {v,gpu,cpu,err:Math.max(...gpu.map((s,i)=>Math.abs(s-cpu[i])))};});
  const error=gl.getError();gl.getExtension('WEBGL_lose_context')?.loseContext();
  return {rows,error,max_error:Math.max(...rows.map(r=>r.err))};
}
"""

VIEWS = (
    ("crossing", (-10, 3, 4), (3, 1, -15)),
    ("storefront", (-10, 3, -14), (-25, 2, -39)),
    ("magnet", (21, 6, -12), (34, 4, -45)),
    ("sky-control", (0, 300, 0), (0, 1000, 1)),
)


def select_ward(page, base, enabled=None):
    page.goto(base.rstrip("/") + "/playtest?diag=1" + ("" if enabled is None else f"&nightLight={int(enabled)}"),
              wait_until="domcontentloaded")
    page.locator("#match button").click(no_wait_after=True)
    page.wait_for_function("""window.__ANIME_ARENA__?.ready &&
      __ANIME_ARENA__.diagnostics.shibuyaWard?.ready &&
      __ANIME_ARENA__.diagnostics.vectorEngine.envTotal > 1000""", timeout=160000)


def capture(args):
    out = Path(tempfile.mkdtemp(prefix="ward-night-", dir=args.out_parent))
    report = {"views": [], "out_dir": str(out.resolve()), "renderer": None}
    errors = []
    with sync_playwright() as pw:
        flags = (["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
                 if args.software else [])
        browser = pw.chromium.launch(executable_path=args.chromium, args=flags)
        page = browser.new_page(viewport={"width": 512, "height": 288})
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        select_ward(page, args.base_url)
        report["default_url"] = page.url
        page.wait_for_function("__ANIME_ARENA__.nightLightProbe?.(0,0,0)", timeout=30000)
        report["renderer"] = page.evaluate("""()=>{const gl=document.querySelector('canvas').getContext('webgl2');
          const e=gl.getExtension('WEBGL_debug_renderer_info');return gl.getParameter(e?e.UNMASKED_RENDERER_WEBGL:gl.RENDERER)}""")
        report["sampler"]=page.evaluate(GPU_PARITY)
        for name, pos, target in VIEWS:
            # One uninterrupted JS call blocks animation and incoming WS callbacks.
            batch = page.evaluate("""([p,t])=>{const a=__ANIME_ARENA__; a.setCameraView(p,t);
              return [false,true,false].map(on=>{a.nightLightComparison(on);
                return {...a.captureNightLight(),probe:a.nightLightProbe(...p)};});}""", [pos, target])
            imgs = []
            for mode, row in zip(("off","on","restore"), batch):
                png = base64.b64decode(row.pop("png").split(",",1)[1])
                path = out / (name+"-"+mode+".png"); path.write_bytes(png)
                row["sha256"] = hashlib.sha256(png).hexdigest()
                with Image.open(path) as im: imgs.append(np.asarray(im.convert("RGB"),dtype=np.int16))
            diff = np.abs(imgs[0]-imgs[1]).max(axis=-1)
            result={"name":name, "camera":pos, "target":target, "width":diff.shape[1], "height":diff.shape[0],
                    "changed":int((diff>0).sum()), "difference_gte_8":int((diff>=8).sum()),
                    "max":int(diff.max()), "restored":batch[0]["sha256"]==batch[2]["sha256"], "runs":batch}
            report["views"].append(result)
            (out/"report.json").write_text(json.dumps(report,indent=2))
        page.close()
        for enabled in (True, False):
            page=browser.new_page(viewport={"width":480,"height":270})
            urls=[];page.on("request",lambda req:urls.append(req.url))
            select_ward(page,args.base_url,enabled)
            if enabled:
                page.wait_for_function("__ANIME_ARENA__.nightLightProbe?.(0,0,0)?.active", timeout=30000)
            mode="explicit_on" if enabled else "explicit_off"
            report[mode]={"url":page.url,"night_module_requests":[u for u in urls if "night_light" in u],
                          "has_probe":page.evaluate("typeof __ANIME_ARENA__.nightLightProbe !== 'undefined'")}
            page.close()
        browser.close()
    report["errors"]=errors
    def flag(url):
        return parse_qs(urlsplit(url).query).get("nightLight")
    route_pass=(flag(report["default_url"]) is None
                and flag(report["explicit_on"]["url"])==["1"]
                and report["explicit_on"]["has_probe"] and bool(report["explicit_on"]["night_module_requests"])
                and flag(report["explicit_off"]["url"])==["0"]
                and not report["explicit_off"]["has_probe"] and not report["explicit_off"]["night_module_requests"])
    report["pass"]=report["sampler"]["error"]==0 and report["sampler"]["max_error"]<=2 and not errors and route_pass and all(
        row["restored"] and (row["changed"]==0 if row["name"]=="sky-control" else row["difference_gte_8"]>0)
        and len({(r["calls"],r["triangles"]) for r in row["runs"]})==1
        and all(r["probe"]["glError"]==0 and r["allProgramsLinked"] for r in row["runs"]) for row in report["views"])
    (out/"report.json").write_text(json.dumps(report,indent=2)); print(out/"report.json")
    return report["pass"]


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument("--base-url",default="http://127.0.0.1:8765")
    parser.add_argument("--chromium");parser.add_argument("--software",action="store_true")
    parser.add_argument("--out-parent",default=None)
    raise SystemExit(0 if capture(parser.parse_args()) else 1)
