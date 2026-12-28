# 当前源的接缝预览
`createMemberBridge({seed,lod:'macro',districtCount:2})` 获取当前楼体记录，`bridge.semanticSource(id,record)` 获取真实定位器；`openLayout(bridge,id,record)` 取当前布局状态。
`openSeam(bridge,id,record,{locator:source.locate(part1),edge:2},{locator:source.locate(part2),edge:0},layout,layout.read())`。实际部件可为同楼 `/main/f1/front/spT`、`/main/f2/front/spB`。使用 `preview(tool.read(),{offset:[0,1e-8,0],tol:1e-9})`；返回的 pending 包含真实原边、提案、目标、端点及距离，`lines(state)` 返回仅 CPU 的 Three 导引组和 dispose；`cancel(state)` 取消。旧状态拒绝。锁定端点冲突或深度不一致、无原始完整反向公共边均拒绝候选。仅恢复到原来已严格对应的边，严禁把二维近似当成三维焊接。可复跑仓内 example.mjs。
