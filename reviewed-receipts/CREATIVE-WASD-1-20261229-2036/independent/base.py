from standalone import *
os.environ['VW_URL']=Path('/tmp/vw-he-20261229-2002/Vector-World-Corner.html').as_uri()
R={}
with sync_playwright() as pw:
 try:
  b,p=open_test(pw,R);p.mouse.click(1100,110);settle(p)
  R['before']=state(p)
  for key in ['w','a','s','d']:
   p.keyboard.down(key);p.wait_for_timeout(220);p.keyboard.up(key);settle(p);R[key]=state(p)
  R['complete']=True
 finally:persist(R,'base')
