# Shinjuku and Shibuya: PLATEAU 2025 LOD1 building proxies

Source and attribution: 国土交通省 Project PLATEAU「3D都市モデル（新宿区・渋谷区、2025年度）建築物LOD1」を加工して作成。
[MLIT Project PLATEAU](https://www.mlit.go.jp/plateau/) · [site policy, §3](https://www.mlit.go.jp/plateau/site-policy/) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Attribution and modification notice must travel with derived data. No endorsement implied.
Release URLs are pinned in the converter and the two JSON metadata blocks.
[MLIT catalog](https://api.plateauview.mlit.go.jp/datacatalog/plateau-datasets), dataset IDs 13104_bldg_lod1 and 13113_bldg_lod1.

This offline build step is independent from game dependencies:

```sh
python -m pip install DracoPy==2.2.0 numpy==2.5.5 shapely==2.2.0 pyproj==3.8.0
python plateau_buildings.py --cache ../plateau-raw --output ../plateau-processed
# Add --offline to rebuild from a complete cache.
```

Use the four JSON outputs, not the raw tiles. Do not fetch large source assets in gameplay.
We read REPLACE leaf batches only, Draco-decode the geometry, rotate glTF Y-up to Z-up, apply CESIUM_RTC centers, convert WGS84 ECEF to longitude and latitude, and measure local horizontal spans using ellipsoid scale. Arrays are ordered by leaf traversal then batch ID. Run without Python -O for validation assertions.

* shinjuku.json: 149/149 leaves, 57,780 unique features; 56,622 point-cloud median height attributes, 1,158 official 3 m substitutes.
* shibuya.json: 154/154 leaves, 41,809 unique features; 41,128 point-cloud median height attributes, 681 official 3 m substitutes.
* buildings: [longitude, latitude, EW width m, NS depth m, height m]. oriented: same-index [longitude, latitude, long side m, short side m, degrees CCW from east]. Both are **bounding rectangles**, not ground plans. names keys are indices as strings; fallback3m lists all defaulted heights. No unflagged inferred dimensions. Official LOD1 median heights need not equal roof spires.
* Ward-landmarks files: selected tall and station-area exteriors (94 Shinjuku, 80 Shibuya). idx references the matching zero-based building row; replace its rectangle rather than drawing both. Horizontal triangles are unioned, very narrow decoding gaps closed, minor holes omitted, and the exterior simplified; not a facade, interior, or survey-grade plan. Complex or disconnected footprints that fail quality thresholds are omitted. A station may have several separate records.

All 99,589 original GML IDs were unique across both exports. Coverage means the published 2025 building tiles, not every structure now standing. Administrative ownership is the source city code; buildings straddling boundaries are not clipped. No terrain, roads, destructibility, or game performance is implied by this data extraction.
