from standalone import *
os.environ['VW_URL']=(OUT.parent/'Vector-World-Corner.html').as_uri()
R={}
def snap(name):
 s=state(p);R[name]=s;persist(R,'mobile');print(name,s['n'],s['rev'],s['selected'],s['gl'],flush=True);return s
def rect(sel):return p.evaluate("""s=>{const el=document.querySelector(s),r=el?.getBoundingClientRect();return el?{rect:[r.x,r.y,r.width,r.height],hidden:el.hidden,disabled:el.disabled,visible:!!(r.width*r.height),atCenter:document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)?.closest('button')?.id||null}:null}""",sel)
with sync_playwright() as pw:
 try:
  b,p=open_test(pw,R);p.set_viewport_size({'width':430,'height':900});settle(p)
  R['viewport']=p.viewport_size;R['controls_start']={s:rect(s) for s in ['#selected-move','#selected-remove','#move-selected','#remove-selected']}
  snap('start')
  p.locator('#draw-path').tap()
  p1,p2=pts(p,wp(-2.4),wp(1.5));R['points']=[p1,p2]
  cd=p.context.new_cdp_session(p)
  def touch(op,coords):cd.send('Input.dispatchTouchEvent',{'type':op,'touchPoints':[dict(x=x,y=y,id=i) for i,(x,y) in enumerate(coords)]})
  touch('touchStart',[p1]);touch('touchMove',[p2]);settle(p);snap('ghost');touch('touchEnd',[]);settle(p);s=snap('placed')
  R['controls_placed']={s:rect(s) for s in ['#selected-move','#selected-remove','#move-selected','#remove-selected']}
  if s['n']==8:
   rec=s['rows'][-1][2];q=point(p,[rec['origin'][0],rec['origin'][1],rec['baseY']+rec['height']*.6]);R['move_point']=q
   p.locator('#selected-move').tap(timeout=10000);snap('move_mode')
   x,y=q['screen'];touch('touchStart',[[x,y]]);touch('touchMove',[[x+20,y-10]]);touch('touchEnd',[]);settle(p);snap('moved')
   R['controls_moved']={s:rect(s) for s in ['#selected-move','#selected-remove','#move-selected','#remove-selected']}
   p.locator('#selected-remove').tap(timeout=10000);settle(p);snap('removed')
   p.locator('#undo').tap();settle(p);snap('undo_remove')
  R['complete']=True
 finally:persist(R,'mobile')
