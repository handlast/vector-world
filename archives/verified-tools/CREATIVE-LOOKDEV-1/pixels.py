import hashlib, json, pathlib
from PIL import Image
import numpy as np
d=pathlib.Path('evidence')
def rgba(t):
 r=np.array(Image.open(d/(t+'.png')).convert('RGBA'))
 if not t.endswith('-pane-off'):assert hashlib.sha256(r.tobytes()).hexdigest()==json.loads((d/(t+'.json')).read_text())['pixels']
 return r
def compare(a,b):
 x=rgba(a);y=rgba(b)
 diff=np.abs(x.astype('int16')-y)[:,:,:3]
 n=int((diff>0).any(axis=2).sum())
 return dict(a=a,b=b,changed=n,total=x.shape[0]*x.shape[1],mae=float(diff.mean()),RGB=diff.mean(axis=(0,1)).tolist())
def main():
 checks=[]
 for a,b in [('old-home','default-home'),('old-street','default-street'),('old-street','street-original'),('street-A1','street-return'),('street-A1','street-A2'),('build-A1','build-return'),('build-A1','build-A2'),('build-A1','seed-11'),('build-original','build-restored')]:
  k=compare(a,b);assert k['changed']==0;checks.append(k)
 for a,b in [('street-A1','street-B'),('build-A1','build-B'),('street-A1','old-street'),('build-A1','build-original'),('street-A1','street-A1-sky-off'),('street-B','street-B-sky-off'),('build-A1','build-A1-pane-off'),('build-B','build-B-pane-off')]:
  k=compare(a,b);assert k['changed']>1000;checks.append(k)
 print(json.dumps(checks,indent=2))
if __name__=='__main__':main()
