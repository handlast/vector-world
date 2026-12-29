# 16:33 独立收件与验收（11份补丁；不等于可玩）
两份原始报告与11个补丁字节及SHA256全部匹配。以 c24d267347167d932f0bc8b84139ff7ddfd53852/tree031f1e56c44b5c59385326641c1f3e8a7841e388 隔离索引，1603七件正向树2d5522c49366c27596050d61f3bbac0003d0738d，1450四件正向树5095feb275db662d226edfe0b250af1253a5f1c6，分别逆向精确复原。Node v24.24.0 220/220原回归；新文件全部research/，无实际 app/render/shader 消费改变。

## 1450 拖绘
- R1 LIMITED_PREP：真实当前累计树5dd4c1943d799a302a314c49ae98295d1d745831，8m直线路径2/9/81/161样本经简化皆1段，独立适配现有 buildManualPartFromSpec→bakeCreativeParts，每次175砖2100三角；回走不再错判闭合。新反例长度4e-7m输出ok=true、零长度/同端点，尚需量化后拒绝/拓扑、回转与有界测试；真实鼠标仍WAIT。
- R2 REVISE：真实五材×七构法35/35旧消费者有效；新helper仅30/35接受，漏thinRibs，使用不存在的plank；接受者30/30直送真实builder均UNKNOWN_FIELD:heightM（还含thicknessM/originX/originZ，实际height/depthM/origin）。不称canonical。
- R3 LIMITED_PREP：在独立真实现有墙4×2.4m、baseY2、yaw0/.37/π/2，“路径交点偏心.3m”返回同一正确局部洞1.8..2.8/v0..1.5；将结果适配真实bakePanelFamily，三次洞心0、实侧及洞上均2命中；下方路径base0三次vertical_miss；board未变。本测试独立映射，不是实际app自动连接；边界射线存在真实砖缝，未据此判覆盖；仍需真实宿主版本/实际厚度、姿态与连续UI。
- R4 REVISE：gate valid=true、comboOk35，却真实直接接入0/35。禁止自造gate代替实际入口联合。

## 1603 三渲二
A1 REVISE：真实render.mjs uFc={value:THREE.Vector4}，helper只接受数组；真实形状拒INVALID_UNIFORMS_UFC，现set(.street,.props,.sky,0)每次清w；未改实际着色器。A2 LIMITED_PREP：保留光阶原理；CPU与给定GLSL在合法重叠过渡threshold .48/.52 width .2 ndl .5出现 .5148 vs .5829472（独立复算）；须保证同式或禁止重叠，真正shader编译和像素WAIT。B1 REVISE：真实木柱无structuralKind，函数直接拒绝；端纹/顺纹是CPU原型。B2 REVISE：gapRayHits恒0、仅自报、未接真实射线或着色器；B3 LIMITED_PREP：稳定色差原理，但缝/内外由未经真实验证的调用参数给定，未接消费者。B4 REVISE：真实role tile/glass与construction openFrame/glazedFrame不认，实际35仅15通过，伪造paint材与brick及framed/corrugated构法；不能新建材质表。B5 REVISE：正交投影合法一轴零导数被拒，现有真实导数是vec2向量而非两个必须为正的标量；CPU衰减非真实glsl采样。七件都无画面或真实模式切换，不能称三渲二可用。
独立probe.mjs / probe.json 两次逐字节一致；SHA 624981916da73a4c57e9cba0603e39f42305fc1f80fe20e8ba4a1898ec3637eb / c8029825bc1f90705506aada2c371f76bbf10a26f642a11107e2b9cb45f72aac。重跑需精确累计候选树与两批原件解包，设置VW_CHECKOUT并采用既有Three本地ESM loader（原路径为之前验收环境；可独立提供等价resolver），把probe内receipt路径改为本次隔离复现路径。产品main未动。原件隔离，不升级verified tool，不新增VW号。
