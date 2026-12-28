from lighting import *
def rgb(name):return np.array(Image.open(OUT/(name+'.png')).convert('RGB')).astype('int16')
with sync_playwright() as pw:
 b=browser(pw);p,err=page(b)
 menu(p);p.click('#street')
 for code,key in [('A1',A),('B',B)]:
  select(p,key)
  tag='street-'+code
  ref=json.loads((OUT/(tag+'.json')).read_text())
  watch(p)
  p.evaluate('()=>{m.city.uniforms.uSharedSky.value=0}')
  off=snap(p,tag+'-sky-off')
  invariant(ref,off)
  p.evaluate('()=>{m.city.uniforms.uSharedSky.value=1}')
  same(p)
  compare(ref,snap(p,tag+'-sky-back'))
  delta=np.abs(rgb(tag)-rgb(tag+'-sky-off'))
  # Left bank of city windows, sky above the road, opaque stall board.
  for name,(x,y,w,h) in {'window':(96,255,58,78),'sky':(844,32,145,64),'board':(527,218,120,82)}.items():
   area=delta[y:y+h,x:x+w];print(tag,name,(x,y,w,h),'changed',np.any(area,axis=2).sum(),'of',w*h,'MAE',area.mean(axis=(0,1)).tolist())
   if name=='window':assert area.mean()>0.5
 finish(p,err);b.close()
