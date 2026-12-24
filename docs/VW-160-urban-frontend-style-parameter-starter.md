# VW-160｜现有表现参数的工程边界（不指定美术风格）
基线 `6b2baf162e0a1d8c781e02e47cd035f457ffc820`（tree `4470b7b6b97d73f3f7415b8b98ab58a7632b6acf`）。仅新增独立资料、校验器和测试，不修改生产运行路径。

## 真实入口
- 正式涩谷实战：`/?scene=shibuya_ward_2025&fighter=gojo&play=1` 默认请求 TW 夜间材质桥接（不是全局日夜切换）。
- 显式 `twFinish=0` 从新页面进入不加载桥接；`twFinish=1&twPreset=night|dusk|day` 请求已有预设。实际加载仍须运行时检查，已加载桥接的 A/B/A 仅二值开关。当前无自定义 blend 或 style-profile JSON 加载器。
- 现有桥接仅影响环境表面的连续材质、模拟补光和反射；不改变建筑网格、碰撞、支撑、技能/伤害判定。没有真实 GI 的声明。

## 能力分类
| 类型 | 本基线字段 |
|---|---|
| PUBLIC_ENTRY | `bridge.enabled`、`bridge.preset` → URL |
| PRESET_DERIVED | 二值 blend、sunDir/sunCol/skyCol/gndCol/urbanGlow/ambI/lampOn/wetness/night：直接来自现有预设，不能用 JSON 或 URL 任意覆写 |
| LOW_LEVEL_ONLY | legacy fogColor/fogNear/fogFar/emissiveBoost；bevelAO 有渲染器方法但非实战公开样式入口 |
| READ_ONLY | 固定材质 slot → TW 语义映射，不是可写配置 |
| PROPOSAL_ONLY | 色板、变化的工程参数、可选未来实现均为设计输入，不会自动生效 |
| PREVIEW_ONLY | horCol/signOn/windowDay/fogDen/exposure、city/finish flags：独立预览接口，实战不透传 |
| UNKNOWN | 粗糙度/法线强度/高光/金属度缩放、liveRoleAlbedoOverride、LOD 衰减范围未公开挂接 |

`data/VW-160-neutral-style-profile.json` 仅供技术回归使用，禁止拿来给独立创意模型预锚色板或风格。其现有预设快照不是设计建议。自定义参数先作为设计提案，工程代理另行接入与验收。
`tools/VW-160-style-profile-validator.mjs` 严格拒绝未知结构、虚构实时字段、非二值 blend 和不匹配实际预设的实时值；仅返回**预期** URL 和由实际桥接构造器得到的 uniform 快照。OFF 快照为空。低层参数和预览参数单独记录。离线差异器不证明同一几何、GPU、额外 draw calls 或纹理占用，均 UNTESTED。

```sh
node --test tests/VW-160-style-profile.test.mjs web/tests/tw_live_material_bridge.test.mjs web/tests/playtest_modes.test.mjs
```
