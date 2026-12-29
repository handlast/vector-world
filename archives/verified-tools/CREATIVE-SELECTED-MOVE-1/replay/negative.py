from move import *
keys='rev depth head records id n baked visible plays starts motion'
def negative(b,touch):
 size=(430,900) if touch else (1280,800)
 t=Trial(b,size,touch);p=t.p;j=t.js
 row=next(a for a in json.loads((OUT/'A1-access.json').read_text()) if a['size']==list(size) and a['target']=='柜台')
 t.select(row['start']['hit']);q=[row['start'][k] for k in ('x','y')];to=[q[0]+24,q[1]-16]
 def clean(a,label,cam=True):
  z=t.state();tr=j('moves')
  assert tr and all(e[3] for e in tr)
  assert not z['draft'] and z['onBoard'],(label,z['status'],tr)
  t.fixed(a,z,keys+(' cam' if cam else ''))
  log('rejected',size,label,a,z,tr)
  return tr
 if touch:
  a=t.state();j('remember()')
  rect=p.locator('#move-selected').bounding_box()
  start=[rect['x']+2,rect['y']+rect['height']/2];end=[start[0]-4,start[1]]
  assert j('q=>document.elementFromPoint(...q).closest("button")!==btn',end)
  t.down(start);t.move(end);t.up()
  tr=clean(a,'button-slip')
  assert tr[0][4]=='move-selected' and t.state()['mode']=='false'
 labels=['tap','jitter','return','escape','release-capture','platform','toolbar','blur','resize']
 labels+=['touchcancel','two','mixed'] if touch else ['off-canvas','material','undo']
 for label in labels:
  print('start',label)
  t.arm();j('remember()');a=t.state()
  t.down(q)
  if label=='jitter':t.move([q[0]+1,q[1]])
  elif label!='tap':
   t.move(to);v=t.state();assert v['draft'] and v['visible']!=a['visible'],(label,v['status'],j('moves'))
   t.fixed(a,v,'rev depth head records n id cam plays starts motion baked')
   if label=='return':t.move(q)
   if label=='escape':p.keyboard.press('Escape')
   if label=='release-capture':
    j("c.releasePointerCapture(moves.find(e=>e[0]==='pointerdown')[1])");t.move([to[0]+5,to[1]])
   if label=='platform':
    point=j("""q=>{const h=cast(q).intersectObject(new T.Mesh(base.geometry,m.manual.material),false)[0].point;
      let off=new T.Vector3(...mt.manualTiltFrame(old.part).lowestCenter).sub(h);
      let plane=new T.Plane(new T.Vector3(0,1,0),-h.y);
      const bounds=new T.Box3().setFromObject(m.platform);
      for(let y=q[1]-24;y>50;y-=12){
       if(document.elementFromPoint(q[0],y)!==c)continue;
       let pos=cast([q[0],y]).ray.intersectPlane(plane,new T.Vector3())?.add(off);
       if(pos&&(pos.x>bounds.max.x+.1||pos.x<bounds.min.x-.1||pos.z>bounds.max.z+.1||pos.z<bounds.min.z-.1))
        return [[q[0],y],pos.toArray(),bounds];
      }}""",q)
    assert point;log('bounds',point);t.move(point[0]);p.wait_for_function('m.getMovePreview()===null',timeout=10000);assert '超出平台' in t.state()['status']
   if label=='toolbar':
    t.move(j('()=>{const r=btn.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]}'))
    p.wait_for_function('m.getMovePreview()===null',timeout=10000)
    status=t.state()['status'];hit=j("document.elementFromPoint(...moves.filter(e=>e[0]==='pointermove').at(-1).slice(5,7))?.closest('button')?.id")
    log('toolbar',hit,status,j('moves'));assert hit=='move-selected' and status=='移出工作区，已取消'
   if label=='off-canvas':t.move([-16,to[1]])
   if label=='blur':
    j("window.fr=document.createElement('iframe');fr.style='position:fixed;top:0;left:0;width:1px;height:1px';document.body.append(fr);fr.contentWindow.focus()")
    assert j("blurs>0")
   if label=='resize':
    p.set_viewport_size(dict(width=size[0]+8,height=size[1]));p.wait_for_timeout(220);assert not t.state()['draft']
   if label=='touchcancel':t.send('Cancel')
   if label=='two':t.send('Start',to,[to[0]+24,to[1]+3])
   if label=='mixed':p.mouse.click(*to)
   if label in ('material','undo'):
    if label=='material':
     role='metal' if a['record']['part']['role']!='metal' else 'tile'
     p.locator('[data-role='+role+']').press('Enter')
    else:p.keyboard.press('Control+z')
    pre=t.state();assert pre['rev']==a['rev']+1 and pre['depth']==a['depth']+(1 if label=='material' else -1) and pre['head']!=a['head']
    assert pre['record']['part']['origin']==a['record']['part']['origin'] and pre['record']['part']['role']!=a['record']['part']['role']
    log('intervening',label,a,pre);a=pre
  if label!='touchcancel':t.up()
  if label=='blur':j('fr.remove();window.focus()')
  tr=clean(a,label,cam=label!='resize')
  names=[e[0] for e in tr]
  if label=='release-capture':assert names.index('lostpointercapture')<names.index('pointerup')
  if label=='touchcancel':assert 'pointercancel' in names
  if label in ('two','mixed'):
   raw=j('rawDown');log('contacts',label,raw)
   assert len(set(e[0] for e in raw if e[2]))==2 and [e[1] for e in raw]==['touch','touch' if label=='two' else 'mouse']
  if label=='resize':p.set_viewport_size(dict(width=size[0],height=size[1]));p.wait_for_timeout(250)
 t.positive('recovery-'+str(size[0]),[24,-16],q)
 t.arm();j('remember()');a=t.state()
 start=[size[0]*.58,size[1]*.27]
 assert j('q=>document.elementFromPoint(...q)===c && front(q)?.object!==m.manual',start)
 t.down(start);t.move([start[0]+35,start[1]+15]);t.move([start[0]+58,start[1]+25]);t.up()
 clean(a,'background-orbit',False);assert a['cam']!=t.state()['cam']
 t.close()
if __name__=='__main__':
 with sync_playwright() as w:
  b=browser(w)
  for arg in sys.argv[1:]:negative(b,arg=='touch')
  b.close()
