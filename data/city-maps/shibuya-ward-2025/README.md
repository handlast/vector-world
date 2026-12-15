# Shibuya Ward 2025 Playable Map Pack (`shibuya_ward_2025`)

Opt-in offline map pack for the **Vector World** streaming playtest, covering the entire administrative boundary of Shibuya Ward (`13113`, Tokyo, Japan). Players do **not** need to install GIS tools or run preprocessing scripts — the engine and frontend load these gzipped packs directly. Only nearby buildings are activated for physical interaction. See [playtest scope and limits](../../../docs/SHIBUYA_WARD_2025_HANDOFF.md) before using this in place of the station-front sample.

## Files & SHA-256 Checksums

| File | Size | Purpose | SHA-256 |
| --- | --- | --- | --- |
| `shibuya_ward_2025_manifest.json.gz` | 45 KB | Ward metadata, MLIT N03 boundary polygon, 361 skyline silhouettes, 14 featured exact-footprint landmarks, provenance & license record | `7575a63c79c3905c6fea30bb54b5939ee6ab2941a63e08b693398cd286ce2a03` |
| `shibuya_ward_2025_chunks.json.gz` | 2.3 MB | 281 pre-sliced `256 m × 256 m` spatial chunks (`41,809` buildings with OBB/footprint, height, usage style, `fb3m` flag + `13,592` roads, `389` parks, `42` water, `509` rail polygons) | `a602e590daba85545516ea65935cfc6ba937581c0685aa8f746e80a5b728d96e` |

## Coordinate System & Coverage

- **Origin & Projection**: Metric local tangent plane anchored at `tokyo_survey.ANCHOR_LON_LAT = (139.70055°E, 35.65950°N)` (Shibuya Scramble Crossing center); `+X` East, `-Z` North, `1 unit = 1 m`.
- **Administrative Coverage**: Full Shibuya Ward (`13113`), area `15.11 km²`, metric bounds `X ∈ [-3527.0, 2083.9] m` (`5610.9 m`), `Z ∈ [-3608.8, 2001.7] m` (`5610.6 m`), partitioned into `281` chunks (`256 m × 256 m`).
- **Detailed Core & Landmarks**:
  - **Shibuya Scramble Core** (`X ∈ [-76, 79] m, Z ∈ [-72, 76] m`): Reuses the existing `shibuya_scramble` surveyed layout verbatim (5 GSI aerial-derived diagonal crosswalks, curbed sidewalks, QFRONT, MAGNET, Shibuya Station, and 8 detailed PBR facades; `23` authored parts replace `15` overlapping raw LOD1 footprints).
  - **14 Featured Exact-Footprint Landmarks**: Shibuya Scramble Square (`220.0 m`), Shibuya Hikarie (`173.6 m`), Shibuya Stream (`171.3 m`), Cerulean Tower (`164.0 m`), Shibuya Mark City (`98.0 m`), NHK Broadcasting Center (`75.7 m`), Harajuku Station (`10.5 m`), Meiji Jingu Treasure Museum (`18.3 m`), Meiji Jingu Museum (`14.0 m`), NTT Docomo Yoyogi Building (`240.6 m`), Tokyo Opera City (`243.3 m`), Ebisu Garden Place Tower (`172.7 m`), Ebisu Station (`69.8 m`), Yoyogi Station (`11.2 m`).
- **District & Usage Styling** (grounded in PLATEAU `bldg:usage` + `luse` land-use):
  - `residential`: `28,175` | `commercial_retail`: `7,038` | `office_highrise`: `5,678` | `shrine_temple`: `466` | `park_pavilion`: `221` | `station_transit`: `207` | `scramble_core`: `23` | `landmark_tower`: `9` (total `41,817` renderable records across `41,809` unique PLATEAU buildings + Scramble core parts).

## Data Sources & Licenses

1. **PLATEAU 2025 3D City Model — Shibuya Ward (`13113`) Buildings LOD1 (3D Tiles / B3DM)**
   - Source: Ministry of Land, Infrastructure, Transport and Tourism (MLIT), Project PLATEAU
   - URL: `https://assets.cms.plateau.reearth.io/assets/cf/26763c-faae-41b3-b110-2a4dd602f250/13113_shibuya-ku_pref_2025_citygml_1_op_bldg_3dtiles_13113_shibuya-ku_lod1/tileset.json`
   - License: CC BY 4.0 (`https://www.mlit.go.jp/plateau/site-policy/`)
2. **PLATEAU 2025 Shibuya Ward Roads (`tran`) & Land-Use (`luse`) MVT**
   - Source: MLIT Project PLATEAU
   - URLs:
     - `https://api.plateauview.mlit.go.jp/datacatalog/mvt/13113-tran-lod1-2025/tilejson.json`
     - `https://api.plateauview.mlit.go.jp/datacatalog/mvt/13113-luse-2025/tilejson.json`
   - License: CC BY 4.0
3. **National Land Numerical Information — Administrative Boundaries (`N03-2025`, Tokyo `13`)**
   - Source: MLIT National Land Numerical Information (`国土数値情報`)
   - URL: `https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-N03-2025.html` (`N03-20250101_13_GML.zip`, SHA-256 `e73a70ca903c5a37daba66158ee5de7c48bb7cd7d45f31f7fa4a178c9456702f`)
   - License: MLIT National Land Numerical Information Terms of Use (attribution required)
4. **Shibuya Scramble Crosswalk Markings**
   - Source: Geospatial Information Authority of Japan (GSI) z18 aerial imagery (`https://maps.gsi.go.jp/development/ichiran.html`), reused verbatim from `web/previews/shibuya-scramble/`.

## Explicitly Flagged Approximations & Missing Data

- **Official 3.0 m Fallback Heights**: `681` of `41,809` PLATEAU buildings lack measured height in the source LOD1 data and carry PLATEAU's official `3.0 m` fallback. Every such building is explicitly tagged `fb3m=1` in the chunk pack (zero unflagged fallbacks; zero random placeholder boxes).
- **LOD1 Massing**: Outside the Scramble core (`23` authored parts) and `136` exact-footprint buildings/landmarks, ordinary buildings use PLATEAU LOD1 oriented bounding boxes and median point-cloud heights (`41,128` surveyed heights) mapped to district PBR templates; no building interiors are modeled.
- **Flat Ground Plane**: Ground elevation is normalized to `y = 0 m` (terrain elevation / Shibuya valley slope is not yet modeled).

## Reproducing the Map Pack from Official Sources

```bash
python3 scripts/tokyo_survey/build_shibuya_ward_map_pack.py --help
```
