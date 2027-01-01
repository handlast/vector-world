/**
 * SWATCH-01 (P0): Reusable hand-painted swatch resource contract & budget calculator.
 * Enforces the 5 canonical roles (wood, tile, concrete, metal, glass):
 *   - 'stone' is NOT fabricated as a fake role; returns WAIT_INPUT explicitly.
 *   - Fixed 12-layer RGBA8 budget across allowed square sizes [64, 128, 256].
 *   - Missing/corrupted swatch data falls back to legacy procedural rules (NEVER black).
 */

export const SWATCH_CANONICAL_ROLES = Object.freeze([
  'wood',
  'tile',
  'concrete',
  'metal',
  'glass',
]);

export const SWATCH_ALLOWED_SIZES = Object.freeze([64, 128, 256]);
export const SWATCH_ALLOWED_COLORSPACES = Object.freeze(['srgb', 'linear']);
export const SWATCH_MAX_LAYERS = 12;
export const SWATCH_CHANNELS_RGBA8 = 4;

const ALLOWED_FIELDS = new Set([
  'swatchId',
  'materialRole',
  'sizePx',
  'layerIndex',
  'layerCount',
  'colorSpace',
  'uvMode',
  'version',
  'seed',
  'assetPresent',
  'assetValid',
]);

const ROLE_SET = new Set(SWATCH_CANONICAL_ROLES);
const SIZE_SET = new Set(SWATCH_ALLOWED_SIZES);
const CS_SET = new Set(SWATCH_ALLOWED_COLORSPACES);

function makeError(code, message, detail = {}) {
  const err = new Error(`${code}: ${message}`);
  err.code = code;
  err.detail = detail;
  return err;
}

function assertPlainObject(val, label) {
  if (val === null || typeof val !== 'object' || Array.isArray(val)) {
    throw makeError('INVALID_INPUT', `${label} must be a plain object`);
  }
}

function assertFiniteNum(val, label) {
  if (typeof val !== 'number' || !Number.isFinite(val)) {
    throw makeError('INVALID_NUMBER', `${label} must be a finite number`, { label, val });
  }
}

/**
 * Exact raw RGBA8 byte budget (base level + full mip chain down to 1x1).
 */
export function computeSwatchArrayBudget(sizePx, layerCount = SWATCH_MAX_LAYERS) {
  assertFiniteNum(sizePx, 'sizePx');
  if (!SIZE_SET.has(sizePx)) {
    throw makeError('INVALID_SIZE', `sizePx must be one of [64, 128, 256], got ${sizePx}`);
  }
  assertFiniteNum(layerCount, 'layerCount');
  if (!Number.isInteger(layerCount) || layerCount < 1 || layerCount > SWATCH_MAX_LAYERS) {
    throw makeError('OUT_OF_BOUNDS', `layerCount must be integer in [1, ${SWATCH_MAX_LAYERS}], got ${layerCount}`);
  }

  const baseBytes = layerCount * sizePx * sizePx * SWATCH_CHANNELS_RGBA8;
  let mipBytes = 0;
  for (let w = sizePx; w >= 1; w = Math.floor(w / 2)) {
    mipBytes += layerCount * w * w * SWATCH_CHANNELS_RGBA8;
  }

  return Object.freeze({
    sizePx,
    layerCount,
    channels: SWATCH_CHANNELS_RGBA8,
    baseBytes,
    mipChainBytes: mipBytes,
  });
}

/**
 * Validates and freezes a SWATCH-01 resource contract.
 * Missing 'stone' role returns explicit WAIT_INPUT.
 * Missing/invalid asset falls back safely to legacy procedural (never black material).
 */
