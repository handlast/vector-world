from probe import *
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=str(exe),headless=True,args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-background-networking'])
 p,err,net=open_page(b)
 # Pause animation frames only in the test browser. This ensures we can
 # select a style while construction animation is still in progress.
 p.evaluate("""()=>{window.savedRAF=requestAnimationFrame; window.savedCAF=cancelAnimationFrame; window.frozen=new Map(); let n=1000000; window.requestAnimationFrame=fn=>{frozen.set(++n,fn);return n};window.cancelAnimationFrame=id=>frozen.delete(id);}""")
 pv=place(p,False,'wood')
 assert p.evaluate('m.getAppearanceFeedback().active')
 before=p.evaluate('snap()')
 write('before',{'revision':before['revision'],'art':before['art'],'menu':p.locator('#art').input_value(),'appearance':p.evaluate('m.getAppearanceFeedback()'),'geometryCanonical':p.evaluate('m.manual.geometry===m.baked.geometry')})
 p.evaluate("""()=>{window.old=m.city;window.disposeHits=0;window.newDispose=0;let throwOnce=true;window.throwListener=()=>{disposeHits++;if(throwOnce){throwOnce=false;throw Error('Sol injected active animation disposal failure')}};m.manual.geometry.addEventListener('dispose',throwListener);window.candidates=[];let add=T.Group.prototype.add;T.Group.prototype.add=function(o,...a){if(this.name==='tokyo-city'&&!candidates.includes(this)){candidates.push(this);o.geometry?.addEventListener('dispose',()=>newDispose++);}return add.call(this,o,...a)};}""")
 menu(p,True,False)
 p.locator('#art').focus();p.keyboard.press('End')
 p.wait_for_timeout(100)
 result=p.evaluate("""()=>({art:m.city.district.art??'stock',selector:document.querySelector('#art').value,appearance:m.getAppearanceFeedback(),sameCity:m.city===old,cityCount:scene.children.filter(x=>x.name==='tokyo-city').length,oldInScene:old.group.parent===scene,canonical:m.manual.geometry===m.baked.geometry,revision:m.board.revision,frozen:frozen.size,disposeHits,newDispose,candidates:candidates.map(x=>({parent:!!x.parent,children:x.children.length})),status:document.querySelector('footer').innerText})""")
 write('after injected error',result);write('pageerrors',err)
 assert result['art']=='stock' and result['selector']=='terrace' and result['appearance']['active'] and not result['canonical'] and result['disposeHits']==1 and result['newDispose']==0 and result['candidates'][0]['children']>0 and len(err)==1
 assert result['revision']==before['revision']
 p.screenshot(path=root/'appearance-fault.png')
 # Restore test instrumentation and recover using actual UI Home then End.
 p.evaluate("""()=>{m.manual.geometry.removeEventListener('dispose',throwListener);delete T.Group.prototype.add;window.requestAnimationFrame=savedRAF;window.cancelAnimationFrame=savedCAF;}""")
 p.keyboard.press('Home');p.keyboard.press('End');p.wait_for_timeout(150)
 r=p.evaluate("""()=>({art:m.city.district.art??'stock',selector:document.querySelector('#art').value,appearance:m.getAppearanceFeedback(),canonical:m.manual.geometry===m.baked.geometry,revision:m.board.revision})""")
 write('manual retry recovers',r)
 assert r['art']==r['selector']=='terrace' and r['canonical'] and not r['appearance']['active']
 assert not net
 b.close()
