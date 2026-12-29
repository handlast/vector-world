from standalone import *
os.environ['VW_URL']=(OUT.parent/'Vector-World-Corner.html').as_uri()
R={}
def snap(name):
 s=state(p);R[name]=s;persist(R,'edit_mobile');return s
def click(s):p.locator(s).click()
def rect(sel):return p.evaluate("""s=>{const el=document.querySelector(s),r=el?.getBoundingClientRect();return el?{rect:[r.x,r.y,r.width,r.height],hidden:el.hidden,disabled:el.disabled,visible:!!(r.width*r.height),atCenter:document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)?.closest('button')?.id||null}:null}""",sel)
with sync_playwright() as pw:
 try:
  b,p=open_test(pw,R);p.set_viewport_size({'width':430,'height':900});settle(p)
  R['viewport']=p.viewport_size;R['buttons']=p.locator('button').evaluate_all("(els)=>els.filter(x=>/删|拆|摧毁|移除|移动/.test(x.textContent+' '+x.title+' '+x.getAttribute('aria-label'))).map(x=>({id:x.id,title:x.title,text:x.textContent}))")
  R['move_initial']=rect('#move-selected');S=snap('start')
  click('#draw-path')
  # Actual projected points on real platform. Use CDP touch (not synthetic JS).
  p1,p2=pts(p,wp(-2.4),wp(1.5));R['points']=[p1,p2]
  cd=p.context.new_cdp_session(p)
  def touch(op,coords):cd.send('Input.dispatchTouchEvent',{'type':op,'touchPoints':[dict(x=x,y=y,id=i) for i,(x,y) in enumerate(coords)]})
  touch('touchStart',[p1]);touch('touchMove',[p2]);settle(p);snap('ghost');touch('touchEnd',[]);settle(p);s=snap('placed')
  R['move_after']=rect('#move-selected')
  p.keyboard.press('Delete');p.keyboard.press('Backspace');settle(p);snap('delete_keys')
  if s['n']>S['n']:
   m=s['rows'][-1][2];p0=point(p,[m['origin'][0],m['origin'][1],m['baseY']+m['height']*.6]);R['move_point']=p0
   click('#move-selected');snap('move_mode')
   x,y=p0['screen'];touch('touchStart',[[x,y]]);touch('touchMove',[[x+20,y-10]]);touch('touchEnd',[]);settle(p);snap('moved')
  R['complete']=True
 finally:persist(R,'edit_mobile')
