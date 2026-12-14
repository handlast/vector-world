# 材质目录与传输边界

基于 main 的 92984e98。目录、编码、渲染和破坏是四个不同的问题。

- 目录：`surface_catalog.PACKS` 规划 2,048 个全局槽。urban 0–1023 延用数字家族号、家族内次序和处理页，ID = 128 × 页 + 基底。nature 1024–1535、magic 1536–2047 仅预留，无有效条目。命名对在各主题内唯一；分配重叠、越界或占用另一主题的键即报错。
- 兼容表：历史 `shibuya_surfaces.MATERIALS` 仍有 128 × 8 个名称对。基底 127 是 reserved_slot_127；8 个对应编码仍可由旧协议解码，不分配给新内容。1,016 个可引用组合 ≠ 1,016 套独立美术或物理。
- 创作接口：先通过 `pack.catalog_id(local_id)` 取已注册全局 ID；进入当前扩展场景前用 `pack.district_id(local_id)` 校验。城市生成器使用预编译的 `URBAN_ROWS[page][base]`。原始 ID 不能直接强转或掩码写入已打包材质字；1024 在旧字中正是裂纹位。
- VEC1：legacy MAT16 = 8 位 ID + 2 位裂纹 + 6 位状态；东京扩展 MAT1024 = 7 位基底 + 3 位处理 + 2 位裂纹 + 4 位状态（焦黑、湿润、切面、残留）。16 位没有空位。材质替换只更新基底，保留处理页、裂纹和已有状态，恢复仍发送脏行。碰撞、承重与 `scene_destruction.classify_material` 不由处理页决定。
- 基线东京初帧：VEC1 91,116 行，85,556 行非零尺度。扩展模式 215 个不同 ID、68 个基底、8 页；普通 MAT16 模式 66 个 ID。未计入独立代理天际线、未来破坏状态或预留主题。现有物理配置 7 类；初帧分类命中 6 类，陶瓷没有独立分支。

## 将来接入第 1025 个 ID

不能在 VEC1 里把掩码从 1023 改成 2047。建议以单独协商的下一版帧采用 uint32 小端材质尾（低 11 位 ID，位 11–12 裂纹，位 13–16 状态，高 15 位保留为 0）。客户端明确声明支持、服务端确认后才启用；旧客户端继续当前协议，未支持的主题不得静默截断。满包、增量、NumPy/Numba、浏览器长度和布局校验、GPU 属性及 shader 必须同时升级。切图或重连需新满包；跨模式增量拒收。验收覆盖 1023/1024/2047、所有裂纹和状态、切面与焦黑叠加、连线与恢复。本次不启用新协议。

回归：`PYTHONPATH=engine python -m unittest test_surface_catalog test_district_body_links test_shibuya_128_materials test_tokyo_preview test_scene_destruction test_structural_debris test_vector_natural_presets`。另以 `SHRINE_NUMBA=0` 验证无 JIT 路径。
