from standalone import *
os.environ['VW_URL']=(OUT.parent/'Vector-World-Corner.html').as_uri()
import base64
from PIL import Image,ImageChops
R={}
def cap(name):
 d=p.evaluate("""()=>{const gl=m.renderer.getContext();m.renderer.render(m.manual.parent,m.camera);return {png:canvas.toDataURL(),gl:gl.getError(),w:m.city.uniforms.uFc.value.w,rev:m.board.revision,n:m.board.list().length,history:m.board.historyDepth,ghost:m.placementGhost.visible,buffers:geo(m.baked.geometry)}}""")
 (OUT/(name+'.png')).write_bytes(base64.b64decode(d.pop('png').split(',')[1]));R[name]=d;persist(R,'root')
def diff(a,b):
 return sum(x!=(0,0,0) for x in ImageChops.difference(Image.open(OUT/(a+'.png')).convert('RGB'),Image.open(OUT/(b+'.png')).convert('RGB')).getdata())
with sync_playwright() as pw:
 try:
  b,p=open_test(pw,R)
  p.locator('#menu summary').click()
  p.select_option('#cel-mode','realistic');cap('A1')
  p.select_option('#cel-mode','cel_crisp');cap('B')
  p.select_option('#cel-mode','realistic');cap('A2')
  p.select_option('#cel-mode','cel_crisp');p.locator('#menu summary').click()
  p.locator('#draw-path').click()
  line=pts(p,wp(-4),wp(4))
  cap('before')
  p.mouse.move(*line[0]);p.mouse.down();p.mouse.move(*line[1],steps=4);settle(p)
  R['previewState']=state(p);cap('ghost')
  p.mouse.up();settle(p);R['placedState']=state(p);cap('placed')
  p.locator('#undo').click();settle(p);R['undoState']=state(p);cap('undo')
  R['pixels']={k:diff(a,b) for k,a,b in [('cel','A1','B'),('celRestore','A1','A2'),('ghost','before','ghost'),('placed','before','placed'),('undo','before','undo')]}
  print(R['pixels'],flush=True)
 finally:persist(R,'root')
