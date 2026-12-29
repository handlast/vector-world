from standalone import *
os.environ['VW_URL']=(OUT/'Vector-World-Corner.html').as_uri()
R={}
def save(k):
 s=state(p);s['target']=p.evaluate('m.getCameraTarget()');s['geoId']=p.evaluate('m.baked.geometry.uuid');R[k]=s;persist(R,'edit_probe');print(k,s['n'],s['rev'],s['gesture']['active'],s['status'],flush=True);return s
def unchanged(a,b):
 for k in ['n','rev','head','rows','realBuffers','geoId','camera','target']:
  assert a[k]==b[k],k
with sync_playwright() as pw:
 try:
  b,p=open_test(pw,R)
  p.locator('#draw-path').click();settle(p)
  a=save('draw_start')
  ss=[point(p,wp(s)) for s in [-4,-2,0,2,4]]
  R['points']=ss;persist(R,'edit_probe')
  candidates=[q['screen'] for q in ss if q['hit']=='platform' and q['target']=='CANVAS']
  assert len(candidates)>=2,ss
  x,y=candidates[0],candidates[-1]
  p.mouse.move(*x);p.mouse.down();p.mouse.move(*y,steps=4);settle(p)
  g=save('ghost')
  assert g['gesture']['active'] and g['gesture']['visible'],g['gesture']
  p.keyboard.down('w');p.wait_for_timeout(250);p.keyboard.up('w');settle(p)
  z=save('key_during_stroke');unchanged(g,z);assert z['gesture']['active']
  p.mouse.up();settle(p);c=save('draw_commit');assert c['n']==a['n']+1 and c['rev']==a['rev']+1
  p.keyboard.press('Control+z');settle(p);u=save('draw_undo');assert u['n']==a['n'] and u['realBuffers']==a['realBuffers']
  a=u;p.mouse.move(1080,260);p.mouse.down();p.mouse.move(1140,300,steps=4);p.mouse.up();settle(p);c=save('mouse_rotation')
  assert c['camera']!=a['camera'] and all(c[k]==a[k] for k in ['n','rev','head','rows','realBuffers','geoId'])
  a=c;p.mouse.move(1120,300);p.mouse.wheel(0,520);settle(p);c=save('mouse_wheel')
  assert c['camera']!=a['camera'] and all(c[k]==a[k] for k in ['n','rev','head','rows','realBuffers','geoId'])
  a=c;p.keyboard.down('w');p.wait_for_timeout(200);p.evaluate("window.dispatchEvent(new Event('blur'));");b1=save('blur_stop');p.wait_for_timeout(200);settle(p);b2=save('blur_stationary');unchanged(b1,b2);p.keyboard.up('w')
  assert R['errors']==[] and R['external']==[] and b2['gl']==0
  R['complete']=True;print('COMPLETE',flush=True)
 finally:persist(R,'edit_probe')
