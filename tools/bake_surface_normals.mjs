// Deterministic offline asset build; no runtime fetch or dependency on Three.
import { hash2 } from "../web/procedural_noise.js";
import { writeFile } from "node:fs/promises";
import { pathToFileURL } from "node:url";

const families = [
  {octaves:[[8,8,.64],[32,32,.45],[128,128,.22]]},
  {octaves:[[8,16,.55],[32,64,.38],[128,128,.18]]},
  {octaves:[[4,32,.36],[16,128,.24]]},
  {octaves:[[16,16,.52],[64,64,.38],[128,128,.28]]},
  {octaves:[[4,4,1.5],[8,16,.25]]},
];
const size = 128;
function writeLayer(data, layer, { octaves }) {
  const field = new Float32Array(size * size);
  // Wrap both the interpolation lattice and the central difference stencil.
  for (const [cols,rows,amplitude] of octaves) {
    const sample = (i,j) => hash2(i % cols, j % rows, layer*131 + cols);
    for (let y=0; y<size; y++) for (let x=0; x<size; x++) {
      const u=x*cols/size, v=y*rows/size, i=Math.floor(u), j=Math.floor(v);
      const a=u-i, b=v-j;
      const s=a*a*(3-2*a), t=b*b*(3-2*b);
      const lo=sample(i,j)*(1-s)+sample(i+1,j)*s;
      const hi=sample(i,j+1)*(1-s)+sample(i+1,j+1)*s;
      field[y*size+x] += amplitude * (lo*(1-t)+hi*t);
    }
  }
  const h = (x,y) => field[((y+size)%size)*size+(x+size)%size];
  const encode = slope => Math.round(128+127*Math.min(1,Math.max(-1,slope)));
  for (let y=0; y<size; y++) for (let x=0; x<size; x++) {
    const offset = 2*((layer*size+y)*size+x);
    data[offset] = encode(h(x-1,y)-h(x+1,y));
    data[offset+1] = encode(h(x,y-1)-h(x,y+1));
  }
}

export function bakeSurfaceNormals() {
  const data = new Uint8Array(size*size*2*families.length);
  families.forEach((family,i) => writeLayer(data,i,family));
  return data;
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  await writeFile(new URL("../web/assets/ward-surfaces-v1.rg8",import.meta.url),bakeSurfaceNormals());
}
