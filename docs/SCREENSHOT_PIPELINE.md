# Vector World 标准高画质截图流程

为避免本地服务被策略拦截（`ERR_BLOCKED_BY_ADMINISTRATOR`）、模块路径不一致或 720p 低画质糊图，仓库已固化标准无头截图管线：

- **截图入口**：`tools/capture_showcase.py`
- **100×100×100 向量块测试场**：`web/vector_range_test.html`

## 核心特性

1. **双协议自动回退（`--transport auto`）**：默认启动本地 `http.server` 渲染；若遇到沙盒/企业策略拦截 `127.0.0.1`，自动无缝切换为 `file://` + `--allow-file-access-from-files` 与 `importmap` 映射，确保不卡死。
2. **Fail-Fast 报错拦截**：开启 CDP `Runtime.exceptionThrown`、`Log.entryAdded` 与 `Network.loadingFailed` 监听，脚本/资源异常立即抛出堆栈，不再静默超时。
3. **1080p+ 高画质后处理管线**：默认以 `1920×1080`（支持 `--width 2560 --height 1440` 或 `--dpr 2`）配合 `WebGLRenderTarget(samples: 4)` 抗锯齿、`UnrealBloomPass` 泛光与 `WorldSlashOutputPass` 原生截屏（`Page.captureScreenshot`），同步保留清晰 HUD 数据面板。

## 常用命令

```bash
# 一键渲染 100×100×100 向量块破坏实测套件（苍 / 赫 / 虚式·茈 / 世界斩 + 2×2 总览图）
python3 tools/capture_showcase.py --suite vector-range --out-dir artifacts/screenshots

# 2K 超采样截图自定义页面
python3 tools/capture_showcase.py --url "vector_range_test.html?skill=purple&capture=1" --width 2560 --height 1440 --out artifacts/screenshots/purple_2k.png
```
