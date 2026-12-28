# 根独立验收 2026-12-28 14:27 北京时间
- 精确 ART 60b086bf24ee2de539083231789032951184d3bb / 9c7ac29492ce8518ccd5242b0c2521561c07c578，先应用已归档 LOOKDEV-1 正向，得 7d4d30569a7fb7013b6dd93dbc3868e212107feb，再应用独立镜面增量，得 80d98df95c331ea6ad7919a30607e0873fb71fdc。两次逆向精确回原 ART tree，工作树 clean。
- 根 Node 24 实际 node --test web/tests/tw-city{,-lookdev,-mirror}.test.mjs，30/30 通过，零跳过。
- 根独立真实 Chromium 158 / SwiftShader WebGL2，seed11/30栋/closeup_office/1280×720/t2.5/neutral_clear_day，直接用 mirror=1 冷启动也成功（单次512×288，ready），开关关闭、开启、关闭，RGB像素SHA256分别 4dc782a22d9b80bde473b73108c27c4afd355076826c7eda31d4ee3cce526365 / 2046681c7c6d32d73f73c8e7d8ce45aacd11490922f84ed71a169aa95a1df579 / 4dc782a22d9b80bde473b73108c27c4afd355076826c7eda31d4ee3cce526365，与原截图解码一致；真实纹理 7→8→7，GL错误0。私有恢复包SHA与各成员检验通过。
- 子任务捕获中仅隐藏东北街区，89,324像素的最大通道差超过10；显示主场景不变，证明是真邻楼反射。该反例图已核哈希，根复跑冷启动及开关，未重复隐藏反例。首次CPU提交含初始化931.2ms（子660.7ms），非硬件GPU。
- **非最终通用：** findPane 从真实近中心射线检测 GLASS 与真实几何平面，没有楼体ID或固定倒影特例。同平面同法向窗采用同一个真实反射；但 app.renderView 以 closeup_office 名称作为开关条件，这一预览机位限制必须解除，其他机位、不同种子、玩家自建玻璃和生产仍WAIT；非同平面不强行共用。后续用实际可见玻璃语义/距离/捕获预算选择，不按房屋风格、建筑ID或相机预设硬编码；实测多seed、多机位、正反与释放。
