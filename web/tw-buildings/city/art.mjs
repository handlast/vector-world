// A display-only station street. Lengths in metres, palette entries in sRGB hex.
// The district owns lot assignment. Art never draws from the stock generator RNG.
import { unit } from '../finish/rng.mjs';

export function checkArt(art = 'stock') {
  if (art !== 'stock' && art !== 'terrace') throw new RangeError('art must be stock or terrace');
  return art;
}

// Derive a fresh spec before cores, bays, emitters, rooftop equipment and volumes.
// Keep the source archetype and footprint, including the residential subtypes.
export function terraceSpec(lot, source) {
  if (!Number.isSafeInteger(lot.seed) || lot.archetype !== source.archetype ||
      ![source.w, source.d].every(v => Number.isFinite(v) && v >= 6 && v <= 40))
    throw new RangeError('expected a planned lot and its source spec');
  const a = source.archetype;
  const home = a === 'mansion' && (lot.zone === 'inner' || source.w < 10);
  const variant = home ? 'house' : a;
  const r = unit('terrace', lot.seed);
  const alt = r > .5;
  // Base, body, crown. The two wall tones keep adjacent lots related.
  const s = { ...source, variant, pal: { ...source.pal },
    verticalBlades: 0, fasciaSign: false, cornerMedia: false, roofBillboard: false,
    hasCrownGlow: false, hasWaterTank: false, hasBalcony: false, balconyD: 0,
    setbackFloors: 0, parapetH: .82, mullionDivs: 2, warmBias: .8 };
  const paint = (wall, lobby, metal, spandrel, glass, sign) =>
    Object.assign(s.pal, { wall, lobby, metal, spandrel, glass, sign });
  let inset = 0;
  switch (variant) {
    case 'house':
      paint(alt ? 0xebd9b8 : 0xd6c6b7, 0x86624c, 0x384651, 0xa97c57, 0x445864, 0xd9ad71);
      Object.assign(s, { floors: 2 + Number(alt), groundH: 3.2, floorH: 3.2,
        bayW: 3.25, pierFrac: .26, spandrelFrac: .4, recessD: .39, baseLitProb: .43,
        parapetH: 0, wallRole: 'precast', lobbyRole: 'wood', gableRise: s.w / 6 });
      break;
    case 'mansion':
      paint(alt ? 0xe1d3bd : 0xc5ada1, 0x644436, 0x423835, 0xb17655, 0x415460, 0xe4be84);
      Object.assign(s, { floors: 6 + Math.floor(r * 4), groundH: 4, floorH: 3.2, bayW: 3.6,
        pierFrac: .23, recessD: .43, hasBalcony: true, balconyD: 1.36, baseLitProb: .36,
        setbackFloors: 1, hasWaterTank: true });
      inset = 1.95;
      break;
    case 'shopfront':
      paint(alt ? 0xd69b73 : 0xe4d6bb, 0x46362d, 0x243e41, 0x89684b, 0x324b51,
        alt ? 0xffbc6b : 0xf3804c);
      Object.assign(s, { floors: 3 + Number(alt), groundH: 4, floorH: 3.2, bayW: 2.8,
        pierFrac: .18, recessD: .48, baseLitProb: .32, fasciaSign: true,
        awningColor: alt ? 0x8d342a : 0x17504e, lobbyRole: 'wood', parapetH: .62 });
      break;
    case 'office':
      paint(alt ? 0xdbcdb6 : 0xc4c9c7, 0x645950, 0x66503b, 0x475366, 0x294156, 0xe1b170);
      Object.assign(s, { groundH: 5.6, bayW: 3.2, pierFrac: .26, spandrelFrac: .27,
        recessD: .54, finDepth: .32, setbackFloors: 2, wallRole: 'precast',
        baseLitProb: .34, warmBias: .35, parapetH: 1.45 });
      inset = 1.68;
      break;
    case 'curtain_wall':
      paint(0x32525d, 0x24434c, alt ? 0x93aaa9 : 0xa8b8c8, 0x1c3b49, 0x255767, 0x88c9c2);
      Object.assign(s, { groundH: 5.6, bayW: 4, pierFrac: .09, recessD: .24, finDepth: .39,
        spandrelFrac: .2, setbackFloors: 1, baseLitProb: .29, warmBias: .2,
        parapetH: 1.95, hasCrownGlow: lot.zone === 'corner' });
      inset = 1.12;
      break;
    case 'department':
      paint(alt ? 0xb15a3b : 0xc17a55, 0x603d34, 0x583831, 0xf1dbb6, 0x413e40, 0xffb35e);
      Object.assign(s, { groundH: 5.6, bayW: 4.8, pierFrac: .18, spandrelFrac: .38,
        recessD: .58, finDepth: .49, fasciaSign: true, baseLitProb: .48,
        setbackFloors: 2, parapetH: 1.12, mullionDivs: 3 });
      inset = 2.35;
      break;
    default: throw new RangeError('unsupported archetype');
  }
  s.setbackInset = Math.max(0, Math.min(inset, Math.min(s.w, s.d) / 2 - 2.65));
  if (s.setbackInset < .8) s.setbackFloors = s.setbackInset = 0;
  s.totalH = s.groundH + (s.floors - 1) * s.floorH;
  s.hasBeacon = s.totalH >= 45;
  s.signColors = [s.pal.sign];
  return s;
}

// Shift only the outer cross-street trees, towards the side of a shop instead
// of masking its centre. The grate, trunk and four clusters use one anchor.
export function crossTreeX(district, x, z) {
  if (district.art !== 'terrace') return x;
  const lot = district.lots.find(l => l.archetype === 'shopfront' &&
    l.x0 <= x && x <= l.x1 && Math.sign(z) === Math.sign(l.cz) &&
    Math.abs(l.cz) - l.lotDepth / 2 < 11 && Math.abs(Math.cos(l.frontYaw)) > .99);
  if (!lot) return x;
  const edge = x < 0 ? lot.x0 : lot.x1;
  return x + Math.max(-2.6, Math.min(2.6, edge - Math.sign(x) * .8 - x));
}

// Fit complete 0.4 m pitches inside an unrounded parcel. The end walls
// share the remainder symmetrically. A narrow setback may have just one bay.
export function terraceBays(span, target, heavy) {
  if (!Number.isFinite(span) || span < 4 || span > 40 || !Number.isFinite(target) || target <= 0 || typeof heavy !== 'boolean')
    throw new RangeError('invalid facade');
  const pier = heavy && span >= 8 ? .8 : .4;
  const clear = span - 2 * (pier + .4);
  let best;
  for (let count = 1; count <= Math.floor((clear + 1e-9) / 2.4); count++) {
    const step = Math.floor((clear + 1e-9) / (.4 * count)) * .4;
    const end = (span - count * step) / 2;
    const cost = Math.abs(step - target) + Math.max(0, end - pier - 1.2) * 2;
    if (!best || cost < best.cost) best = { count, step, end, pier, cost };
  }
  return best;
}
