from lighting import *
import math,base64
cases=[('wood','slats',6),('tile','runningBond',36),('concrete','precast',6),('metal','openFrame',24),('glass','glazedFrame',30)]
def stage(p):
 # Real orbit and zoom, then ray-pick unoccupied platform coordinates.
 p.mouse.move(200,250);p.mouse.down();p.mouse.move(280,242);p.mouse.up()
 p.mouse.wheel(0,950)
 p.wait_for_function('m.camera.position.distanceTo(new T.Vector3(0,1.25,0))>10.98')
 print('orbit',p.evaluate('m.camera.position.toArray()'))
 for i,(role,recipe,n) in enumerate(cases):
  p.click('#add')
  if p.locator('[data-role='+role+']').get_attribute('aria-pressed')!='true':p.click('[data-role='+role+']')
  assert p.input_value('#construction-select')==recipe
  xy=p.evaluate('x=>pt(x,.18,2.3)',(i-2)*1.97)
  target=p.evaluate('xy=>document.elementFromPoint(...xy).outerHTML.substring(0,90)',xy)
  print('input',role,xy,target)
  assert target.startswith('<canvas')
  p.mouse.move(*xy)
  v=p.evaluate('m.getPlacementPreview()')
  assert v and v['valid'] and v['support']['kind']=='platform' and v['part']['role']==role and v['childCount']==n,v
  p.mouse.click(*xy)
  p.click('#select-mode')
  q=p.evaluate('[m.board.revision,m.board.get(m.selected).part,m.baked.counts.get(m.selected),m.manual.geometry===m.baked.geometry]')
  assert q==[8+i,v['part'],n,True],q
  print('PASS',q[1]['id'],q[1]['origin'],n)
 print('board ray targets',p.evaluate("""()=>{
  let ids={};const ray=new T.Raycaster();
  for(let y=260;y<550;y+=6)for(let x=90;x<1040;x+=6){
    ray.setFromCamera({x:x*2/innerWidth-1,y:1-y*2/innerHeight},m.camera);
    const hit=ray.intersectObject(m.manual,false)[0];if(!hit)continue;
    const c=m.baked.childAt(hit);if(c.sourceId.includes('墙板'))(ids[c.part.role]??=[]).push([x,y]);
  }
  window.ids=ids;return Object.fromEntries(Object.entries(ids).map(([k,v])=>[k,v.length]))
 }"""))
 assert p.evaluate('Object.keys(ids).length===5')
def measure(p,tag):
 x=snap(p,tag)
 ys=p.evaluate('ids')
 rgb=np.array(Image.open(OUT/(tag+'.png')).convert('RGB')).astype('int16')
 without=p.evaluate("""()=>{m.creativeGlass.visible=false;try{return frame()}finally{m.creativeGlass.visible=true;frame()}}""")
 data=base64.b64decode(without.split(',')[1]);(OUT/(tag+'-pane-off.png')).write_bytes(data)
 delta=rgb-np.array(Image.open(io.BytesIO(data)).convert('RGB'))
 print(tag,'pane diagnostic changed pixels',np.any(delta,axis=2).sum())
 assert np.any(delta,axis=2).sum()>1000
 return x,{r:rgb[np.array(v)[:,1],np.array(v)[:,0]] for r,v in ys.items()},delta
