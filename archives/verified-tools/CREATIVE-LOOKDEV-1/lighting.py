from common import *
A='neutral_clear_day'; B='warm_oblique_dusk'
def select(p,key):
 menu(p)
 p.select_option('#lighting',key)
 assert p.input_value('#lighting')==key
 assert p.evaluate("""key=>{
  const c=m.city,u=c.uniforms,s=scene.children.find(x=>x.isDirectionalLight),h=scene.children.find(x=>x.isHemisphereLight);
  const dir=s.position.clone().sub(s.target.position).normalize();
  const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
  const stock=key==='original';
  return c.state.preset===(stock?'day':key) && u.uSharedSky.value===+['neutral_clear_day','warm_oblique_dusk'].includes(key)
  && c.group.children.every(x=>x.material.uniforms===u) && (Array.isArray(m.manual.material)?m.manual.material[0]:m.manual.material)===c.blockBatches[0].mesh.material
  && (stock ? same(s.position.toArray(),[5,9,4]) : dir.distanceTo(u.uSunDir.value)<1e-10 && s.shadow.camera.getWorldDirection(new T.Vector3()).negate().distanceTo(dir)<1e-9
   && same(s.color.toArray(),u.uSunCol.value.toArray()) && same(h.color.toArray(),u.uSkyCol.value.toArray()) && same(h.groundColor.toArray(),u.uGndCol.value.toArray()) && h.intensity===u.uAmbI.value)
  && m.renderer.getContext().getError()===0
 }""",key),key
def watch(p):
 p.evaluate("""()=>{
 const c=m.city,u=c.uniforms;
 window.ref={c,tex:u.uShadow.value,ao:u.uAO.value,lf:u.uLightField.value,mat:c.blockBatches[0].mesh.material,manual:m.manual.geometry,head:m.board.historyHead,dir:u.uSunDir.value,meshes:c.group.children.map(x=>[x,x.geometry,x.material]),n:c.state.bakes.shadow_ms.length};
 const released=window.drops={};
 for(const [key,obj] of Object.entries({shadow:ref.tex,ao:ref.ao,lf:ref.lf,mat:ref.mat,manual:ref.manual,glass:m.creativeGlass,map:scene.children.find(x=>x.isDirectionalLight).shadow.map,platform:m.platform.material,block:c.blockBatches[0].mesh.geometry}))obj.addEventListener('dispose',()=>released[key]=(released[key]||0)+1)
 }""")
def same(p):
 assert p.evaluate("""()=>m.city===ref.c && m.city.state.sun.tex===ref.tex && m.board.historyHead===ref.head && m.manual.geometry===ref.manual && m.city.state.bakes.shadow_ms.length===ref.n && !Object.keys(drops).length""")
def finish(p,err):
 watch(p)
 n=p.evaluate("""()=>{const key=m.city.state.preset;m.close();m.close();document.querySelector('#lighting').value='day';document.querySelector('#lighting').dispatchEvent(new Event('change'));document.querySelector('#district').requestSubmit();return [drops,m.city===ref.c,key===m.city.state.preset]}""")
 assert n==[dict.fromkeys(['shadow','ao','lf','mat','manual','glass','map','platform','block'],1),True,True],n
 assert not err,err
 print('PASS close twice + inert events',n,'network and console',err,flush=True)
 p.close()
def invariant(a,b):
 for k in ['cam','proj','seed','city','street','manual','board','revision','selected']:assert a[k]==b[k],k
def compare(a,b):
 for k in a:assert a[k]==b[k],(k,str(a[k])[:100],str(b[k])[:100])
def run():
 with sync_playwright() as pw:
  b=browser(pw)
  p,err=page(b)
  print('version',b.version,flush=True)
  first=snap(p,'default-home');compare(first,json.loads((OUT/'old-home.json').read_text()))
  menu(p);p.click('#street');menu(p,False)
  old=snap(p,'default-street');compare(old,json.loads((OUT/'old-street.json').read_text()))
  menu(p);p.screenshot(path=OUT/'menu.png')
  watch(p)
  for key in ['day','original','day']:
   select(p,key);same(p)
  print('PASS original versus day share city bake, platform direction synchronized only on opt-in',flush=True)
  watch(p)
  select(p,A)
  assert p.evaluate('drops')=={'shadow':1}
  assert p.evaluate('m.city.uniforms.uSunDir.value===ref.dir && m.city.uniforms.uAO.value===ref.ao && m.city.uniforms.uLightField.value===ref.lf && m.manual.geometry===ref.manual && ref.meshes.every(([x,g,r])=>x.geometry===g&&x.material===r)')
  a=snap(p,'street-A1');invariant(old,a)
  watch(p)
  p.evaluate("""()=>{let el=document.querySelector('#lighting');el.add(new Option('invalid','constructor'));el.value='constructor';el.dispatchEvent(new Event('change'));el.lastChild.remove()}""")
  assert p.input_value('#lighting')==A and p.locator('footer').get_attribute('data-level')=='error'
  same(p)
  p.evaluate("""()=>{let el=document.querySelector('#lighting');el.selectedIndex=-1;el.dispatchEvent(new Event('change'))}""")
  same(p);assert p.input_value('#lighting')==A
  p.evaluate("""()=>{window.realTimes=m.city.state.bakes.shadow_ms;m.city.state.bakes.shadow_ms=Object.freeze([...realTimes])}""")
  p.select_option('#lighting',B)
  assert p.input_value('#lighting')==A and p.locator('footer').get_attribute('data-level')=='error'
  p.evaluate("()=>{m.city.state.bakes.shadow_ms=realTimes}")
  same(p);compare(a,snap(p,'street-rejected'))
  print('PASS rejected injected prototype, empty selector and failed actual commit',flush=True)
  p.evaluate("""()=>ref.tex.addEventListener('dispose',()=>{throw Error('retired')})""")
  select(p,B)
  assert '旧影图' in p.locator('footer').inner_text() and p.evaluate('drops')=={'shadow':1}
  warm=snap(p,'street-B');invariant(a,warm)
  select(p,A);compare(a,snap(p,'street-return'))
  for key in ['dusk','night','original']:
   select(p,key);s=snap(p,'street-'+key);invariant(a,s)
  compare(old,s)
  finish(p,err)
  b.close()
  b=browser(pw);p,err=page(b)
  menu(p);p.click('#street');select(p,A)
  compare(a,snap(p,'street-A2'));finish(p,err);b.close()
if __name__=='__main__':run()
