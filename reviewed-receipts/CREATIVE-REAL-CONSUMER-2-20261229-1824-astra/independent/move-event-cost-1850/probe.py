from standalone import *
import statistics
os.environ["VW_URL"]=(Path(open('/tmp/vw-astra-rootqa-current').read().strip())/'Vector-World-Corner.html').as_uri()
R={}
def center(p,id):
 return p.evaluate("""id=>{const a=m.baked.geometry.attributes.position,idx=m.baked.geometry.index;for(let i=0;i<idx.count;i+=3){if(m.baked.memberAt({faceIndex:i/3})!==id)continue;let v=new T.Vector3();for(let j=0;j<3;j++)v.add(new T.Vector3().fromBufferAttribute(a,idx.getX(i+j)));v.divideScalar(3);let q=pt([v.x,v.z,v.y]);if(q.target==='CANVAS'&&q.hit===id&&q.screen[0]>50&&q.screen[0]<innerWidth-70&&q.screen[1]>70&&q.screen[1]<innerHeight-180)return q;}return null;}""",id)
def drag(p,id,n=8,cancel=False):
 p.locator('#advanced summary').click();p.select_option('#parts',id);p.locator('#advanced summary').click();settle(p)
 s0=state(p);q=center(p,id)
 if not q:return {'error':'no visible selected face','id':id}
 p.locator('#move-selected').click()
 x,y=q['screen']
 p.mouse.move(x,y)
 p.evaluate("""()=>{window.mprobe={moves:[],geom:[],frames:[],armed:true};let v=m.manual.geometry;Object.defineProperty(m.manual,'geometry',{configurable:true,get(){return v},set(x){v=x;if(mprobe.armed)mprobe.geom.push({t:performance.now(),isCommitted:x===m.baked.geometry,rev:m.board.revision})}});let tick=t=>{if(!mprobe.armed)return;mprobe.frames.push(t);requestAnimationFrame(tick)};requestAnimationFrame(tick);window.addEventListener('pointermove',e=>{if(mprobe.armed&&e.isTrusted&&e.buttons===1)mprobe.moves.push({t:performance.now(),x:e.clientX,y:e.clientY,c:e.getCoalescedEvents?.().length})},true)}""")
 p.mouse.down()
 for i in range(n):p.mouse.move(x+4*(i+1),y-1*(i+1))
 if cancel:p.keyboard.press('Escape')
 p.mouse.up();settle(p)
 data=p.evaluate("""()=>{mprobe.armed=false;let v=m.manual.geometry;delete m.manual.geometry;m.manual.geometry=v;return mprobe}""")
 s1=state(p)
 row0=next(r for r in s0['rows'] if r[0]==id);row1=next(r for r in s1['rows'] if r[0]==id)
 return {'id':id,'before':{'rev':s0['rev'],'n':s0['n'],'metrics':s0['metrics'],'origin':row0[2]['origin'],'buffers':s0['realBuffers']},'after':{'rev':s1['rev'],'n':s1['n'],'metrics':s1['metrics'],'origin':row1[2]['origin'],'buffers':s1['realBuffers'],'status':s1['status'],'gl':s1['gl']},'events':data,'face':q,'cancel':cancel}
def wall(p,s0,s1,d):
 a,b=pts(p,wp(s0,d),wp(s1,d))
 p.locator('#draw-path').click()
 p.mouse.move(*a);p.mouse.down();p.mouse.move(*b,steps=3);settle(p);preview=state(p)
 p.mouse.up();settle(p);after=state(p)
 return {'before':preview['gesture'],'after':{'rev':after['rev'],'n':after['n'],'selected':after['selected'],'status':after['status'],'metrics':after['metrics']}}
with sync_playwright() as pw:
 try:
  b,p=open_test(pw,R)
  R['walls']=[wall(p,-3,3,3.8)];R['small']=drag(p,R['walls'][0]['after']['selected']);persist(R,'probe')
  for dd in (2.8,1.1,-1.9):
   R['walls'].append(wall(p,-3,3,dd));persist(R,'probe')
  R['dense']=drag(p,R['walls'][0]['after']['selected']);persist(R,'probe')
  R['dense_cancel']=drag(p,R['walls'][0]['after']['selected'],cancel=True);persist(R,'probe')
  R['complete']=True
 finally:persist(R,'probe')
