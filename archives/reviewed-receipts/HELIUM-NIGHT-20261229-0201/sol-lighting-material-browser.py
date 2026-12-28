from pathlib import Path
from playwright.sync_api import sync_playwright
import json
root=Path(__file__).resolve().parent
src=root.parent/'helium-night-20261229-receipts'
base=root.parent/'creative-lookdev-joint-1/out/Vector-World-Corner.html'
exe=root.parent/'path/to/chromium'
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=str(exe),headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 p=b.new_page(viewport={'width':700,'height':500});p.goto(base.as_uri());p.wait_for_function("document.querySelector('#parts').length===7")
 p.evaluate("""async({lighting,material})=>{window.T=await import('corner/web/vendor/three/build/three.module.min.js');window.L=await import(URL.createObjectURL(new Blob([lighting.replace("import * as THREE from 'three';","const THREE=globalThis.T;")],{type:'text/javascript'})));window.M=await import(URL.createObjectURL(new Blob([material],{type:'text/javascript'})));window.T=await import('corner/web/vendor/three/build/three.module.min.js');window.m=await import('corner/tools/creative_corner/app.mjs');window.C=await import('corner/tools/creative_corner/creative_material_consumer.mjs');
 window.sha=async d=>[...new Uint8Array(await crypto.subtle.digest('SHA-256',d))].map(x=>x.toString(16).padStart(2,'0')).join('');}""",{'lighting':(src/'lane3/tools/creative_corner/creative_lighting_slice.mjs').read_text(),'material':(src/'chain/research/vw_431_material_craft/materialCraftSlice.mjs').read_text()})
 result=p.evaluate("""async()=>{const renderer=new T.WebGLRenderer({preserveDrawingBuffer:true,antialias:false});renderer.setSize(256,256);renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap;const scene=new T.Scene();scene.background=new T.Color(0xaabbcc);
 const camera=new T.PerspectiveCamera(50,1,.1,100);camera.position.set(5,4,6);camera.lookAt(0,0,0);
 const plane=new T.Mesh(new T.PlaneGeometry(12,12),new T.MeshStandardMaterial({color:0xc2b2a1}));plane.rotation.x=-Math.PI/2;plane.receiveShadow=true;scene.add(plane);
 const cube=new T.Mesh(new T.BoxGeometry(1.5,2,1.5),new T.MeshStandardMaterial({color:0x905744}));cube.position.y=1;cube.castShadow=true;cube.receiveShadow=true;scene.add(cube);
 const rig=L.createCreativeLightingRig('neutral_clear_day');scene.add(rig.sunLight,rig.hemiLight);const pixels=async()=>{renderer.render(scene,camera);let gl=renderer.getContext(),a=new Uint8Array(256*256*4);gl.readPixels(0,0,256,256,gl.RGBA,gl.UNSIGNED_BYTE,a);return {sha:await sha(a),gl:gl.getError()}};
 const original=await pixels();const map0=!!rig.sunLight.shadow.map;
 // Positive control: only enable the actual shadow configuration the new slice omitted.
 rig.sunLight.castShadow=true;Object.assign(rig.sunLight.shadow.camera,{left:-6,right:6,top:6,bottom:-6,near:.5,far:80});rig.sunLight.shadow.camera.updateProjectionMatrix();rig.sunLight.shadow.mapSize.set(1024,1024);
 const enabled=await pixels();const map1=!!rig.sunLight.shadow.map;
 // Can the new material descriptor affect real baked geometry based on local grain axis alone?
 const rec=m.board.list().find(r=>r.part.role==='wood'); const actual=C.bakeCreativeParts([rec.part]);
 const spec={pieceId:rec.id,materialId:'wood',widthM:rec.part.meta.widthM,heightM:rec.part.meta.height,thicknessM:rec.part.meta.depthM};
 const a=M.buildMaterialCraftDescriptor({...spec,localAxis:[1,0,0]},{THREE:T});const c=M.buildMaterialCraftDescriptor({...spec,localAxis:[0,1,0]},{THREE:T});
 scene.remove(cube,plane);rig.sunLight.castShadow=false;
 const obj=new T.Mesh(actual.geometry,a.threeMaterial);scene.add(obj);
 actual.geometry.computeBoundingBox();const center=actual.geometry.boundingBox.getCenter(new T.Vector3());camera.position.copy(center).add(new T.Vector3(2,2,3));camera.lookAt(center);
 const grainX=await pixels();obj.material=c.threeMaterial;const grainY=await pixels();
 const res={original,shadowMapInitiallyCreated:map0,enabled,shadowMapAfterPositiveControl:map1,grainX,grainY,grainMetadataX:a.grainDirectionLocal,grainMetadataY:c.grainDirectionLocal,materialFields:[a.threeMaterial.map,a.threeMaterial.normalMap,a.threeMaterial.bumpMap],actualParent:actual.memberAt({faceIndex:0}),actualUV:!!actual.geometry.attributes.aUv,standardUV:!!actual.geometry.attributes.uv};
 actual.geometry.dispose();a.threeMaterial.dispose();c.threeMaterial.dispose();rig.dispose();renderer.dispose();return res;}""")
 print(json.dumps(result,ensure_ascii=False))
 assert not result['shadowMapInitiallyCreated'] and result['shadowMapAfterPositiveControl'] and result['original']['sha']!=result['enabled']['sha']
 assert result['grainX']['sha']==result['grainY']['sha'] and result['grainMetadataX']!=result['grainMetadataY']
 assert all(not result[k]['gl'] for k in ('grainX','grainY','original','enabled'))
 b.close()
