# VW-165｜连续材质、多尺度噪声：独立公式菜单

纯数学、离线检查；不指定美术风格、颜色、建筑样板，不接生产 shader。以下函数是可替代候选，不要求同时使用。所有示例参数属于可调假设或已有代码常量，并非材料测定值。GPU 成本、混合区外观、浏览器实战均 UNKNOWN。

## 1. 坐标连续性

现有 VW-150（web/tw_live_material_bridge.js）按 |Ng.y|>0.5，否则 |Ng.x|>0.5 决定平面，阈值可能使斜面坐标突然切换；不是严格的最大分量选择。可保留在轴对齐平面，或选软三平面/3D噪声：

- 静态共面构件使用共享世界锚 p=pw（m），同材质同相位；运动构件可使用同一逻辑构件刚体坐标 p=Rᵀ(pw−t)，法线、导数同时变换到局部空间。任何局部偏移 δ 必须以米计，或把无量纲种子相位加在 p*f 之后。独立构件随机偏移不保证跨构件连续，真实材质边界允许不同。
- 软权重 w_i=|n_i|^k / Σ|n_j|^k，单位法线、k>0；S=w_x S(p.zy)+w_y S(p.xz)+w_z S(p.xy)。仅精确零权重可直接跳过采样；原稿的 |n|max>0.995 快路径在阈值处产生跳变，已删除。若需要近轴优化，应选有连续过渡的近似并实机检验。
- 连续标量噪声不保证真实几何锐边无缝，硬法线、UV 方向、角色差异与混合引发重影需独立验证。3D 值噪声或梯度噪声是候选，不必强制选择。

## 2. 频率与像素足迹

设 f_i=f_0 L^i（m⁻¹，值噪声中表示格点频率而非严格正弦波频率），a_i=G^i（L>1, 0<G≤1），F_i=1-smoothstep(c0,c1,rho*f_i)，0≤c0<c1≤0.5。取

    g = Σ a_i F_i (2 noise_i(p f_i)-1) / Σ a_i

分母必须包含预算内全部八度，包括已静音的八度。否则某一八度刚归零时分母突变导致其余八度振幅跳跃。只在 rho*f_i≥c1 时提前退出后续采样，绝不重归一。g∈[-1,1]，不保证有限空间上严格零均值。可分别对投影计算坐标到像素的雅可比 J，rho=最大奇异值 J（m/px）；廉价保守上界为 sqrt(||dpdx||²+||dpdy||²)。简单 max(||dpdx||,||dpdy||) 可能低估斜向最大伸缩。离线检查器接受调用者提供的非负标量 rho，不计算屏幕导数；为了可重复数值边界，限制 |p|、f0、rho、输入梯度≤1e6、1<L≤8、八度1–4；超界须拒绝或重定标，这些仅数值防护。0.5 cycles/px 仅是正弦采样尺度提示；值噪声有宽频谱，本衰减是抗混叠启发式，不是严格带限证明。

VW-150 当前 twFbmL 最多4八度，幅重先0.5再乘0.5，频率乘2.07，窗口0.20→0.50，未用本文归一化公式。本文参数范围仅建议探索，勿照搬当前样式。

## 3. 磨损与法线

令 h_rel=pw.y−当地地面基准（米）；无可靠地面数据时不得将世界零点当所有街区/楼层地面。污垢掩码 W=clamp((a_h(1−smoothstep(h0,h1,h_rel))(1−|Ng.y|)+a_e*edge+a_c*cavity)*n,0,1)。未提供可靠几何 edge/cavity 时置0。潮湿 D=wet*smoothstep(t0,t1,noise_macro)*smoothstep(n0,n1,Ng.y)，避免硬坡度阈值；该掩码不是流体或积水模拟。

令 b=clamp(blend×distanceFade,0,1)。先计算目标参数，再与原值插值：

    lit_target = baseLit * (1-d_dark*W)
    rough_target = clamp(rough0+(roughWet-rough0)*D+delta_r*W,r_min,r_max)
    spec_target = clamp(spec0+(specWet-spec0)*D,0,1)
    output = mix(base,target,b)

baseLit 已是线性光照颜色，不应称为反照率。只钳制目标，避免 b→0 时已有粗糙度0或1被错误拉到0.04/0.98。距离 fade=1-smoothstep(d0,d1,dist)，示例42–165m；dist≥d1 或 blend==0 先返回原值。VW-150 实际额外早退阈值195m，blend<0.001；草稿选择严格 0 以减少硬阈值。切面和被排除语义始终旁路。

屏幕导数法：r1=cross(dPdy,Ng)，r2=cross(Ng,dPdx)，det=dot(dPdx,r1)（m²/px²）；有效时 N=normalize(|det|Ng−sign(det)(dHdx*r1+dHdy*r2))。面积退化判据应按导数尺度设相对阈值；现有1e-8是固定数值。H 是以米计的有界高度信号；在非一致片元控制流或材质边界求 dFdx/dFdy 的结果可能不可靠，不宣称已消除跨 quad 伪影。

替代方案：用解析或稳定有限差分得到噪声梯度 ∇g（m⁻¹），乘高度幅度 A（米），再投影 q=∇H−Ng dot(Ng,∇H)；q 无量纲。将 q 长度钳至 tan(theta_max) 后 N=normalize(Ng−q)，可保证偏角上限。示例 A≤0.005m、theta_max=35°、足迹和掠射角衰减均为提案。离线工具接受外部 h_grad 作为 ∇g，乘 A×fade，以局部固定衰减近似，未实现整段高度场解析梯度；若要精确梯度必须包含权重/钳制/衰减变化的导数。纯法向梯度投影为零，N保持原值。禁止 cut、SIGN_EMIS、PAINT 法线扰动；cut/water/foliage/turf 全效应旁路。m_idx 是现有 renderer 的压缩映射索引，不能把它当所有 wire slot。

## 4. 接入伪代码（非生产实现）

    if blend==0 or dist>=fadeEnd or cutFlag or excludedMaterial: return base
    p,Nlocal,projectedFootprints = anchor(worldPoint, normal, derivatives, stableAnchor)
    g = softTriplanarFixedDenominator(p,Nlocal,projectedFootprints,params)
    W,D = boundedMasks(worldGroundRelativeHeight,normal,noise,availableAttributes)
    b = blend*(1-smoothstep(fadeStart,fadeEnd,dist))
    target = candidateColorRoughSpec(base,W,D)
    normal = projectedGradientTiltLimitedNormal(base.normal,heightGradient*b*filter) if allowed else base.normal
    return mix(base.colorRoughSpec,target,b),normal

可用现有流程或只挑一个候选，不需复制此示例。正式 Ward 现有 twFinish=0 跳过桥；新增实现需保持同一 explicit opt-out、旧默认行为的回退合同，不能借草稿改核心或几何。

## 5. 独立正负例校验

原稿缺少逐八度临界点与近轴 0.995 反例，对零权重粗糙度和纯法向梯度也会产生错误。修订检查器新增这些回归、非法频率与 NaN 输入拒绝；12项 Python 离线测试通过。数值测试只证明本工具已实现子集，未验证任何实际 WebGL2、运动构件、几何缓冲、解析导数或高刷新率。Khronos [glTF PBR规范](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html) 仅作为粗糙度/金属度概念参考；不据此推断材质实测范围。
