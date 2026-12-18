// An atlas is a dense table of RGBA shader parameters, not a wire-format change.
// Slot IDs are stable across pages and across scene packs.
export const MATERIAL_ATLAS_COLUMNS = 256;

export function buildMaterialAtlas(packs, { slots, columns = MATERIAL_ATLAS_COLUMNS } = {}) {
  if (!Number.isSafeInteger(slots) || slots < 1 || slots > 65536 ||
      !Number.isSafeInteger(columns) || columns < 1 || columns > 1024) {
    throw new RangeError("invalid material atlas dimensions");
  }
  const width = Math.min(columns, slots);
  const height = Math.ceil(slots / width);
  const data = new Uint8Array(width * height * 4);
  const present = new Uint8Array(slots);
  for (const { offset, rgba } of packs) {
    if (!Number.isSafeInteger(offset) || offset < 0 || !(rgba instanceof Uint8Array) ||
        !rgba.length || (rgba.length % 4) !== 0 || offset + rgba.length / 4 > slots) {
      throw new RangeError("invalid material pack range");
    }
    const end = offset + rgba.length / 4;
    for (let i = offset; i < end; i++) {
      if (present[i]) throw new RangeError("overlapping material pack range");
      present[i] = 1;
    }
    data.set(rgba, offset * 4);
  }
  return { width, height, slots, data, present };
}

// Pixel centers avoid seams; this is the same function used in the real VEC1 shader.
export const MATERIAL_ATLAS_GLSL = /* glsl */ `
  vec2 materialAtlasUv(const in float materialId, const in vec2 atlasSize) {
    float row = floor(materialId / atlasSize.x);
    return (vec2(materialId - row * atlasSize.x, row) + vec2(0.5)) / atlasSize;
  }
`;
