import json,sys,math
from pathlib import Path
from playwright.sync_api import sync_playwright
html=Path(sys.argv[1]).resolve()
out=[]
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=sys.argv[2],headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 for size,mobile,target in [((1280,800),False,'柜台'),((1280,800),False,'背板'),((430,900),True,'柜台'),((360,740),True,'背板')]:
  p=b.new_page(viewport={'width':size[0],'height':size[1]},device_scale_factor=.75,has_touch=mobile,is_mobile=mobile)
  err=[];net=[];p.on('pageerror',lambda e:err.append(str(e)));p.route('**/*',lambda r:r.continue_() if r.request.url.startswith(('file:','data:')) else r.abort());p.on('request',lambda r:net.append(r.url) if not r.url.startswith(('file:','data:')) else None)
  p.goto(html.as_uri());p.wait_for_function("document.querySelector('#parts').length===7")
  p.evaluate("""async()=>{window.m=await import('corner/tools/creative_corner/app.mjs');window.T=await import('corner/web/vendor/three/build/three.module.min.js');window.state=async()=>{let g=m.baked.geometry,hash=async a=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',a))).map(v=>v.toString(16).padStart(2,'0')).join('');return {rev:m.board.revision,depth:m.board.historyDepth,selected:m.selected,records:await hash(new TextEncoder().encode(JSON.stringify(m.board.list()))),source:m.board.get(m.selected).part,geometry:await Promise.all(['position','normal','aCol','aUv','aSem','index'].map(k=>hash((k==='index'?g.index:g.attributes[k]).array))),camera:m.camera.position.toArray(),quat:m.camera.quaternion.toArray(),gl:m.renderer.getContext().getError(),footer:document.querySelector('footer').textContent}};window.anchor=name=>{let id='corner/'+name,g=m.baked.geometry,idx=g.index,p=g.attributes.position,r=document.querySelector('canvas').getBoundingClientRect();for(let i=0;i<g.drawRange.count;i+=3){if(m.baked.memberAt({faceIndex:i/3})!==id)continue;let pt=new T.Vector3();for(let j=i;j<i+3;j++)pt.add(new T.Vector3().fromBufferAttribute(p,idx.getX(j)));pt.multiplyScalar(1/3);let q=pt.clone().project(m.camera),x=(q.x+1)*r.width/2,y=(1-q.y)*r.height/2;let dx=x+55<r.width-10?55:-55,dy=-25;if(![[x,y],[x+dx,y+dy]].every(([a,b])=>document.elementFromPoint(a,b)?.tagName==='CANVAS'))continue;const ray=new T.Raycaster();ray.setFromCamera(new T.Vector2(2*x/r.width-1,1-2*y/r.height),m.camera);const hit=ray.intersectObjects([m.manual,m.platform],false)[0];if(hit?.object===m.manual&&m.baked.memberAt(hit)===id)return {x,y,dx,dy,hit:m.baked.memberAt(hit),world:hit.point.toArray()}}return null};}""")
  # Select via actual tool, then click a true visible projected triangle from the target.
  p.locator('#advanced summary').click();p.locator('#parts').select_option('corner/'+target);p.locator('#advanced summary').click()
  pos=p.evaluate('anchor',target)
  assert pos, (size,target)
  x,y,dx,dy=[pos[k] for k in ['x','y','dx','dy']]
  if mobile:p.touchscreen.tap(x,y)
  else:p.mouse.click(x,y)
  a=p.evaluate('state()')
  assert a['selected']=='corner/'+target
  if mobile:
   c=p.context.new_cdp_session(p)
   def touch(typ,pt=None):c.send('Input.dispatchTouchEvent',{'type':typ,'touchPoints':[] if pt is None else [{'x':pt[0],'y':pt[1],'id':1,'radiusX':2,'radiusY':2}]})
   touch('touchStart',(x,y));touch('touchMove',(x+dx/2,y+dy/2));touch('touchMove',(x+dx,y+dy));touch('touchEnd')
  else:
   p.mouse.move(x,y);p.mouse.down();p.mouse.move(x+dx,y+dy,steps=5);p.mouse.up()
  p.wait_for_timeout(150);after=p.evaluate('state()')
  # actual reference core on a separate new board from the true current source records; no app board mutations
  probe=p.evaluate("""async()=>{const {ManualPartTransactionPort}=await import('corner/research/vw_636/manualPartTransaction.mjs'),{bakeCreativeParts}=await import('corner/tools/creative_corner/creative_material_consumer.mjs');let board=new ManualPartTransactionPort('corner');for(let r of m.board.list()){const t=r.part,s={id:t.id,role:t.role,color:t.color,origin:[...t.origin],widthM:t.meta.widthM,height:t.meta.height,depthM:t.meta.depthM,yawRad:t.yaw,baseY:t.meta.baseY,lod:t.lod,seedVal:t.seedVal};if(t.meta.construction)s.construction=t.meta.construction;board.create(s)}const id=m.selected,old=board.get(id),rev=board.revision,head=board.historyHead,base=board.list(),same=JSON.stringify(base.map(r=>r.part))===JSON.stringify(m.board.list().map(r=>r.part));const a=bakeCreativeParts(base.map(r=>r.part)),d=board.previewMove(id,{dxM:.375,dzM:-.25,dyM:.125},{expectedRevision:rev,expectedVersion:old.version});let pre=board.revision===rev&&board.historyHead===head&&board.get(id)===old;const b=bakeCreativeParts(base.map(r=>r.id===id?d.part:r.part));const c=d.commit(),actual=bakeCreativeParts(board.list().map(r=>r.part));const diffs=[];let unchanged=true;for(let i=0;i<a.geometry.drawRange.count;i+=3){for(let j=i;j<i+3;j++){let ii=a.geometry.index.getX(j),kk=b.geometry.index.getX(j),p=a.geometry.attributes.position,q=b.geometry.attributes.position;if(a.memberAt({faceIndex:i/3})===id)diffs.push([q.getX(kk)-p.getX(ii),q.getY(kk)-p.getY(ii),q.getZ(kk)-p.getZ(ii)]);else unchanged&&=p.getX(ii)===q.getX(kk)&&p.getY(ii)===q.getY(kk)&&p.getZ(ii)===q.getZ(kk);}}const eq=(x,y)=>['position','normal','aCol','aUv','aSem','index'].every(k=>{let u=(k==='index'?x.geometry.index:x.geometry.attributes[k]).array,v=(k==='index'?y.geometry.index:y.geometry.attributes[k]).array;return u.length===v.length&&u.every((q,i)=>Object.is(q,v[i]))});const actualEqualsPreview=eq(b,actual);board.undo({expectedRevision:board.revision,expectedHead:board.historyHead});const a2=bakeCreativeParts(board.list().map(r=>r.part));const aba=eq(a,a2),sourceRestored=board.get(id).part===old.part;let out={sameSource:same,preNoWrite:pre,delta:[.375,.125,-.25],maxErr:Math.max(...diffs.map(q=>Math.max(...q.map((n,i)=>Math.abs(n-[.375,.125,-.25][i]))))),vertexSamples:diffs.length,unchangedOthers:unchanged,previewEqualsCommitted:actualEqualsPreview,aba,sourceRestored,revisionSequence:[rev,c.version,board.revision],id:c.id};for(let item of [a,b,actual,a2])item.geometry.dispose();return out}""")
  aftercore=p.evaluate('state()')
  out.append(dict(size=size,mobile=mobile,target=target,start=pos,before=a,after=after,isolatedCore=probe,appUnchangedByProbe=aftercore==after,errors=err,external=net))
  p.close()
 b.close()
print(json.dumps(out,ensure_ascii=False,indent=2))
