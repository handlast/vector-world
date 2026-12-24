# TW 建筑造型预览
在仓库根目录运行：
```powershell
python -X utf8 engine/web_bridge.py --host 127.0.0.1 --port 0 --open-browser --entry /tw-buildings/
```
如果只看造型，无需安装游戏 Python 依赖：`python -m http.server 8875 --bind 127.0.0.1 --directory web`，打开 http://127.0.0.1:8875/tw-buildings/ 。Ctrl+C 停服。静态入口不创建对局、不连接 WebSocket。不改变 /playtest。

数据来自 TG-VW-12 的五个独立作者样板及 TG-VW-15 的 VEC1 编码，不是整个 TW 系统已接入。补丁 SHA256 分别为 35a198e801a567e87d4c36f44574b0bfc1edb2d404d03644c55e0666c8829655、46cbed85c75fe8260614182f2b2cb0eae9d7a0ccddba29476515e082d470bd09。导出参数为无调试标记、原始颜色、1m 网格、原点不变。仅保留作者造型；流中的破坏计数归零。manifest 记录上游样板哈希及最终字节哈希。未引入独立支撑/导航器，不把水当支撑或把作者标注的路径当真。样板破口为预设，无可破坏交互。

选择样板加载 VEC1 → 现有 VectorArenaRenderer.applyBinaryFrame → prepareView → Three.js WebGLRenderer。没有截图回放、2D 描绘或平行渲染器。可旋转、缩放、平移和复位；不能控制角色或测试碰撞。复核 CPU 端协议和渲染剔除：Node ≥22.15，`node --test tests/tw_building_preview.test.mjs`。此测试不代表已获得实际浏览器像素或 GPU 性能。

### A/B：作者材质与连续表面（独立预览，默认 A）

`/tw-buildings/?sample=overhang_bridge_tower&surface=roles` 直接打开 B。用「外观」在同一机位切换，不重置镜头。A 为现有游戏材质程序；B 使用同一个 VEC1 实例流、实例筛选、网格、视角和原始作者 RGB。TG12 的角色决定材质反光和表面颗粒，而不是拿城市砖缝、窗格套在所有表面上；同栋的色调变化由样板内容哈希确定，不会逐块跳色。B 不重新划窗、不铺假砖，也不把屋盖台阶伪装成斜屋顶。尚未制作新几何或游戏破坏。

1m 网格在该数据中编码成 `42/255 × 6m`，相邻立方体之间相差 1.176cm。B 仅向存在相邻单元的一侧延伸到二者中点，去掉方块描边，保留对着空格的原外表面。VEC1 位置、材质字、色值和尺寸字节不修改。仅认证这批固定 1m 静态样板；不能由此宣称碰撞、破口、动态楼体或任意形状的表面已接入。

`surface-roles.json` 的标签由 TG12 原始样板导出，不从形状、颜色或建筑名称猜测。复建：将 TG12 已导出的样板 JSON 交给 `python tools/tw_preview_roles.py /path/to/tg-vw-samples.json`。工具重算作者内容摘要，并逐格验证 VEC1 的坐标、RGB、mat16。运行时 B 校验 VEC1 摘要；角色不可验证时保留 A。除 HTTPS 外，在本机使用 localhost 或 127.0.0.1。

`node --test tests/tw_building_preview.test.mjs tests/tw_surface_preview.test.mjs` 验证五样板、全部开口邻接、镜头移动后的角色绑定、源数据和 A 材质恢复。这不是浏览器帧率或游戏物理验收。
