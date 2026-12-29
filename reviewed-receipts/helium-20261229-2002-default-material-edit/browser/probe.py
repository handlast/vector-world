from standalone import *
from PIL import Image,ImageChops
import base64
os.environ['VW_URL']=(OUT.parent/'Vector-World-Corner.html').as_uri()
R={}
def snap(name):
 s=state(p);R[name]=s;persist(R,'probe');print(name,s['n'],s['rev'],s['selected'],s['gl'],flush=True);return s
def cap(name):
 d=p.evaluate("""()=>{m.renderer.render(m.manual.parent,m.camera);return {png:canvas.toDataURL(),gl:m.renderer.getContext().getError(),mode:m.city.state.celMode,night:m.city.uniforms.uNight.value,rev:m.board.revision,n:m.board.list().length,panes:m.glassGroup.children.length,linked:m.renderer.info.programs.map(x=>m.renderer.getContext().getProgramParameter(x.program,m.renderer.getContext().LINK_STATUS))}}""")
 (OUT/(name+'.png')).write_bytes(base64.b64decode(d.pop('png').split(',')[1]));R[name]=d
def rect(sel):return p.evaluate("""s=>{const el=document.querySelector(s),r=el?.getBoundingClientRect();return el?{rect:[r.x,r.y,r.width,r.height],hidden:el.hidden,disabled:el.disabled,visible:!!(r.width*r.height),atCenter:document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)?.closest('button')?.id||null}:null}""",sel)
with sync_playwright() as pw:
 try:
  b,p=open_test(pw,R)
  R['default']=p.evaluate("()=>({mode:m.city.state.celMode,switcher:!!document.querySelector('#cel-mode'),a:m.city.state.ablation})")
  cap('default')
  # Actual clear with delete by clicking the real button. Verify that each actual action is consumed.
  old=snap('before_delete')
  for i in range(7):
   target='#selected-remove' if rect('#selected-remove')['atCenter']=='selected-remove' else '#remove-selected'
   R['delete_button_'+str(i)]=rect(target)
   p.locator(target).click(timeout=6000)
   settle(p);s=snap('delete'+str(i+1))
   if s['n']!=old['n']-1:break
   old=s
  if old['n']==0:
   R['empty_controls']={s:rect(s) for s in ['#remove-selected','#selected-remove','#selected-move','#undo']}
   cap('empty')
   p.keyboard.press('Delete');settle(p);snap('empty_delete_key')
   p.locator('#undo').click();settle(p);snap('undo_empty')
   p.keyboard.press('Backspace');settle(p);snap('backspace_last')
   p.locator('#add-glass').click();settle(p);a=point(p,wp(-2,2.55));R['placement']=a
   p.mouse.click(*a['screen']);p.keyboard.press('Escape');settle(p);s=snap('glass_rebuild')
  else:
   p.locator('#add-glass').click();a=point(p,wp(-2,2.55));R['placement']=a
   p.mouse.click(*a['screen']);p.keyboard.press('Escape');settle(p);s=snap('glass_place')
  R['panes']=s['metrics']['glassPaneCount']
  for light in ['original','dusk','night']:
   p.locator('#menu summary').click() if p.locator('#menu').get_attribute('open') is None else None
   p.select_option('#lighting',light)
   for mode in ['realistic','cel_crisp']:
    p.evaluate("mode=>m.setCelModeDiagnostic(mode)",mode)
    cap(light+'-'+mode+'-glass');p.evaluate('m.glassGroup.visible=false');cap(light+'-'+mode+'-hidden');p.evaluate('m.glassGroup.visible=true');persist(R,'probe')
  R['complete']=True
 finally:persist(R,'probe')
