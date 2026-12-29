# 2026-12-29 11:20｜两批13回件独验 + 金属纹理采样实证
本轮收到00:20材料工艺8个、02:01反例复修5个（不是11:07两组最新用户返工的完成）。原件15/15字节相等，各报告13/13 patch SHA256一致；隔离基线 c24d267347167d932f0bc8b84139ff7ddfd53852 / tree031f1e56c44b5c59385326641c1f3e8a7841e388；正向两树 eb3e2bb253ad7d17c0e2cdf5c33537d5d4839306 / 23f250ce0cff1559258f01d123a3401727cdd1e2，两组逆向13/13精确恢复原树。原试验 Node24.24.0 13×20=260/260，不能当成真实可玩通过。均增添独立research代码、未接现有app/材质bake/纹理/权威事务。原作者明确显示/GPU WAIT。
现真实试玩候选5dd4c1943d799a302a314c49ae98295d1d745831，用户11:07的横纹与拖绘两阻塞保持最高实际体验优先。产品main不改；无新VW号。

## 真实独验发现
- 00:20 s5层材：用当前真实ManualPartTransactionPort建立5块#AAA999、2×1.6×.12m板，全部实际bake24顶点；传真实source角色（tile明确映射brick）及真实颜色，关闭饰层后仍返回固定目录色 #9a6b42/#a3523c/#8d9092/#6c7a86/#cfe6f2，5/5不等原基色。启用指定漆色#224488时结果仍目录底色，尚无实际消费。用作预设表可保，不能当玩家独立涂层。沿431/434/671/659，保持真实单一源、可选饰层与原色恢复。
- s1砖变体：真实错缝砖r0c0，宽.45m、高.22m，标contactLocked。种子1–8偏移/角度均0，但6/8视觉宽或高缩短（最宽差.00675m、高差.00264m），未真实校验接触边。自定义 NaN widthScale/Infinity cornerInset 接受且非有限返回；非真实几何提交；不可宣称已保接触。沿671/621。
- s6分离坐标store：绑定真实part ID和revision1，却可scale到自身revision2而真实board仍revision1且宽2m；undo回rev1，再另一编辑复用rev2。未绑定真实源事务、存在版本重用；不再建立第二权威坐标账本；沿187/393/430/636，同源真实身份与revision/head。
- s8联合gate：手造10条family/tier元数据而无真实来源、roughness/metalness/thickness未提供、假pairings ['not','real','pairings']，A/B/A2同数据+gpuPixelsAvailable:true，直接aestheticClaimAllowed=true/PIXELS_PRESENT/sourceMetadataVerified=true。须用真实采集/文件像素、身份、离散来源和独立A2，不能让布尔自证。沿424/425/504。
- 02:01 p2开洞真实证据（重点服务未来墙路拖绘）：真实4×3m墙 baseY2、中心(3,4)，yaw0/.37/π/2，目标真实墙局部1m矩形洞。新helper只world X/Y，yaw0返回1m正确；yaw.37返回.932328m错误，真实bakePanelFamily→Raycaster，局部u=.48m的正确洞0命中，候选2次命中实体；yawπ/2直接DEGENERATE_OPENING，真正正控仍0命中。u=0/.48/.6正控为0/0/2；yaw0候选同；不能把 rayClearsSolid:true 当检测。沿177/653/657/181/613，真实局部基与世界三维点，拱/曲线仍WAIT，先实现墙路实际相交的可用矩形洞，避免给玩家错误建议。
- 以上s1/5/6/8及p2标REVISE；其余s2/3/4/7、p1/3/4/5仅精确原单测及补丁初验，非真实消费PASS，等待择优独验。不重复批量制造工具、不因数字启动高模。

## 独立真实金属纹理采样（三一手技术参考；不重复登记历史来源）
[Matt Pharr: GPU Gems Ch.25 Fast Filter-Width Estimates with Texture Maps](https://developer.nvidia.com/gpugems/gpugems/part-iv-image-processing/chapter-25-fast-filter-width-estimates-texture-maps)、[Khronos OpenGL ES Shading Language 3.20 §Derivative Functions](https://registry.khronos.org/OpenGL/specs/es/3.2/GLSL_ES_Specification_3.20.html)、[GPU Gems 2 Ch.27 Advanced High-Quality Filtering](https://developer.nvidia.com/gpugems/gpugems2/part-iii-high-quality-rendering/chapter-27-advanced-high-quality-filtering)。第一源直接说明对程序纹理应以实际输入坐标变化估计像素覆盖尺度，第二源明确实际片元导数及边界，第三源描述像素区域映射到纹理空间局部变化的过滤背景。不是照搬重写、不宣称Tiny Glade算法。历史精确来源去重尚未全证，455保持不增加，仅挂实际相关文档。
真实当前候选brushed金属2×2×.12m，同源真实bake→软件WebGL2 384×384，正投影视幅2.5/5/10m；原函数fp=米制UV每像素，噪声p先放大138/220倍但滤波使用未放大fp。对比仅克隆当前shader的独立诊断，使用该噪声真实p的导数代替原fp，原源码未改、board未写。实际采样同面区域，相邻纵向像素RGB通道平均差：原5.865/3.333/2.026→诊断0.289/0.584/1.174。原纹理未按真实像素带宽衰减；实际光照平均绝对改变量7.750/4.266/1.579级，单独albedo差约0.54级，说明主要高频法线/光泽产生噪纹。3/3同机位原A重拍精确，GL0/页面错误0/外联0。诊断可能过度平滑，不是最终视觉修复；不要把所有细节过滤成纯色。须在真实shader按各材料实际频率及方向尺度，明晰局部变化带宽和高光细节，保留低频手工瑕疵、木纵纹和砖真实缝，近距离高频可见、远距淡化；视角变化防闪单独验。新真用户UI仍未完成拖绘，不能宣布可用。

## 复跑、约束
附两独立Node探针及原件、真实WebGL诊断py/JSON。Node依赖现真实候选checkout与本两组原件展开research/，可复用现有three_hook（映射真实vendor）；调用 `VW_CHECKOUT=... node --import three_hook.mjs real-craft-opening-probe.mjs /path/to/candidate /path/to/receipt_root`，actual-opening-ray同。Python参数 <HTML> <chrome>，所有图片/渲染仅软件WebGL2；原生GPU/手机待验。原Neon根复跑仅7张PNG精确匹配、未产全量report，不宣称其矩阵全通过。按原P012优先返工及8/12正反、联合6/8、真实源和旧反例，保持用户自由选择、无特例；不启动竞争Neon联合或重复已认领，不推main。