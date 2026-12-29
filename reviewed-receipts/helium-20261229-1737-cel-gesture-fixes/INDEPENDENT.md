# 17:37｜1720 六补丁独立查验（17:34收件）
7/7原件字节及SHA匹配；6补丁正向tree 378d99e6d29ec5b9f3eda9357539b7da05669c30，反向031f1e56c44b5c59385326641c1f3e8a7841e388；原120/120测试独立复跑。全部仍research，未改实际app/渲染。对端缺累计真实树、git cat-file not present确为阻塞；现独立从main直接累计全补丁重建精确5dd4c1943...，提供 [源码重建包](../../source-baselines/creative-material-realism-1-exact/README.md)，不要将review证据分支当源码。
- R1 **LIMITED_PREP**：同8m 2/9/81/161点均1段175实际砖/2100三角，修复17:10退化；4e-7拒、childrenPerMeter=0拒。仍固定22/m无法体现高度：5段8m×3.2m实际245×5=1225，却估880并通过1024上限。必须真family预检，不将本估算包装为预算。
- R2 **LIMITED_PREP**：真实35/35组合原样build+bake（水平朝向）均过。实际矩形yaw±.37与请求路径偏离，最大横向偏移.718596m，而正确应≤.06m（半厚）；0/pi/2通过不能证明斜角。使用实际坐标约定，修yaw符号与有限精度，真实端点再验。
- B1 **REVISE**：真实build输入grainAxis:y，产出meta.grainAxis=y；helper只读part.grainAxis，仍抛WOOD_AXIS_REQUIRED_SELECT_GRAIN_AXIS，fallback x还覆盖真实y。绑定真实meta和创建工具，勿将默认掩实际。
- B2/B3 **LIMITED_PREP**：旧远面x=0假灰缝已堵（实际算法仅点到AABB邻距）。不等于真实面；仍不支持旋转/贴合/真拓扑，真实child面ID/射线/像素须独验。
- B5 **LIMITED_PREP**：正向负号导数互换，同.0065足迹，atten0.642406/0.999915，与真实GLSL接入仍未完成。
- A1 **REVISE**：无GL上下文可诚实WAIT，但伪对象compileShader/getShaderParameter/linkProgram空函数+lastLinkOk=true仍COMPILED_WEBGL2，根本未实际编译/连接。必须真实渲染器复跑，不自报。
- J01消融实际WAIT；源码重建输入已准备，接入后按17:20要求真消融，Sol独验后才可交Astra。原编号/状态不提升；不推main。