export function createSwatchContract(input) {
  assertPlainObject(input, 'swatch contract');

  for (const key of Object.keys(input)) {
    if (!ALLOWED_FIELDS.has(key)) {
      throw makeError('UNKNOWN_FIELD', `Disallowed swatch field "${key}"`, { field: key });
    }
  }

  if (typeof input.swatchId !== 'string' || input.swatchId.trim().length === 0) {
    throw makeError('INVALID_ID', 'swatchId must be a non-empty string');
  }
  const swatchId = input.swatchId.trim();

  if (input.materialRole === 'stone') {
    return Object.freeze({
      status: 'WAIT_INPUT',
      reason: 'STONE_ROLE_MISSING',
      swatchId,
      materialRole: 'stone',
      useLegacyProcedural: true,
      blackMaterialFallback: false,
    });
  }

  if (typeof input.materialRole !== 'string' || !ROLE_SET.has(input.materialRole)) {
    throw makeError('UNKNOWN_ROLE', `Unknown materialRole "${String(input.materialRole)}"`);
  }

  const sizePx = input.sizePx === undefined ? 128 : input.sizePx;
  const layerCount = input.layerCount === undefined ? SWATCH_MAX_LAYERS : input.layerCount;
  const budget = computeSwatchArrayBudget(sizePx, layerCount);

  const layerIndex = input.layerIndex === undefined ? 0 : input.layerIndex;
  assertFiniteNum(layerIndex, 'layerIndex');
  if (!Number.isInteger(layerIndex) || layerIndex < 0 || layerIndex >= layerCount) {
    throw makeError('OUT_OF_BOUNDS', `layerIndex must be integer in [0, ${layerCount - 1}], got ${layerIndex}`);
  }

  const colorSpace = input.colorSpace === undefined ? 'srgb' : input.colorSpace;
  if (typeof colorSpace !== 'string' || !CS_SET.has(colorSpace)) {
    throw makeError('INVALID_COLORSPACE', `colorSpace must be "srgb" or "linear", got "${String(colorSpace)}"`);
  }

  const uvMode = input.uvMode === undefined ? 'local_metric' : input.uvMode;
  if (uvMode !== 'local_metric') {
    throw makeError('INVALID_UV_MODE', `uvMode must be "local_metric", got "${String(uvMode)}"`);
  }

  const version = input.version === undefined ? 1 : input.version;
  assertFiniteNum(version, 'version');
  if (!Number.isInteger(version) || version < 1) {
    throw makeError('OUT_OF_BOUNDS', `version must be a positive integer, got ${version}`);
  }

  const seed = input.seed === undefined ? 0 : input.seed;
  assertFiniteNum(seed, 'seed');
  if (!Number.isInteger(seed) || seed < 0 || !Number.isSafeInteger(seed)) {
    throw makeError('OUT_OF_BOUNDS', `seed must be a non-negative safe integer, got ${seed}`);
  }

  const assetPresent = input.assetPresent === undefined ? true : input.assetPresent;
  if (typeof assetPresent !== 'boolean') {
    throw makeError('INVALID_TYPE', 'assetPresent must be a boolean');
  }
  const assetValid = input.assetValid === undefined ? true : input.assetValid;
  if (typeof assetValid !== 'boolean') {
    throw makeError('INVALID_TYPE', 'assetValid must be a boolean');
  }

  if (!assetPresent) {
    return Object.freeze({
      status: 'FALLBACK_PROCEDURAL',
      reason: 'MISSING_ASSET',
      swatchId,
      materialRole: input.materialRole,
      useLegacyProcedural: true,
      blackMaterialFallback: false,
      budget,
    });
  }

  if (!assetValid) {
    return Object.freeze({
      status: 'FALLBACK_PROCEDURAL',
      reason: 'INVALID_ASSET',
      swatchId,
      materialRole: input.materialRole,
      useLegacyProcedural: true,
      blackMaterialFallback: false,
      budget,
    });
  }

  return Object.freeze({
    status: 'OK',
    schema: 'swatch.resource.v1',
    swatchId,
    materialRole: input.materialRole,
    sizePx,
    layerIndex,
    layerCount,
    colorSpace,
    uvMode,
    version,
    seed,
    useLegacyProcedural: false,
    blackMaterialFallback: false,
    budget,
  });
}
