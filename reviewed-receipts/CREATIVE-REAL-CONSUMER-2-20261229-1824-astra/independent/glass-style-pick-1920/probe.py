from standalone import *
from PIL import Image,ImageChops
import base64
R={}
os.environ['VW_URL']=(Path(open('/tmp/vw-astra-rootqa-current').read().strip())/'Vector-World-Corner.html').as_uri()
def cap(name):
 d=p.evaluate("""()=>{m.renderer.render(m.manual.parent,m.camera);return {png:canvas.toDataURL(),gl:m.renderer.getContext().getError(),mode:m.city.state.celMode,night:m.city.uniforms.uNight.value,rev:m.board.revision,n:m.board.list().length,panes:m.glassGroup.children.length}}""")
 (OUT/(name+'.png')).write_bytes(base64.b64decode(d.pop('png').split(',')[1]));R[name]=d
def cmp(a,b):return sum(x!=(0,0,0) for x in ImageChops.difference(Image.open(OUT/(a+'.png')).convert('RGB'),Image.open(OUT/(b+'.png')).convert('RGB')).getdata())
with sync_playwright() as pw:
 try:
  b,p=open_test(pw,R)
  p.locator('#add-glass').click()
  a=point(p,wp(-2,2.55));R['placement']=a
  p.mouse.click(*a['screen']);p.keyboard.press('Escape');settle(p)
  s=state(p);R['placed']=s;persist(R,'probe')
  if s['n']!=8 or s['metrics']['glassPaneCount']!=1:raise RuntimeError('No real opaque/transparent glass fixture placed')
  id=s['rows'][-1][0]
  # Use an actual triangle centroid that projects to the visible pane and reports the authored parent as nearest hit.
  q=p.evaluate("""id=>{let g=m.baked.geometry,a=g.attributes.position,idx=g.index;for(let i=0;i<idx.count;i+=3){if(m.baked.memberAt({faceIndex:i/3})!==id)continue;let v=new T.Vector3();for(let j=0;j<3;j++)v.add(new T.Vector3().fromBufferAttribute(a,idx.getX(i+j)));v.divideScalar(3);let r=pt([v.x,v.z,v.y]);if(r.target==='CANVAS'&&r.hit===id&&r.screen[1]<innerHeight-190)return r;}return null}""",id)
  R['face']=q
  if q:
   p.locator('#advanced summary').click();p.select_option('#parts','corner/柜台');p.locator('#advanced summary').click();p.mouse.click(*q['screen']);settle(p)
   R['picked']=state(p)
   if R['picked']['selected']==id:
    p.locator('#move-selected').click();x,y=q['screen'];p.mouse.move(x,y);p.mouse.down();p.mouse.move(x+25,y-6,steps=4);p.mouse.up();settle(p);R['moved']=state(p);p.locator('#undo').click();settle(p);R['undo']=state(p)
  persist(R,'probe')
  p.locator('#menu summary').click()
  opts=p.locator('#lighting option').evaluate_all('es=>es.map(e=>[e.value,e.textContent])');R['lightingOptions']=opts
  for light in ['original','dusk','night']:
   if not any(x[0]==light for x in opts):continue
   p.select_option('#lighting',light)
   for mode in ['realistic','cel_crisp']:
    p.select_option('#cel-mode',mode)
    cap(light+'-'+mode+'-glass')
    p.evaluate('m.glassGroup.visible=false')
    cap(light+'-'+mode+'-hidden')
    p.evaluate('m.glassGroup.visible=true')
    persist(R,'probe')
   R[light+'-pane-diff']=[cmp(light+'-'+mode+'-glass',light+'-'+mode+'-hidden') for mode in ['realistic','cel_crisp']]
   R[light+'-whole-mode-diff']=cmp(light+'-realistic-glass',light+'-cel_crisp-glass')
   persist(R,'probe')
  R['complete']=True
 finally:persist(R,'probe')
