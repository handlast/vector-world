from pathlib import Path
import hashlib,re,json,base64,sys
root=Path(sys.argv[1]).resolve()
ev=root/'evidence'
def read(name):return (ev/name).read_text()
def h(data):return hashlib.sha256(data).hexdigest()
def modules(html):
 s=html.read_text()
 assert not re.search(r'<(?:script|iframe|img|link|audio|video)\b[^>]+(?:src|href)=(?!"data:)',s,re.I)
 items=json.loads(re.search(r'<script type="importmap">(.*?)</script>',s)[1])['imports']
 assert all(x.startswith("data:text/javascript;base64,") for x in items.values())
 return {k:h(base64.b64decode(v.split(',')[1],validate=True)) for k,v in items.items()}
a=root/'baseline.html';b=root/'out/Vector-World-Corner.html'
assert h(a.read_bytes())=='9e9c912a2752cb223491b2d21dd184d9d8f59f5d27afeb421df15a430e505e00'
assert h(b.read_bytes())=='d4efe0f8acb9010cab7601bdc980fc8c62fdb4be514621c63b0a6ded1c98a7db'
old,new=modules(a),modules(b)
assert len(old)==36 and old.keys()==new.keys()
assert {x for x in old if old[x]!=new[x]}=={'corner/tools/creative_corner/'+n+'.mjs' for n in ('app','button_action')}
assert new['corner/web/tw-buildings/city/editor/pointer_transaction_events.mjs']=='bcde111483f4c66458594c67ab73b25eebedd9cdd877b5e4c8868bd6b54f2568'
print('36 inline modules, 34 unchanged including VW597')
for name,total in [('city',63),('material',15),('regression',26),('sound',3),('597',5)]:
 log=read(name+'.log')
 assert re.search(r'pass +'+str(total)+r'$',log,re.M) and re.search(r'fail +0$',log,re.M)
print('112 old tests passed')
rows=json.loads(read('B-edge.json'))
assert len(rows)==8 and len({(tuple(x['viewport']),x['scenario']) for x in rows})==8
for x in rows:
 assert not x['errors'] and not x['external'] and x['before']==x['after'] and x['after']['rev']==7
 assert any(t['type']=='pointerup' and t['target']=='confirm-placement' and t['actual']=='touch-actions' for t in x['events'])
print('Confirm outside release 0/8 writes')
snaps=[];actions=[]
for s in ['A1','B','A2']:
 cases=[(k,json.loads(v)) for k,v in (line.split(' ',1) for line in read(s+'-cases.log').splitlines())]
 slips=[v for k,v in cases if k.startswith('slip')]
 mode=[v for k,v in cases if k=='states']
 assert mode==([[False,True,True,True]]*2 if s=='B' else [[False,True,False,True]])
 assert len(slips)==(8 if s=='B' else 1)
 assert all(bool(x['post']['ghost'])==(s=='B') for x in slips)
 assert all(any(e['name']=='click' and e['trusted'] for e in x['events']) for x in slips)
 print(s,'cancel slips',len(slips),'ghosts kept',sum(x['post']['ghost'] for x in slips),'held Enter',mode)
 if s=='B':
  assert [v['size'] for k,v in cases if k=='PASS']==[[414,896],[360,740]]
  for size in ([414,896],[360,740]):
   t=[(k,v) for k,v in cases if isinstance(v,dict) and v.get('size')==size and 'post' in v]
   assert sum(k.startswith('valid-') for k,v in t)==6
   assert sum(v['expected']=='camera' for k,v in t)==8
   assert sum(v['expected'] in ('switch','keep','blur') for k,v in t)==17
   assert all(v['post']['depth']==v['post']['revision']==v['post']['parts']==7 and not any(v['post'][a] for a in ('starts','plays','frames','gl','head')) for k,v in t)
   print('  ',size,'6 intended cancels, 8 camera checks, 17 counterexamples, zero writes, sound or animation')
 data=[json.loads(x) for x in read(s+'-matrix.jsonl').splitlines()]
 assert sum(x[0]=='PASS' for x in data)==(3 if s=='B' else 1)
 snaps.append([x for x in data if x[0]=='snapshot'])
 center=next(x for x in data if x[0]=='center')
 actions.append(([t[0:10] for t in center[3]],center[4],bool(center[5]),center[2]['rev']))
 if s=='B':
  checks=[x for x in data if len(x)==7 and isinstance(x[1],dict)]
  pos=[x for x in checks if x[2]['rev']==x[1]['rev']+1];neg=[x for x in checks if x[2]['rev']==x[1]['rev']]
  assert len(pos)==11 and len(neg)==24
  assert all(len(x[4])==int(x[0]!='mute') and bool(x[5])==(x[0]!='mute') and x[6] for x in pos)
  assert all(not x[4] and not x[5] and not x[6] for x in neg)
  print('  R1 matrix 11 valid (10 with nonzero PCM + 1 muted) and 24 rejected, no extra motion or sound')
assert len(snaps[0])==2 and snaps[0]==snaps[1]==snaps[2]
assert actions[0]==actions[1]==actions[2]
print('A1=B=A2 preview and build, RGBA and geometry/source',[(i[1],i[2],i[3]) for i in snaps[0]])
print('A1=B=A2 same events except time, sound starts, PCM presence and revision',actions[0])
assert json.loads(read('old.json'))==json.loads(read('on.json'))
for n in ['old','on']:
 x=json.loads(read(n+'-trace.json'))
 assert len(x['events'])==5 and {v[0] for v in x['pcm']}=={1,2,3,4,5}
print('Five materials, real PCM, same board and pixels',json.loads(read('on.json'))['pixels'])
print('PASS')
