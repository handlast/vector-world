from pathlib import Path
from PIL import Image
import json,hashlib,numpy as np
out=Path(__file__).resolve().parent
runs=['A1','B','A2']
cases=['street-day','street-dusk','street-night','street-clear','street-warm','row-day','row-dusk','row-night']
runs_data={k:json.loads((out/k/'result.json').read_text()) for k in runs}
diffs={}
for k,d in runs_data.items():
 assert d['complete'] and not d['external'] and not d['errors']
 assert d['initial']==['cel_crisp',7,7,True] and list(d['shots'])==cases
 assert d['fixture']==runs_data['A1']['fixture']
 assert d['htmlSHA256']==next(l.split()[0] for l in (out/'objects.log').read_text().splitlines() if l.endswith(k+'.html'))
 lines=sorted(l[1:] for l in (out/'forward.patch').read_text().splitlines() if l.startswith('+ ' if k=='B' else '- '))
 assert len(lines)==5 and d['compiledLines']==lines
 for case,f in d['shots'].items():
  assert f['gl']==0 and all(f['links']) and f['links'] and len(f['links'])==len(f['compiled'])
  assert all(sorted(s['stage'] for s in pair)==[35632,35633] and all(s['ok'] for s in pair) for pair in f['compiled'])
  assert sorted({line for pair in f['compiled'] for q in pair for line in q['lines']})==lines
  assert f['sharedSky']==int(case in ['street-clear','street-warm'])
  for field in ['pos','look','fov','mode','preset','night','fc','abl','tex','rev','n','gpu','order','sharedSky']:
   assert f[field]==runs_data['A1']['shots'][case][field],(case,k,field)
for case in cases:
 imgs=[]
 for run in runs:
  file=out/run/(case+'.png')
  assert hashlib.sha256(file.read_bytes()).hexdigest()==runs_data[run]['shots'][case]['sha256']
  img=np.asarray(Image.open(file).convert('RGBA'),dtype=np.int16)
  assert img.shape==(340,544,4)
  imgs.append(img)
 d={}
 for a,b in [(0,1),(1,2),(0,2)]:
  x=np.abs(imgs[a]-imgs[b])
  mask=x.max(axis=2)>0
  record={'changedPixels':int(mask.sum()),'peak8bit':int(x.max()),'examples':[{'xy':[int(i),int(j)],'from':imgs[a][j,i].tolist(),'to':imgs[b][j,i].tolist()} for j,i in np.argwhere(mask)[:8]]}
  d[runs[a]+'_'+runs[b]]=record
 diffs[case]=d
print(json.dumps(diffs,indent=2))
assert all(x['A1_A2']['changedPixels']==0 for x in diffs.values())
