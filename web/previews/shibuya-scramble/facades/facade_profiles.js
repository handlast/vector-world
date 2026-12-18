// A fixed source key preserves intent across rebuilds. These are selected art
// proxies near four corners, not certified building-use or floor-count records.
export const FACADE_PILOT = Object.freeze({
  "shibuya2025:-16.89:-43.19": "media-retail",
  "shibuya2025:34.20:-37.54": "glass-office",
  "shibuya2025:-57.64:33.12": "street-commercial",
  "shibuya2025:59.46:48.04": "station-concourse",
});

export const FACADE_PROFILES = Object.freeze({
  "media-retail":       {style:0, wall:2, trim:24, glass:9, roof:5, pitch:4.1, bay:3.4, base:4.8, color:0x726e71, accent:0x38a9a8},
  "glass-office":       {style:1, wall:27, trim:24, glass:8, roof:5, pitch:3.8, bay:2.2, base:4.2, color:0x84969f, accent:0x7aaac9},
  "street-commercial":  {style:2, wall:42, trim:24, glass:11, roof:5, pitch:3.25,bay:2.55,base:3.6, color:0xb1a28e, accent:0xc97254},
  "station-concourse":  {style:3, wall:2, trim:24, glass:12, roof:5, pitch:4.8, bay:4.3, base:4.4, color:0xa0a59d, accent:0x5b9e82},
});

export function facadeProfileFor(sourceKey) {
  const key=FACADE_PILOT[sourceKey];
  return Object.hasOwn(FACADE_PROFILES,key) ? FACADE_PROFILES[key] : null;
}
