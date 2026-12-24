# TW 建筑造型预览
在仓库根目录运行：
```powershell
python -X utf8 engine/web_bridge.py --host 127.0.0.1 --port 0 --open-browser --entry /tw-buildings/
```
如果只看造型，无需安装游戏 Python 依赖：`python -m http.server 8875 --bind 127.0.0.1 --directory web`，打开 http://127.0.0.1:8875/tw-buildings/ 。Ctrl+C 停服。静态入口不创建对局、不连接 WebSocket。不改变 /playtest。

数据来自 TG-VW-12 的五个独立作者样板及 TG-VW-15 的 VEC1 编码，不是整个 TW 系统已接入。补丁 SHA256 分别为 35a198e801a567e87d4c36f44574b0bfc1edb2d404d03644c55e0666c8829655、46cbed85c75fe8260614182f2b2cb0eae9d7a0ccddba29476515e082d470bd09。导出参数为无调试标记、原始颜色、1m 网格、原点不变。仅保留作者造型；流中的破坏计数归零。manifest 记录上游样板哈希及最终字节哈希。未引入独立支撑/导航器，不把水当支撑或把作者标注的路径当真。样板破口为预设，无可破坏交互。

选择样板加载 VEC1 → 现有 VectorArenaRenderer.applyBinaryFrame → prepareView → Three.js WebGLRenderer。没有截图回放、2D 描绘或平行渲染器。可旋转、缩放、平移和复位；不能控制角色或测试碰撞。复核 CPU 端协议和渲染剔除：Node ≥22.15，`node --test tests/tw_building_preview.test.mjs`。此测试不代表已获得实际浏览器像素或 GPU 性能。
