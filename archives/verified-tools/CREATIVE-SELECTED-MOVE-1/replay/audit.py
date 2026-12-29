"""Verify original logs or an independent run.sh replay."""
from pathlib import Path
import json,math,re,sys,hashlib
from PIL import Image
E=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parents[1]/'evidence'
def txt(f):return (E/f).read_text()
def data(f):return json.loads(txt(f))
def rows(f):return [json.loads(l) for l in txt(f).splitlines() if l.startswith('["')]
assert 'byte-identical A1 and A2, B matches delivery twice' in txt('rebuild.log')
assert [int(q) for q in re.findall(r'pass +(\d+)',txt('node.log'))]==[63,15,26,3,5]
assert 'pass 16' in txt('core.log')
for f,n in [('selected',32),('tilt',15)]:
 checks=data(f+'/evidence.json')
 assert len(checks)==n and all(r[1] for r in checks)
print('Rebuild A1 B A2 B passed. Node 112 + focused 16 (overlap), selected 32, preview tilt 15')
reference=None
for tag in ('A1','B','A2'):
 cases=data(tag+'-access.json')
 assert len(cases)==4
 norms=[];dist=[]
 for case in cases:
  a,z=case['before'],case['after'];d=math.dist(a['camera'],z['camera'])
  assert d>3.9 and a['rev']==a['depth']==7 and len(a['geometry'])==6 and not z['gl']
  assert all(a[k]==z[k] for k in ['rev','depth','selected','source','records','geometry'])
  q=case['isolatedCore']
  assert q['maxErr']<2e-7 and q['vertexSamples']==36 and q['revisionSequence']==[7,8,9]
  assert all(q[k] for k in ['sameSource','preNoWrite','unchangedOthers','previewEqualsCommitted','aba','sourceRestored'])
  assert not case['errors'] and not case['external'] and case['appUnchangedByProbe']
  dist.append(d);norms.append([case['start'],q,*[{k:v for k,v in r.items() if k!='footer'} for r in [a,z]]])
 matrix=rows(tag+'-matrix.jsonl')
 assert sum(r[0]=='PASS' for r in matrix)==(3 if tag=='B' else 1)
 snaps=[r for r in matrix if r[0]=='snapshot'];assert len(snaps)==2
 _,pre,post,trace,sounds,pcm,frames=next(r for r in matrix if r[0]=='center')
 assert post['frames']>0 and 0<max(r[1] for r in pcm)<=.25 and post['rev']==8 and post['plays']==post['starts']==1
 assert all(e[2] for e in trace) and sounds==[[8,'square','running']]
 summary=[norms,snaps,pre,{k:v for k,v in post.items() if k!='frames'},[e[:1]+e[2:10] for e in trace],sounds]
 if reference is None:reference=summary
 assert reference==summary,tag
 print(tag,'camera distances',dist,'preview/placed pixels',[r[2] for r in snaps],'nonzero PCM peak',max(r[1] for r in pcm))
 if tag=='B':
  tests=[r for r in matrix if len(r)==7 and isinstance(r[1],dict)]
  assert len(tests)==35 and sum(r[2]['rev']>r[1]['rev'] for r in tests)==11
  assert not next(r for r in tests if r[0]=='mute')[5]
edges=data('B-edge.json');assert len(edges)==8
for case in edges:
 z=case['after']
 assert z['rev']==z['n']==z['head']==7 and z['ghost'] and z['preview'] and not z['feedback']['audioPlays'] and not z['feedback']['active']
 assert any(r['type']=='pointerup' and r['target']=='confirm-placement' and r['actual']=='touch-actions' for r in case['events'])
 assert not case['errors'] and not case['external']
records=[(l.split(' ',1)[0],json.loads(l.split(' ',1)[1])) for l in txt('B-cases.log').splitlines()]
assert [r for k,r in records if k=='states']==[[False,True,True,True]]*2
cases=[r for k,r in records if k not in ('chromium','states','PASS')]
assert len(cases)==62 and sum(k=='PASS' for k,_ in records)==2
assert all(r['post']['revision']==r['post']['depth']==r['post']['parts']==7 and all(e['trusted'] for e in r['events']) for r in cases)
assert len(rows('B-controls.log'))==7
print('B controls 7, cancel/key 62, confirm 11+24, historical edges 8/8')
tests=sum([rows(f+'.log') for f in ['originals','families','raised','desktop','touch']],[])
pos=[r for r in tests if r[0]=='valid'];neg=[r for r in tests if r[0]=='rejected']
assert len(pos)==13 and len(neg)==27 and len(set(r[2] for r in neg))>=12
assert {r[1]:r[2]['children'] for r in pos if r[1].startswith('family-')}==dict(zip(['family-'+k for k in ['wood','tile','concrete','metal','glass']],[6,36,6,24,30]))
assert any(r[0]=='move-then-rotate-undo' for r in tests)
for _,label,test,(a,mid,v,z,u),events,pixels in pos:
 assert test['unchanged'] and test['exact'] and test['otherError']==0 and test['max']<2e-6 and test['grabErrorPx']<.001
 assert all(e[3] for e in events)
 assert all(a[k]==r[k] for k in ('n','id','cam','proj','plays','starts','motion','preset') for r in [mid,v,z,u])
 assert all(a[k]==r[k] for k in ('records','head','depth','rev','baked') for r in [mid,v])
 assert a['baked']==u['baked'] and a['record']['part']==u['record']['part'] and a['depth']==u['depth']==z['depth']-1
 assert v['visible']==z['baked']==test['expected'] and z['record']['part']==v['draft'] and z['rev']==a['rev']+1
 if pixels:
  assert pixels[0]==pixels[-1] and len(set(pixels))==3
  for tag,h in zip(('before','drag','built','undo'),pixels):
   assert hashlib.sha256(Image.open(E/(label+'-'+tag+'.png')).convert('RGBA').tobytes()).hexdigest()==h
 print(label,test['children'],test['vertices'],test['max'],test['grabErrorPx'],test['lowest'][1])
for _,size,label,a,z,tr in neg:
 assert all(a[k]==z[k] for k in 'rev depth head records id n baked visible plays starts motion'.split())
 assert not z['draft'] and z['onBoard'] and all(e[3] for e in tr)
 if label=='background-orbit':assert a['cam']!=z['cam']
assert len([r for r in tests if r[0]=='contacts' and len({e[0] for e in r[2] if e[2]})==2])==2
print('Move 13 valid including two recovery drags, 27 rejected across',len({r[2] for r in neg}),'conditions. Other vertex error 0.')
assert data('old.json')==data('on.json')
for f in ('old','on'):
 q=data(f+'-trace.json')
 assert len(q['events'])==5 and {i for i,x,*_ in q['pcm'] if 0<x<=.25}==set(range(1,6))
 assert 'PASS '+f+' offline []' in txt('five-'+f+'.log')
print('Five material placements, nonzero Web Audio PCM on every placement. PASS')
