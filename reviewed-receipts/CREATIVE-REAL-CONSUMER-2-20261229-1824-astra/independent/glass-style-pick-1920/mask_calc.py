from PIL import Image
import numpy as np, json
from pathlib import Path
p=Path(__file__).resolve().parent
out={}
for light in ('original','dusk','night'):
    f=[p/(light+'-'+m+'-'+v+'.png') for m in ['realistic','cel_crisp'] for v in ['glass','hidden']]
    a,b,c,d=[np.asarray(Image.open(z).convert('RGB')).astype(np.int16) for z in f]
    mask=(a!=b).any(2)|(c!=d).any(2)
    out[light]={'paneMask':int(mask.sum()),'modeChangedInMask':int(((a!=c).any(2)&mask).sum()),'wholeModeDiff':int((a!=c).any(2).sum()),'meanOverlayDiff':float(np.abs((a-b)-(c-d))[mask].mean())}
print(json.dumps(out,indent=2))
