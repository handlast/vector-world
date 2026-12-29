from PIL import Image
import numpy as np,json
from pathlib import Path
D=Path(__file__).resolve().parent
R={}
for L in ['original','dusk','night']:
 def a(mode,kind):return np.asarray(Image.open(D/f'{L}-{mode}-{kind}.png').convert('RGB')).astype(np.int16)
 g0,h0,g1,h1=a('realistic','glass'),a('realistic','hidden'),a('cel_crisp','glass'),a('cel_crisp','hidden')
 mask=(np.any(g0!=h0,axis=2)|np.any(g1!=h1,axis=2))
 R[L]={'paneMask':int(mask.sum()),'modeChangedInMask':int(np.any(g0!=g1,axis=2)[mask].sum()),'wholeModeDiff':int(np.any(g0!=g1,axis=2).sum()),'meanOverlayDiff':float(np.mean(np.abs((g0-h0)[mask]-(g1-h1)[mask]))) if mask.any() else None}
print(json.dumps(R,indent=2));(D/'mask.json').write_text(json.dumps(R,indent=2)+'\n')
