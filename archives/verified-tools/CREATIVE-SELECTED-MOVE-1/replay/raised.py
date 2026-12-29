from move import *
with sync_playwright() as w:
 b=browser(w);t=Trial(b,(1280,800),False);p=t.p;j=t.js
 def put(tool,xyz,rev):
  p.click('#add-'+tool);q=j('xyz=>pt(...xyz)',xyz);p.mouse.move(*q);a=j('m.getPlacementPreview()')
  assert a['valid']
  p.mouse.click(*q);p.wait_for_function('!m.getAppearanceFeedback().active && m.board.revision==='+str(rev))
  assert t.state()['record']['part']==a['part'];return a
 slab=put('slab',[3.3,.18,-1.4],8)
 xyz=j('mt.manualTiltFrame(m.board.get(m.selected).part).topCenter')
 beam=put('beam',xyz,9)
 assert beam['support']['id']==slab['part']['id'] and xyz[1]>.18
 p.keyboard.press('Escape');p.click('#tilt');p.click('#rotate-plus');p.click('#rotation-apply')
 h=j('mt.manualTiltFrame(m.board.get(m.selected).part).lowestY');assert abs(h-xyz[1])<1e-6
 log('raised',beam['support'],h)
 t.positive('raised-tilted',[-35,-15])
 t.close()
 t=Trial(b,(430,900),True);p=t.p;j=t.js
 for xyz in [(0,2.79,-.1),(-1,2.79,-.3),(1,2.79,-.3),(0,2.79,.5)]:
  q=j('xyz=>pt(...xyz)',xyz)
  if j('q=>document.elementFromPoint(...q)===c',q):
   p.touchscreen.tap(*q)
   if j('m.selected')=='corner/顶棚':break
 assert j('m.selected')=='corner/顶棚'
 log('touch selection',q,j('moves'))
 t.positive('raised-roof',[20,-12])
 t.close();b.close()
