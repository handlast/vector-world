# 领域后端表现协议增量说明 (`/ws?vector=1`)

本文档仅定义在现有 `/ws?vector=1` JSON 状态快照上**增量追加**的领域后端字段，不新增 WebSocket 通道，不更改现有 0.65 秒结算周期、伤害、破坏、粉尘产出、灶·开触发规则、血量或 AI 策略。

## 1. 通用约束与去重键

- **传输通道**：沿用 `/ws?vector=1` 现有 JSON 快照 + VEC1 二进制帧。
- **领域实例键**：`(domain.owner, domain.opened_at)`。
- **脉冲批次键**：`(domain.owner, domain.opened_at, environment_cut.pulse)`。
  - 服务端按**每条 WebSocket 连接**维护已下发的非空切割脉冲集合，不原地修改共享的 `dom.last_environment_cut`。
  - 同一连接上，同一脉冲的非空 `segments` 与 `dust_samples` **仅发送一次**；该脉冲的后续快照继续保留 `pulse`、`at`、`contacts`、`affected`、`pulverized`，但不再重复携带 `segments` 与 `dust_samples`。
  - 不同连接独立跟踪各自的已下发集合，互不干扰。
- **事件去重键**：
  - `domain_events[].seq`（单调递增序号，重复快照不产生新事件）。
  - `domain_events[].cast_id`（御厨子＋灶·开单次领域施放稳定标识，格式 `"{owner}:{opened_at}:furnace:{n}"`）。
- **切图与重连**：`switch_scene` / `reset` 会清空 `domain_events`、所有角色的 `_void_lock_sources` 以及当前连接的已下发脉冲集合；重连建立全新连接与场景状态，不会重播旧斩击。客户端在 `scene_id` 变化、重置或重连时也应重置本地游标并丢弃过期事件。
- **坐标单位**：遵循当前地图坐标系。`tokyo_10km` 为公制地图（`1 单位 = 1 米`）；旧地图（如 `shibuya_crossing`、`shibuya_open`、`shinjuku_ruins` 等）为场景单位，不得标注为米。

## 2. 伏魔御厨子：`domains[].environment_cut`

在 `_shred_for_dust()` 完成 `scene_destruction.destroy()` 后，保留原有字段并在 `environment_cut` 中新增 `segments` 与 `dust_samples`：

```json
{
  "pulse": 1,
  "at": 0.65,
  "contacts": [[38.1, 4.2, -3.5]],
  "segments": [
    {
      "a": [37.5, 3.0, -4.0],
      "b": [39.0, 5.5, -2.5],
      "normal": [0.0, 0.0, 1.0],
      "material": "concrete"
    }
  ],
  "dust_samples": [
    [38.0, 3.2, -3.8],
    [38.6, 4.1, -3.1]
  ],
  "affected": 48,
  "pulverized": 12
}
```

- `segments`：每次切割脉冲最多 `12` 条代表性直线（按脉冲均匀择样，不逐刀发包），每条连接每个脉冲的非空批次仅发送一次。
- `a` / `b`：来自本次脉冲实际被接受切割的向量块簇的真实世界坐标端点（`a != b`），禁止基于单点随机拼接假 X。
- **整段相抵区排除**：对整条闭线段 `a -> b` 检查与所有敌方相抵球体（excluded spheres）的相交关系，不仅检查两端点；只要线段任意部分穿过或接触相抵球体即丢弃，仅保留完全在相抵区外的合法线段。该过滤仅作用于表现采样数据，不改动真实伤害与破坏。
- `normal` / `material`：仅当被切割向量块具备可靠法线（有限且非零）或材质分类时才附带，否则省略。
- `dust_samples`：每次切割脉冲最多 `8` 个真实世界坐标点，随同批次 `segments` 仅发送一次。仅在 `scene_destruction.py` 的实际粉碎确认点（`_vaporize_block` 触发 `domain_field.pulverized` 递增处）采集，绝不从 VEC1 隐藏、区块卸载或刚体脱落推断。
- 服务器无实际命中时返回空数组 `[]`；领域半径外及与敌方领域相抵区域内的向量块不会进入 `segments` 或 `dust_samples`。

## 3. 御厨子＋灶·开：`domain_events[]`

沿用现有 `furnace_charge` / `furnace_cancel` / `furnace_release` 事件链，不另造伤害或爆炸入口：

- `furnace_charge`：附带稳定 `cast_id`、`radius`、`ground_y`。
- `furnace_cancel`：附带同一次施放的 `cast_id` 与 `reason`；取消后不发 `furnace_release`。
- `furnace_release`：在清空 `dust_fuel` 前记录实际消耗的 `fuel_used`，并保留 `cast_id`、`radius`、`terrain_radius`、`terrain_speed`、`ground_y`。
- 粉尘仅来自领域内实际被粉碎的材质；粉尘不足或取消不触发点燃；普通 `fuga_flame` 技能不走此事件链。

## 4. 无量空处：`actors[].void_control`

在 `ArenaBridge._serialize_actors()` 中保留原有布尔字段 `void_controlled`，新增结构化硬控状态：

```json
{
  "void_controlled": true,
  "void_control": {
    "active": true,
    "sources": ["gojo_satoru"]
  }
}
```

- `active`：仅当服务器实际对该角色施加无量空处必中锁（`_void_lock_sources` 非空）时为 `true`；仅进入范围或看到结界外壳不触发。
- `sources`：当前生效的锁定来源 `owner_id` 排序列表。单一来源失效时仅移除该来源；若存在其他有效来源则保持 `active: true`。
- 相抵未实际暴露时不新增锁；破壳、超时、切图和重置后均立即清零，不留旧锁。

## 5. 通用领域实例：显示名、壳体、对拼与证据

`domains[]` 只来自 `DomainManager.active`。显示名 `display_name`、`type`、基础颜色 `tint_rgb` 均来自实际实例的 `spec`。新增封闭领域不需要再注册一遍 HUD 或 VFX：没有专属美术时，客户端以该实例的中心、半径和颜色绘制一个通用结界壳；开放领域和未知类型不生成封闭壳。无量空处和御厨子的专属模型保留。HUD 和渲染使用同一对已确认的对拼实例，而不是按角色名猜配对。

经确认的破壳终局事件携带 `shell_type` 和最终几何；单纯从快照消失不等于破壳。自然到期不产生破碎。以下三件事要分开：后端存在实例、前端完成一次绘制提交、屏幕像素实际可见。前两者不能证明第三者。本改动不改领域伤害、作用范围、适应、必中或刀的数量。

玩家入口复验：`python engine/web_bridge.py --port 8767` → 浏览器打开 `/playtest` → 选择乙骨 → 进入死斗 → 按 5。展开前不应有乙骨壳；展开后检查 HUD 显示“真贋相愛”，壳体半径与该帧快照一致。对照宿傩开放领域不应出现结界球。自动回归：`node --test web/tests/domain_contract.test.mjs`；`python -m unittest discover -s engine -p test_yuta_combat.py`。
