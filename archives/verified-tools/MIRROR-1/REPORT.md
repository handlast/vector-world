# MIRROR-1 · 单立面窗玻璃反射 / DISPLAY_ONLY

给 LOOKDEV-1 独立都市预览加一个默认关闭的镜面开关。只改预览、针对性测试及说明。产品 main 和所有远端分支均未改动。无需新依赖或特殊建筑。

## 复验和回滚

从包含艺术基线 60b086bf24ee2de539083231789032951184d3bb 的本地仓库起步。原完整恢复包含复跑脚本及截图，纯文本仓库仅保留增量与指引；在独立副本应用。需要 Git、Bash、Node（实测 v24.24.0），浏览器复跑另需 Python Playwright、Pillow 和支持 SwiftShader 的 Chromium。
    
    sha256sum -c SHA256SUMS
    # 先按 USAGE.md 在独立副本应用 LOOKDEV-1，再应用本增量。

最后一行可选，基线与候选图会输出到新的临时目录 shots 内。浏览器运行记录在 baseline.log 和 browser.log，增量重放记录在 replay.log。前两次捕获用的工具脚本与复跑版相同，后者在候选路径额外加入了捕获监测及移除街区检查。

- ART tree 9c7ac29492ce8518ccd5242b0c2521561c07c578
- LOOKDEV-1.patch 从 handlast/vector-world 的 archive/verified-tools 分支 archives/verified-tools/LOOKDEV-1/forward.patch 原样取回。SHA256 为 6b54b78e1823af2103e9e879e56102744e761a3759ca9325c2729a2d8daea773。
- 在精确 LOOKDEV tree 7d4d30569a7fb7013b6dd93dbc3868e212107feb 上执行 git apply --index /path/to/forward.patch，git write-tree 为 80d98df95c331ea6ad7919a30607e0873fb71fdc。git apply --index /path/to/reverse.patch 精确返回 LOOKDEV。增量正逆哈希见 SHA256SUMS。
- 预览时回退可直接取消「功能开关」内的「办公近景镜面」或移除 mirror=1。保留艺术基线上的 LOOKDEV 原有入口和预设。

候选仓库根运行 python -m http.server 8901 --bind 127.0.0.1 --directory web

    http://127.0.0.1:8901/tw-buildings/city/?count=30&seed=11&cam=closeup_office&fixed=1280x720&capture=1&t=2.5&animate=0&preset=neutral_clear_day&mirror=1

去掉 fixed 和 capture 可看界面。实测用同一入口经页面镜面复选框的 change 事件做 A/B/A，未单独手点菜单或测试带 mirror=1 的冷启动。

## 实测

- shots 中的 LOOKDEV、A、A2 三份 PNG 字节一致。B 的中央三列玻璃有邻楼窗格、街景和天空。对比 A 有 150392 个像素的最大通道差超过 10，变化限于 x=487..947。额外反例 without-NE 仅在镜像捕获期间隐藏 city-block-NE，主相机、灯光、几何和画面参数保持不变。相较 B 有 89324 个像素变化超过 10，范围 x=487..841、y=34..664。捕获时读取纹理已解绑。
- Chromium 158 / ANGLE SwiftShader WebGL2。正常 B 一次 512×288 RGBA16F 捕获，首次 CPU 墙钟 660.7 ms，含选面、提交、同步驱动与初始化开销。反例另一次 16.5 ms。两次均非硬件 GPU 计时或帧率基准。纹理 7→8→7，关闭后目标释放。渲染器仍保留新可见几何与着色器变体缓存，buffers 91→97、programs 4→8、VAO 15→30。
- 9 个新增测试及 21 个相关测试通过，独立副本复跑 30/30。失败降级用模拟的扩展缺失、帧缓冲不完整、提交异常和 GL 错误验证。真实上下文丢失、其他设备、种子、预设、动态画面和实战均未验收。

## 工作方式与边界

用仓内 Three r180，画面中心附近射线选择一面现有玻璃，沿其平面镜像相机，裁掉后方及共面片元，把原场景线性颜色写入单个目标。仅同平面朝向一致的玻璃采样投影，保留玻璃粗糙度、视角菲涅耳项及室内发光。镜面镀层取 0.64 混合强度，镜内不再递归。色调映射只在主画面执行。其余材质继续旧路径。只适用办公近景，动画时间不会单独触发刷新，低分辨率下边缘可能有阶梯。参考 https://threejs.org/docs/pages/Reflector.html 。
