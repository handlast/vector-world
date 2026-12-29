from pathlib import Path
import re, json, hashlib
from playwright.sync_api import sync_playwright
ws=Path(__file__).resolve().parent.parent
source=ws/'vw-craft-root-2305/lane/web/tw-buildings/city/shaders.mjs'
shader=source.read_text()
start=shader.index('vec3 paintedSurface(')
b=shader.index('{',start); count=1; i=b+1
while count:
    count += (shader[i]=='{')-(shader[i]=='}')
    i+=1
fn=shader[start:i]
struct=re.search(r'struct S\{[^}]+\};',shader).group(0)
reverse=[]
for n,line in enumerate(shader.splitlines(),1):
    for m in re.finditer(r'smoothstep\(\s*(-?(?:\d+\.?\d*|\.\d+))\s*,\s*(-?(?:\d+\.?\d*|\.\d+))\s*,',line):
        if float(m[1])>=float(m[2]): reverse.append({'line':n,'call':m[0]})
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=str(ws/'ascii-desktop-threejs-evidence/shell/chromium'),args=['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-dev-shm-usage'],env={'LD_LIBRARY_PATH':str(ws/'ascii-desktop-threejs-evidence/shell')})
    page=browser.new_page()
    result=page.evaluate("""({fn,struct})=>{
      const c=document.createElement('canvas');c.width=1;c.height=1;const gl=c.getContext('webgl2',{antialias:false,alpha:false,preserveDrawingBuffer:true});if(!gl)throw Error('NO_WEBGL2');
      const vs='#version 300 es\\nvoid main(){vec2 p=vec2(float((gl_VertexID<<1)&2),float(gl_VertexID&2));gl_Position=vec4(p*2.-1.,0,1);}';
      const fs='#version 300 es\\nprecision highp float;uniform vec4 uFc,uAblate; uniform vec3 uSunCol;uniform float uNight, uSunT, uAov;uniform vec3 uNg,uRadiance;out vec4 outColor;'+struct+fn+'\\nvoid main(){S s; s.alb=vec3(.5);s.metal=0.;s.ao=1.;outColor=vec4(paintedSurface(uRadiance,s,uSunT,uAov,uNg),1.);}';
      function compile(type,src){const s=gl.createShader(type);gl.shaderSource(s,src);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));return s;}
      const program=gl.createProgram();gl.attachShader(program,compile(gl.VERTEX_SHADER,vs));gl.attachShader(program,compile(gl.FRAGMENT_SHADER,fs));gl.linkProgram(program);if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));gl.useProgram(program);
      function uf(name,val){gl.uniform1f(gl.getUniformLocation(program,name),val)}
      function u3(name,val){gl.uniform3fv(gl.getUniformLocation(program,name),val)}
      function u4(name,val){gl.uniform4fv(gl.getUniformLocation(program,name),val)}
      const rows=[];for(const mode of [0,1,2])for(const night of [0,1])for(const [face,normal] of [['top',[0,1,0]],['side',[1,0,0]],['bottom',[0,-1,0]]])for(const sunT of [0,.54,1]){
        u4('uFc',[0,0,0,mode]);u4('uAblate',[0,0,1,0]);u3('uSunCol',[0,0,0]);uf('uNight',night);uf('uSunT',sunT);uf('uAov',1);u3('uNg',normal);u3('uRadiance',[0,0,0]);gl.drawArrays(gl.TRIANGLES,0,3);const b=new Uint8Array(4);gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,b);rows.push({mode,night,face,sunT,rgba:[...b],error:gl.getError()});
      }
      const ext=gl.getExtension('WEBGL_debug_renderer_info');return {renderer:ext?gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER),rows}
    }""",{'fn':fn,'struct':struct})
    browser.close()
out={'sourceSha256':hashlib.sha256(shader.encode()).hexdigest(),'functionSha256':hashlib.sha256(fn.encode()).hexdigest(),'reversedLiteralSmoothsteps':reverse,'isolatedActualPaintedSurface':result}
(Path(__file__).parent/'probe.json').write_text(json.dumps(out,indent=2))
print(json.dumps({'renderer':result['renderer'],'rows':len(result['rows']),'errors':sum(x['error']!=0 for x in result['rows']),'zeroInput':[x for x in result['rows'] if x['sunT']==0], 'reverse':reverse},indent=2))
