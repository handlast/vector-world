# 离线复核两次绘制

给定同一目标的两次原始绘制记录，区分网格位移、相机运动和投影变化。仅分析两次都提交的普通网格，不能由此判断遮挡、像素贡献或中间轨迹。

安装仓库的 requirements.txt，在仓库根目录运行下列命令。将 PAIR_JSON 设为可信的原始双帧导出文件路径。

```sh
python3 tools/compile_visual_motion.py "$PAIR_JSON"
```

也可调用 `engine.visual_evidence.compile_visual_motion(payload)`。分析只读本地 JSON，不启动游戏。普通客户端不采集这类记录。兼容的原始导出器位于本仓库的 [fdcf7ed](https://github.com/handlast/vector-world/tree/fdcf7ed4fc6ae61b91d4f568617750fd6457a277/tools)，可在独立检出中运行 `export_visual_original_pair.py` 或 `export_visual_camera_only_control.py`。本版本中 `tools/visual_original_pair_probe.js` 只供回归测试模拟绘制，不可直接在普通客户端里运行。

| 输入格式 | 判定范围 |
| --- | --- |
| `vw.original_draw_pair.v2` | 核对绘制回执、观察者、目标、部件列表和几何摘要。摘要不能证明文件来源。 |
| `vw.camera_only_control_pair.v1` | 静态对照物有绘制回执和观察者，缺少几何摘要。仅使用可信原件。 |
| `vw.original_draw_pair.v1` | 缺少独立绘制回执和观察者。最多返回 `matrix_diagnostics`，状态保持 `UNKNOWN`。 |

退出码 0 表示 `CONFIRMED`，可查看 `motion`。两帧须同段、同场景、同回合、同目标和来源，地形回执一致，绘制号与页面时钟递增。状态序号允许持平。退出码 2 表示无法确认，查看 `reason`。请保留原件，不要补写缺失的回执。

世界位移是第二帧减第一帧，单位为米。旋转以度为单位，已剔除正缩放。`parts[].indices` 是按部件 ID 配对的两个原始数组下标，从零开始。`submitted` 汇总网格运动。`projection` 分开报告投影矩阵和视口变化。`predicted_screen` 给出网格原点在画布上的预测坐标，左上角为原点。镜头背后或眼平面上的点没有预测坐标。

以下测试使用构造的输入，第二条命令还需要 Node.js。

```sh
python3 -m unittest discover -s engine -p 'test_visual_motion.py'
python3 -m unittest discover -s tools -p 'test_visual_original_pair.py'
```