def edit(p):
 menu(p,False)
 def actual():return p.evaluate('async()=>[m.board.get(m.selected).part,await geo(m.manual.geometry),m.board.revision]')
 orig=actual()
 p.click('#advanced summary')
 p.fill('#widthM','1.89');p.press('#widthM','Enter')
 resized=actual()
 assert abs(resized[0]['meta']['widthM']-1.89)<1e-8 and resized[2]==orig[2]+1 and resized[1]!=orig[1]
 p.click('#advanced summary')
 p.click('#rotate')
 p.locator('#rotation-angle').evaluate("e=>{e.value='25';e.dispatchEvent(new Event('input',{bubbles:true}))}")
 draft=p.evaluate('m.getRotationPreview().draft')
 assert draft and actual()==resized
 select(p,B)
 assert p.evaluate('m.getRotationPreview().draft')==draft and actual()==resized
 menu(p,False)
 p.click('#rotation-apply')
 rotated=actual()
 assert rotated[0]==draft and rotated[2]==resized[2]+1 and math.isclose(rotated[0]['yaw'],math.radians(25))
 select(p,'night');menu(p,False)
 p.click('#undo');assert actual()[:2]==resized[:2]
 select(p,A);menu(p,False)
 p.click('#undo');assert actual()[:2]==orig[:2]
 p.click('#advanced summary');before=actual()
 p.fill('#widthM','501');p.press('#widthM','Enter')
 print('oversize',p.locator('footer').inner_text())
 assert actual()==before and p.locator('footer').get_attribute('data-level')=='error'
 p.click('#advanced summary')
 p.click('#undo')
 assert p.evaluate('!m.baked.hasGlass && m.manual.material===m.city.blockBatches[0].mesh.material')
 for _ in range(4):p.click('#undo')
 assert p.evaluate('m.board.list().length===7 && document.querySelector("#undo").disabled')
 print('PASS real width, preview across lighting, yaw, undo across night and sunny, rejected oversized glass, remove last pane, undo 5')
def district(p,seed):
 menu(p)
 p.fill('#seed',str(seed));p.click('#district button')
def run():
 with sync_playwright() as pw:
  b=browser(pw);p,err=page(b)
  select(p,A);menu(p,False)
  stage(p)
  p.screenshot(path=OUT/'build-ui.png',timeout=240000)
  a,s1,d1=measure(p,'build-A1')
  watch(p);select(p,B)
  warm,s2,d2=measure(p,'build-B')
  invariant(a,warm)
  diffs={r:[int(np.any(s1[r]!=s2[r],axis=1).sum()),len(s1[r]),float(np.abs(s1[r]-s2[r]).mean())] for r in s1}
  print('changed/total/MAE',diffs,'pane delta response',np.any(d1!=d2,axis=2).sum())
  assert all(n>total*.5 and mae>1 for n,total,mae in diffs.values()) and np.any(d1!=d2,axis=2).sum()>1000
  assert p.evaluate('drops')=={'shadow':1}
  select(p,A);compare(a,snap(p,'build-return'))
  for seed,key in [(17,B),(23,'night'),(11,A)]:
   watch(p);district(p,seed)
   assert p.evaluate('drops')==dict.fromkeys(['shadow','ao','lf','mat','block'],1),p.evaluate('drops')
   assert p.evaluate("""()=>ref.c.group.parent===null && m.manual.geometry===ref.manual && m.board.historyHead===ref.head && m.manual.material[0]===m.city.blockBatches[0].mesh.material && m.manual.material[1]===m.creativeGlass && m.city.state.preset===ref.c.state.preset && m.city!==ref.c""")
   select(p,key)
   k=snap(p,'seed-'+str(seed))
   assert k['seed']==seed
   for name in ['cam','proj','manual','board','revision','selected']: assert k[name]==a[name],name
   if seed==11:compare(a,k)
  watch(p)
  for bad in ['11','017','9007199254740992']:
   district(p,bad);same(p)
   assert (p.locator('footer').get_attribute('data-level')=='error')==(bad!='11')
  compare(a,snap(p,'rejected-seed'))
  print('PASS invalid & same seed no op')
  edit(p)
  finish(p,err);b.close()
  b=browser(pw);p,err=page(b)
  stage(p)
  old=snap(p,'build-original')
  invariant(a,old)
  select(p,A);compare(a,snap(p,'build-A2'))
  select(p,'original');compare(old,snap(p,'build-restored'))
  finish(p,err);b.close()
if __name__=='__main__':run()
