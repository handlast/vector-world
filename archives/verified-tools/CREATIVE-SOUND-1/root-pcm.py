from playwright.sync_api import sync_playwright
from pathlib import Path
import json,re,base64
R=Path(__file__).resolve().parent
html=(R/'repacked/Vector-World-Corner.html').read_text()
src=json.loads(re.search('<script type="importmap">(.*?)</script>',html)[1])['imports']['corner/tools/creative_corner/placement_sound.mjs']
assert base64.b64decode(src.split(',')[1])==(R/'checkout/tools/creative_corner/placement_sound.mjs').read_bytes()
(R/'empty.html').write_text('<button id="test">test</button>')
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=str(R.parent/'root-evidence-v32.RXOfpV/bin/chromium'),headless=True,args=['--disable-background-networking'])
 p=b.new_page();p.goto((R/'empty.html').as_uri());p.evaluate("async src=>window.A=await import(src)",src)
 rows=p.evaluate("""async()=>{let out=[];for(let [role,n] of [['wood',1],['tile',1],['concrete',1],['metal',1],['glass',1],[null,1],['concrete',4],['wood',32],['glass',16]]){let c=new OfflineAudioContext(1,12000,48000),m=A.createPlacementMixer(c);for(let i=0;i<n;i++)m.strike(role,7);let a=(await c.startRendering()).getChannelData(0);let sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',a.buffer)),x=>x.toString(16).padStart(2,'0')).join('');out.push({role,n,peak:Math.max(...a.map(Math.abs)),nonzero:a.filter(x=>Math.abs(x)>1e-4).length,finite:a.every(Number.isFinite),sha});m.dispose()}return out}""")
 print(json.dumps(rows));assert len({x['sha'] for x in rows[:6]})==6 and all(0<x['peak']<=.25 and x['finite'] for x in rows)
 b.close()
