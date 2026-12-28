from pathlib import Path
from playwright.sync_api import sync_playwright
import json
root=Path(__file__).resolve().parent
exe=root.parent/'path/to/chromium'
with sync_playwright() as w:
 b=w.chromium.launch(executable_path=str(exe),headless=True,args=['--disable-background-networking']);p=b.new_page()
 p.goto((root/'standalone-probe.html').as_uri())
 rows=p.evaluate("""async()=>{let A=await import('corner/tools/creative_corner/placement_sound.mjs');let rows=[];for(const [role,seed]of [[null,19],['wood',19],['tile',19],['concrete',19],['metal',19],['glass',19],['wood',19],['wood',20]]){let c=new OfflineAudioContext(1,12000,48000),m=A.createPlacementMixer(c);m.strike(role,seed);let d=(await c.startRendering()).getChannelData(0);rows.push({role,seed,sha:[...new Uint8Array(await crypto.subtle.digest('SHA-256',d.buffer))].map(x=>x.toString(16).padStart(2,'0')).join(''),peak:d.reduce((v,x)=>Math.max(v,Math.abs(x)),0),sampleCount:d.filter(x=>Math.abs(x)>1e-4).length,tail:d.slice(7400).reduce((v,x)=>Math.max(v,Math.abs(x)),0)});m.dispose()}return rows}""")
 print(json.dumps(rows));assert len(set(r['sha'] for r in rows[:6]))==6 and rows[1]['sha']==rows[-2]['sha']!=rows[-1]['sha'] and all(0<r['peak']<=.25 and r['tail']==0 for r in rows)
 b.close()
