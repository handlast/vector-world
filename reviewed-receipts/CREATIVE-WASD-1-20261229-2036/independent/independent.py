from standalone import *
os.environ["VW_URL"]=Path('/tmp/vw-wasd-20261229-2027/out/Vector-World-Corner.html').as_uri()
R={}
def capture():
 return p.evaluate("()=>({...snap(),target:m.getCameraTarget()})")
with sync_playwright() as pw:
 try:
  b,p=open_test(pw,R);p.mouse.click(1100,110);settle(p);R['before']=capture()
  for key in ('w','a','s','d'):
   p.keyboard.down(key);p.wait_for_timeout(400);p.keyboard.up(key);settle(p);R[key]=capture();print(key,R[key]['camera'][:3],flush=True)
  p.keyboard.down('w');p.wait_for_timeout(250);p.keyboard.press('Escape');settle(p);R['escape']=capture();p.wait_for_timeout(250);settle(p);R['afterEscape']=capture();p.keyboard.up('w')
  R['complete']=True
 finally:persist(R,'independent')
