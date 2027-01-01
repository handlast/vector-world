# 林间工坊：光影试玩

从正常游戏大厅 `/playtest` 选择“林间工坊 · 光影试玩”，也可打开 `/previews/creative/`。
初始是可编辑的五构件原木小屋，晴天赛璐璐风格、真实房屋阴影已默认生效。可切暖暮，
保存或清空再建造。此入口独立于涩谷死斗；共享城市调用仍保留原 legacy-city 默认渲染。

源文件位于 `tools/creative_corner/`，复用 `web/tw-buildings/city/`。
`index.html` 是独立离线构建，包含同源模块和许可，无外部资源请求。

从仓库根目录复跑（Node 24）：

```bash
node --experimental-vm-modules tools/creative_corner/pack-offline.mjs web/previews/creative/index.html
node --import ./tools/creative_corner/three-hook.mjs --test web/tw-buildings/city/render_profile.test.mjs tools/creative_corner/roof_clay_finish.test.mjs web/tests/tw-city.test.mjs web/tests/tw-city-perf.test.mjs web/tests/tw-finish.test.mjs web/tests/tw-form.test.mjs web/tests/tw_live_material_bridge.test.mjs
python tools/creative_corner/verify_main_preview.py . /path/to/chromium /tmp/vw-light-preview-proof
```

浏览器脚本需要 Playwright、Pillow、NumPy 和 Chromium。使用实际默认服务器、
实际大厅连接与真实渲染，检查阴影关闭/开启/恢复及同机位画面。
证据仅覆盖 Chromium 软件 WebGL2（非机器硬件 GPU），暖暮木墙存在阴影锯齿，
仍需美术优化。后续任务不应把本试玩当成完整 Tiny Glade 体验。可通过逆转该次
Git 提交还原全部新增入口和渲染兼容修改。

本次软件实拍同机位房屋阴影开/关超过 5 通道值的变化为 25,639 像素；启用→关闭→恢复时源构件、相机、顶点/索引缓冲不变，恢复帧精确一致。真实大厅→试玩→等待5.5秒→刷新→大厅→再次进入均成功，最后实际页面关闭后进程仍自动退出。
