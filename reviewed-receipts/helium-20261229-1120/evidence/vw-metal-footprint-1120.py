import sys,json
from pathlib import Path
from playwright.sync_api import sync_playwright
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=sys.argv[2],headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 p=b.new_page(viewport={'width':1120,'height':740});errors=[];net=[]
 p.on('pageerror',lambda e:errors.append(str(e)));p.on('console',lambda e:errors.append(e.text[:300]) if e.type=='error' else None)
 p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:','blob:')) else (net.append(r.request.url),r.abort()))
 p.goto(Path(sys.argv[1]).resolve().as_uri());p.wait_for_function("document.querySelector('#parts').length===7")
 r=p.evaluate("""async()=>{
 const m=await import('corner/tools/creative_corner/app.mjs'),T=await import('corner/web/vendor/three/build/three.module.min.js');
 const {ManualPartTransactionPort:P}=await import('corner/research/vw_636/manualPartTransaction.mjs');
 const {bakeCreativeParts:bake}=await import('corner/tools/creative_corner/creative_material_consumer.mjs');
 const renderer=m.renderer,gl=renderer.getContext(),before=m.board.list(),rev=m.board.revision;const orig=m.city.blockBatches[0].mesh.material;
 const fix=orig.clone(); // only diagnostic clone, not a proposed production fix
 const from='float fade=uFa.z>.5?1.-smoothstep(.20,.50,fp*f):1.;';
 if(fix.fragmentShader.split(from).length!==2)throw Error('expected shader source mismatch');
 fix.fragmentShader=fix.fragmentShader.replace(from,'float correctedFp=max(length(dFdx(p)),length(dFdy(p)));float fade=uFa.z>.5?1.-smoothstep(.20,.50,correctedFp*f):1.;');fix.needsUpdate=true;
 const raw=orig.clone(),rawFix=fix.clone();const output='gl_FragColor=vec4(finishCol(col,wp),1.);';
 for(let mat of [raw,rawFix]){
 if(mat.fragmentShader.split(output).length!==2)throw Error('output mismatch');
 mat.fragmentShader=mat.fragmentShader.replace(output,'gl_FragColor=vec4(s.alb,1.);');mat.needsUpdate=true;
 }
 for(let mat of [fix,raw,rawFix])for(let k of Object.keys(orig.uniforms))mat.uniforms[k].value=orig.uniforms[k].value;
 const scene=new T.Scene();scene.background=new T.Color(0x808080);
 const w=384,h=384,rt=new T.WebGLRenderTarget(w,h),old=renderer.getRenderTarget();
 let q=new P('probe');q.create({id:'probe/metal',role:'metal',color:0x287c7a,origin:[0,0],baseY:0,widthM:2,height:2,depthM:.12,construction:'solid',surfaceFinish:'brushed'});
 const part=q.get('probe/metal').part,g=bake([part]);
 const rows=[];
 for(let span of [2.5,5,10]){
  const cam=new T.OrthographicCamera(-span/2,span/2,span/2,-span/2,.05,20);cam.position.set(0,1,5);cam.lookAt(0,1,0);cam.updateMatrixWorld();
  m.city.update(cam,0);for(let mat of [fix,raw,rawFix])for(let k of Object.keys(orig.uniforms))mat.uniforms[k].value=orig.uniforms[k].value;
  const sample=()=>{let size=Math.floor(.65*w/span);return [Math.floor(w/2)-size,Math.floor(w/2)+size]}
  function cap(mat){let mesh=new T.Mesh(g.geometry,mat);scene.add(mesh);renderer.setRenderTarget(rt);renderer.render(scene,cam);let px=new Uint8Array(w*h*4);renderer.readRenderTargetPixels(rt,0,0,w,h,px);scene.remove(mesh);return px}
  const a=cap(orig),b=cap(fix),a2=cap(orig),r1=cap(raw),r2=cap(rawFix);
  const [l,rr]=sample();function stat(a,b){let n=0,sum=0,changed=0,ha=0,hb=0,va=0,vb=0;for(let y=l;y<rr-1;y++)for(let x=l;x<rr-1;x++){let i=(y*w+x)*4;for(let k=0;k<3;k++){let d=Math.abs(a[i+k]-b[i+k]);sum+=d;changed+=d>2?1:0;ha+=Math.abs(a[i+k]-a[i+k+4]);hb+=Math.abs(b[i+k]-b[i+k+4]);va+=Math.abs(a[i+k]-a[i+k+w*4]);vb+=Math.abs(b[i+k]-b[i+k+w*4]);n++;}}return{n,meanAbsDelta:sum/n,changedChannelsGt2:changed,adjacentHorizOriginal:ha/n,adjacentHorizFiltered:hb/n,adjacentVertOriginal:va/n,adjacentVertFiltered:vb/n}}
  rows.push({spanM:span,actualUVmeterPerPixel:span/w,originalNoiseFp:span/w,scaledStreakFp138:span*138/w,scaledMicroFp220:span*220/w,lighting:stat(a,b),albedo:stat(r1,r2),A2Exact:a.every((x,i)=>x===a2[i]),gl:gl.getError()});
 }
 renderer.setRenderTarget(old);rt.dispose();g.geometry.dispose();fix.dispose();raw.dispose();rawFix.dispose();m.city.update(m.camera,0);
 return {rows,boardUnchanged:m.board.revision===rev&&before.every(x=>m.board.get(x.id)===x),renderer:gl.getParameter(gl.getExtension('WEBGL_debug_renderer_info').UNMASKED_RENDERER_WEBGL)}
 }""")
 r.update(errors=errors,network=net); print(json.dumps(r,indent=2));b.close()
