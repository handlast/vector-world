from standalone import *
os.environ['VW_URL']=(OUT/'Vector-World-Corner.html').as_uri()
R={}
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def sub(a,b):return [x-y for x,y in zip(a,b)]
def norm(a):return math.sqrt(dot(a,a))
def snap():
 s=state(p)
 s['target']=p.evaluate('m.getCameraTarget()')
 s['cameraPos']=s['camera'][:3]
 return s
def save(k,s):
 R[k]=s;persist(R,'keyboard_probe')
 print(k, s.get('rev'), s.get('n'),s.get('cameraPos'), flush=True)
 return s
def near(a,b,eps=1e-6):
 assert norm(sub(a,b))<eps,(a,b)
def unchanged(a,b):
 for k in ['rev','n','head','rows','realBuffers']:
  assert a[k]==b[k],(k,a[k],b[k])
def cam_same(a,b):
 near(a['camera'],b['camera']);near(a['target'],b['target'])
def cam_shift(a,b,expected=None):
 d=sub(b['cameraPos'],a['cameraPos']);t=sub(b['target'],a['target'])
 near(d,t);near(b['camera'][3:],a['camera'][3:])
 assert abs(d[1])<1e-8 and norm(d)>0.001,d
 if expected:
  assert dot(d,expected)/norm(d)>.995,(d,expected)
 unchanged(a,b)
 return d
def hold(keys,wait=.22):
 for key in keys:p.keyboard.down(key)
 p.wait_for_timeout(int(wait*1000))
 for key in reversed(keys):p.keyboard.up(key)
 settle(p)
def home():
 # Home is available via the existing menu, no programmatic camera writes.
 p.locator('#menu summary').click();p.locator('#home').click();p.locator('#menu summary').click();settle(p)
 # Existing home button retains last focus; keyboard should activate from that ordinary button.
with sync_playwright() as pw:
 try:
  b,p=open_test(pw,R);p.set_viewport_size({'width':820,'height':600});settle(p)
  assert p.evaluate('m.camera.isPerspectiveCamera && m.getCameraTarget().length===3')
  home()
  root=save('before',snap())
  f=sub(root['target'],root['cameraPos']);f[1]=0;f=[x/norm(f) for x in f]
  r=[-f[2],0,f[0]]
  for key,expected in [('w',f),('a',[-x for x in r]),('s',[-x for x in f]),('d',r)]:
   a=save(key+'_start',snap())
   hold([key],.25);c=save(key+'_end',snap())
   cam_shift(a,c,expected)
   p.wait_for_timeout(180);settle(p)
   z=save(key+'_released',snap());cam_same(c,z);unchanged(c,z)
  # Real browser diagonal over continuous frames. Measure direction after both trusted down events.
  a=snap();p.keyboard.down('w');p.keyboard.down('d');settle(p)
  k=save('diagonal_both_down',snap());p.wait_for_timeout(200);c=save('diagonal_both_held',snap())
  p.keyboard.up('d');p.keyboard.up('w');settle(p)
  diag=[(x+y)/math.sqrt(2) for x,y in zip(f,r)]
  cam_shift(k,c,diag)
  R['diagonalDeltaMeters']=norm(sub(c['cameraPos'],k['cameraPos']));persist(R,'keyboard_probe')
  # Menu and text entry must not move the camera.
  p.locator('#menu summary').click();a=save('menu_open',snap());hold(['w','a'],.18);c=save('menu_keys',snap());cam_same(a,c);unchanged(a,c)
  p.locator('#seed').focus();a=save('input_focus',snap());hold(['w'],.15);c=save('input_keys',snap());cam_same(a,c);unchanged(a,c)
  p.locator('#seed').blur();p.locator('#menu summary').click();settle(p)
  # Modifier and rejected synthetic keyboard event negative controls.
  a=snap();hold(['Control','w'],.12);c=save('control_w',snap());cam_same(a,c);unchanged(a,c)
  p.evaluate("document.body.dispatchEvent(new KeyboardEvent('keydown',{code:'KeyW',key:'w',bubbles:true}));")
  p.wait_for_timeout(100);c=save('synthetic_key',snap());cam_same(a,c);unchanged(a,c)
  # Escape must stop continuous panning, without resuming if autorepeat fires.
  home();p.keyboard.down('w');p.wait_for_timeout(180);save('before_escape',snap())
  p.keyboard.press('Escape');es=save('escape_stopped',snap())
  p.keyboard.down('w');p.wait_for_timeout(180);settle(p);es2=save('escape_repeat_blocked',snap())
  cam_same(es,es2);unchanged(es,es2);p.keyboard.up('w')
  # Camera on existing selected object, edit action remains usable; create drag on real visible platform.
  home();p.locator('#draw-path').click();settle(p)
  p1,p2=pts(p,wp(-2.0),wp(1.6))
  a=save('drawing_start',snap())
  p.mouse.move(*p1);p.mouse.down();p.mouse.move(*p2,steps=4);settle(p)
  g=save('drawing_ghost',snap())
  assert g['gesture']['active'] and g['gesture']['visible'],g['gesture']
  hold(['w'],.20);z=save('drawing_key_blocked',snap());cam_same(g,z);unchanged(g,z)
  p.mouse.up();settle(p);c=save('drawing_commit',snap())
  assert c['rev']==a['rev']+1 and c['n']==a['n']+1
  p.keyboard.press('Control+z');settle(p)
  u=save('drawing_undo',snap());assert u['realBuffers']==a['realBuffers'] and u['n']==a['n']
  # Blur drops ongoing movement. Exercise app blur handler via explicit DOM event (not OS focus handoff).
  home();a=snap();p.keyboard.down('w');p.wait_for_timeout(200);beforeBlur=save('before_blur',snap())
  p.evaluate("window.dispatchEvent(new Event('blur'));")
  b1=save('blurred',snap());p.wait_for_timeout(200);settle(p);b2=save('after_blur',snap());cam_same(b1,b2)
  p.keyboard.up('w');unchanged(beforeBlur,b2)
  # Mouse orbit and wheel still update real camera, not the board.
  home();a=snap();p.mouse.move(660,280);p.mouse.down();p.mouse.move(700,300,steps=3);p.mouse.up();settle(p);c=save('mouse_orbit',snap());unchanged(a,c);assert norm(sub(a['camera'],c['camera']))>1e-3
  a=c;p.mouse.move(680,310);p.mouse.wheel(0,260);settle(p);c=save('mouse_wheel',snap());unchanged(a,c);assert norm(sub(a['cameraPos'],c['cameraPos']))>1e-3
  assert R['errors']==[] and R['external']==[] and c['gl']==0,(R['errors'],R['external'],c['gl'])
  R['complete']=True
  print('COMPLETE',flush=True)
 finally:persist(R,'keyboard_probe')
