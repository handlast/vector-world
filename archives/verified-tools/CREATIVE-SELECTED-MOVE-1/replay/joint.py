from common import *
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
