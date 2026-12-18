# Shibuya Scramble Facade Templates & Next-Block Reuse Guide

## 1. 模块职责划分
- **公共立面着色器（冻结，不写死单栋）**：`facade_shader_material.js`
- **可复用普通楼模板**：
  - `street_commercial_template.js`：`street-commercial`（商铺裙房＋办公窗带，如 P01、P04、P08）
  - `low_rise_retail_template.js`：`low-rise-retail`（2F–3F 低层沿街商铺，如 P06、P07；直接编译到既有公共着色器参数契约，零新增着色器代码）
- **地标独立锚点**：`facade_profiles.js`、`qfront_scramble_arc.js`、`magnet_corner_sw.js`（保留 QFRONT / MAGNET / JR 站各自的屏幕、入口与屋顶特征）
- **离线导出与纯浏览器解析**：
  - 离线导出：`scripts/tokyo_survey/export_frontage_allocation.mjs`
  - 静态导出产物：`web/previews/shibuya-scramble/facades/exported_frontage_allocations.json`
  - 纯浏览器端指纹与解析：`part_fingerprint_browser.js`、`exported_allocation_resolver.js`（零 `node:*` 导入，不按数组序号、面积或单独 `source_key` 兜底；重复 `part_id` 或 `source_key` 不符一律留灰）

## 2. 下一条街 / 下一个街区如何只改数据复用
无需新增单栋渲染代码或修改着色器，只需替换 3 份数据文件并执行一次离线导出：

1. **准备真实建筑白模**：导出新街区的 `layout.json`（含 `buildings[].rings`、`height`、`source_key`）与路缘/标线几何。
2. **编写分配清单 `allocation_manifest.json`**：用 `computePartFingerprint(building, dataVersion)` 为每个部件生成几何指纹 `part_id`，为核实身份的普通楼指定 `recommended_template`（`street-commercial` 或 `low-rise-retail`）；切分副块、边界截断块或证据不足的部件显式填 `null` 留灰。
3. **填写参数配置 `template_instances.json`**：按 `part_id` 填写层高、开间、窗占比、已有 `0..127` 材质槽、色板及可选的临街招牌带/入口锚点。
4. **离线导出并预览**：
   ```bash
   node scripts/tokyo_survey/export_frontage_allocation.mjs <layout.json> <allocation_manifest.json> <template_instances.json> <exported_frontage_allocations.json>
   ```
   预览页直接加载生成的 `exported_frontage_allocations.json` 即可渲染整条新街区（自动化验证见 `web/tests/shibuya_corridor_streetscape.test.mjs` 中的 `next-block data-swap proof` 用例）。
