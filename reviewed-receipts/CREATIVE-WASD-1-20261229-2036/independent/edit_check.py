from standalone import *
os.environ["VW_URL"]=Path('/tmp/vw-wasd-20261229-2027/out/Vector-World-Corner.html').as_uri()
R={}
def snap(k):
 r=p.evaluate("()=>({...snap(),target:m.getCameraTarget()})");R[k]=r;persist(R,'edit_check');print(k,r['n'],r['rev'],r['gesture'],flush=True);return r
with sync_playwright() as pw:
 try:
  b,p=open_test(pw,R);p.set_viewport_size({'width':430,'height':900});settle(p)
  R['start']=state(p);p.locator('#draw-path').tap()
  a,bxy=pts(p,wp(-2.4),wp(1.5));R['points']=[a,bxy]
  cd=p.context.new_cdp_session(p)
  def touch(op,coords):cd.send('Input.dispatchTouchEvent',{'type':op,'touchPoints':[dict(x=x,y=y,id=i) for i,(x,y) in enumerate(coords)]})
  touch('touchStart',[a]);touch('touchMove',[bxy]);settle(p);g=snap('ghost')
  p.keyboard.down('w');p.wait_for_timeout(350);p.keyboard.up('w');settle(p);snap('held_w_drawing')
  touch('touchEnd',[]);settle(p);s=snap('placed')
  if s['n']==8:
   p.locator('#selected-remove').tap();settle(p);snap('removed');p.locator('#undo').tap();settle(p);snap('undo')
  R['complete']=True
 finally:persist(R,'edit_check')
