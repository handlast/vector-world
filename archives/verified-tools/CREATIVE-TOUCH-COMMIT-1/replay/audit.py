import sys,json,re,hashlib,base64
from pathlib import Path
root=Path(sys.argv[1]).resolve()
e=root/'evidence'
def read(name):return (e/name).read_text()
def h(b):return hashlib.sha256(b).hexdigest()
def lines(name):return [json.loads(x) for x in read(name).splitlines()]
def imports(path):
 s=path.read_text()
 assert not re.search(r'<(?:script|img|iframe|link|audio|video)\b[^>]+(?:src|href)=(?!"data:)',s,re.I)
 m=json.loads(re.search(r'<script type="importmap">(.*?)</script>',s)[1])['imports']
 assert all(v.startswith('data:text/javascript;base64,') for v in m.values())
 return {k:base64.b64decode(v.split(',')[1],validate=True) for k,v in m.items()}
old=imports(root/'baseline.html');new=imports(root/'out/Vector-World-Corner.html')
assert set(old)<=set(new)
assert [key for key in old if old[key]!=new[key]]==['corner/tools/creative_corner/app.mjs']
assert set(new)-set(old)=={'corner/tools/creative_corner/button_action.mjs','corner/web/tw-buildings/city/editor/pointer_transaction_events.mjs'}
for path,digest in [('web/tw-buildings/city/editor/pointer_transaction_events.mjs','bcde111483f4c66458594c67ab73b25eebedd9cdd877b5e4c8868bd6b54f2568'),('tools/tests/vw597_pointer_transaction_events.test.mjs','99d28dfe25c0b468015a994f64025e4a19c272d25536ab64a3e7ff554a5245cd')]:
 assert h((root/'checkout'/path).read_bytes())==digest
 if path.startswith('web/'):assert h(new['corner/'+path])==digest
print('inline only, 33 unchanged modules, 1 modified app, 2 added imports incl exact VW597')
snaps=[]
for stage in ('A1','B','A2'):
 rows=json.loads(read(stage+'-edge.json'))
 assert len(rows)==8 and {(tuple(x['viewport']),x['scenario']) for x in rows}=={(size,'edge_'+side) for size in [(430,900),(360,740)] for side in ('left','right','top','bottom')}
 for x in rows:
  a,b=x['before'],x['after'];f=x['events']
  assert not x['errors'] and not x['external'] and a['gl']==b['gl']==0
  assert a['preview'] and a['ghost'] and a['n']==a['rev']==a['head']==7 and a['feedback']['audioPlays']==0
  assert any(t['type']=='pointerdown' and t['target']==t['actual']=='confirm-placement' for t in f)
  assert any(t['type']=='pointerup' and t['target']=='confirm-placement' and t['actual']=='touch-actions' for t in f)
  if stage=='B':assert a==b
  else:assert b['n']==b['rev']==b['head']==8 and b['feedback']['audioPlays']==1
 print(stage,'8 outside releases, actual commits',sum(x['after']['rev']-7 for x in rows),'clicks',sum(t['type']=='click' for x in rows for t in x['events']))
 matrix=lines(stage+'-matrix.jsonl')
 snaps.append([r for r in matrix if r[0]=='snapshot'])
 assert len(snaps[-1])==2 and sum(r[0]=='PASS' for r in matrix)==(3 if stage=='B' else 1)
 if stage=='B':
  result=[r for r in matrix if len(r)==7 and isinstance(r[1],dict)]
  pos=[r for r in result if r[2]['rev']==r[1]['rev']+1]
  neg=[r for r in result if r[2]['rev']==r[1]['rev']]
  assert len(pos)==11 and len(neg)==24
  assert all(not r[4] and not r[5] and not r[6] for r in neg)
  assert all(len(r[4])==int(r[0]!='mute') and bool(r[5])==(r[0]!='mute') and r[6] for r in pos)
  assert all(r[1]['valid'] and r[2]['valid'] for r in neg if r[0].startswith('outside-'))
  print('B valid',len(pos),[r[0] for r in pos])
  print('B rejected',len(neg),[r[0] for r in neg])
  print('B actual starts / nonzero PCM / appearance',sum(len(r[4]) for r in pos),sum(bool(r[5]) for r in pos),sum(bool(r[6]) for r in pos))
assert snaps[0]==snaps[1]==snaps[2]
print('A1=B=A2 true preview & placed, RGBA and source/geometry',[(r[1],r[2],r[3]) for r in snaps[0]])
assert json.loads(read('old.json'))==json.loads(read('on.json'))
for n in ('old','on'):
 t=json.loads(read(n+'-trace.json'))
 assert len(t['events'])==5 and {x[0] for x in t['pcm']}==set(range(1,6))
print('five materials same scene, board, buffers, RGBA',json.loads(read('on.json'))['pixels'])
assert len(lines('A-controls.log'))==3 and len(lines('B-controls.log'))==7
assert all(x[1] for x in json.loads(read('tilt/evidence.json')))
print('tilt, rotation, size, undo',len(json.loads(read('tilt/evidence.json'))),'checks')
for name,total in [('city',63),('material',15),('regression',26),('sound',3),('597',5)]:
 log=read(name+'.log')
 assert re.search(r'pass +'+str(total)+r'$',log,re.M) and re.search(r'fail +0$',log,re.M)
print('Node 107 + 5 passed')
print('Rapid',re.search(r'gap ms .*',read('rapid.log'))[0])
assert 'errors/network []' in read('rapid.log')
print('PASS')
