# VW-166｜天空、环境补光、局部假光：独立公式菜单

不提供既有样板或配色，不新增 shader，不规定最终风格。可任选下列候选或另拟方案。所有 RGB 指同一线性色彩空间的相对值；没有实测光度、材料反射率、色温或占用率。候选不是 GI、真实遮挡、动态阴影或物理大气。

## 1. 环境近似

A1 | 半球：H=mix(Cground,Csky,(ny+1)/2)*Iamb，ny 是单位法线的 y 分量；加 Curban×(a+b(1−|ny|))×night×lamp。A2 | 高度：Curban×exp(−max(y−y_ground,0)/Hscale)×orientation（可由调用者额外乘 lamp）；Hscale>0米。A3 | 一阶方向近似：max(c0+cx nx+cy ny+cz nz,0)。A3仅数学提案，检查器未实现。都不能知道墙是否遮光，天空和地面色自行选择。

现有 VW-150 使用类似半球、峡谷项和高度项，但有独立比例、距离渐隐及反射附加项；此处公式不是逐像素复现。同一个 world y=0 不代表坡地、桥面、室内地坪。缺地面或局部发光位置数据时保守退化，不伪造真实遮挡。

## 2. 距离衰减（可选其一）

- D1 a(r)=[clamp(1−(r/R)^4,0,1)/max(r,rmin)]²。r、R、rmin 均为米，R>0，rmin>0；检查器拒绝 rmin、R、lambda<1e-6m（数值防护，不是物理建议）。a单位m⁻²，若与无量纲 baseLit 相加，光源增益显式带 m² 的归一参考面积，不能直接与无量纲 D2/D3 参数互换。r=R 处值和一阶导数趋零；r=rmin 处有导数拐点；不模拟遮挡。
- D2 a(r)=(1−smoothstep(0,R,r))²，无量纲。衰减有界，但光源增益过大仍可过曝。
- D3 a(r)=exp(−r/lambda)(1−smoothstep(0.64R,R,r))，lambda为正长度，无量纲。
- 三种皆 r≥R 时零值，不新增阴影 pass 的前提是仅解析计算；定位真实 emitter、采样候选列表与遮挡解决另计资源。不得把任意距离伪装成真实光源。

## 3. 发光窗掩码

W1：hash01(buildingID,floorID,windowID,seed)<p，p∈[0,1]，仅稳定窗口语义应用。W2：p_f=clamp(p0+pg exp(−floor/kg)+pt*I[top],0,1)，是层数相关概率函数，需再哈希为掩码；floor 必须是有效索引，kg单位楼层数，所有占用率均未实测。W3：根据独立稳定 selector hash<alpha 选择单窗 hash，否则选择房间组 hash，再同 p 比较。此前加权平均两个均匀 hash 会改变分布，实际亮灯占比不再近似 p；本修订选择混合以保持理想均匀 hash 条件下的边际概率，有限建筑样本并非精确比例。alpha控制组内一致性。稳定ID、房间分组必须由构件实际提供；无可靠窗语义，不能将窗光加到普通墙、地板或家具。指示函数跨阈值会跳变，若随时段改变应采用迟滞/平滑发光，而非宣称“永不闪烁”。

## 4. 色彩、时段和接地响应

- C1 线性同色域插值，具体色温 UNKNOWN。C2 Rec.709 线性 Y=0.2126R+0.7152G+0.0722B，只在相应原色坐标下有效。target非黑时按 Ysource/Ytarget 缩放；目标亮度低于epsilon时保留原色（无色度可用），HDR值越界需按输出显示管理，色度映射/裁剪会改变亮度。C3 对非负线性相对光强，用 L/(1+kL)，k≥0，数学压肩而非曝光校准；只混入新目标，关闭不压原图。
- T1 f_night=1−smoothstep(e0,e1,sin(solarElevation))，solarElevation角度，正弦与阈值无量纲。T2 w_day=smoothstep(b,c,s)，w_dusk=smoothstep(a,b,s)(1−w_day)，w_night=1−w_day−w_dusk，−1≤a<b<c≤1；权重非负且和1。T3 连续预设插值或带迟滞权重可另行研究；未在检查器实现。
- G1：ao=clamp(1−s*(1−smoothstep(0,h,y+))*(1−|ny|),aoMin,1)，y+=max(y−y_ground,0)。G2：可叠加两项非负强度、正长度的指数衰减，防止高度负值和负强度导致反向发亮。G3 面朝向调整只应调暗化强度，不应直接将 ao 乘以0.7+0.3*dot (否则即使无限远、水平面、ao=1仍会突然变暗)；可用 1−(1−ao)×fOrient 保持无暗化时为1。G3只数学提案。无测绘数据时都只是基底视觉提示而非真实AO。

## 5. 组合与旁路

    if disabled or blend==0 or dist>=fadeEnd or cutFlag or excludedSurface:
        return baseLit
    b=clamp(blend*(1-smoothstep(fadeStart,fadeEnd,dist)),0,1)
    ambient=chosenAmbient(unitNormal, heightAboveGround, independentParams)
    ao=chosenGrounding(unitNormal, heightAboveGround)
    win=windowMask(stableIDs,probability)*gain if actualWindowRole else 0
    local=lightContribution(actualEmitter,point) if knownEmitter else 0
    target=shoulder((baseLit+ambient+local+win)*ao)  // 遮蔽发光本身只是算术示例；物理发光可另选不乘 ao
    return mix(baseLit,target,b)

上述是可选择的结构；检查器使用中性灰色数字作为纯算术 fixture，以相对值证明有界、单调、可回退，未实现真实光源查找、动态视觉或新 shader。示例42–165m渐隐，195m早退与既有约定兼容；渐隐完全到零可提前直接返回。cut/water/foliage/turf 等按现有桥全旁路，发光语义则仅在真实窗口适用占用掩码。禁止将局部环境假光误当实际能量或真实反射。

## 6. 当前接口与证据边界

VW-150 已有 twFinish=0 显式跳过；twPreset=night|dusk|day 只是环境桥参数选择。不驱动整世界天空、雾、曝光、招牌亮度、昼夜循环；未接入字段 signOn/exposure/fogDen/fogCol/horCol/windowDay/moon 不得当实战能力。另有 NightLightField（world 2D 纹理窗口、推断光源；cellSize 4m、tileCells 32、maxTiles 16、height falloff 18m、maxIntensity 1.35、interior suppression 0.85 为代码配置，不是实测值），不等同真实3D光场。具体分配及纹理调用另量测。共享材质不等于零 GPU ALU 或零帧时增长。

离线检查器和测试 9项通过（本工具已实现子集）；修正窗概率分布、窗口与光源语义门禁、反向法线/高度与零权重旁路、黑目标色度、非法数域等。候选A3/T3/G3等未进工具或生产。真实 GPU、实战日夜和新美术画面 UNTESTED。后续强前端模型先自主方向迭代，再按同一观察/回退合同测量，不需要采用本例参数。
