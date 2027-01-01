# 美术与第三方说明

- 随项目保留原始 [MIT 许可](LICENSE) 和 [引擎声明](engine/THIRD_PARTY_NOTICES.md)；
  [Three.js](web/vendor/three/LICENSE) 与 [@pixiv/three-vrm](web/vendor/three-vrm/LICENSE)
  保留各自的上游 MIT 许可与版权声明。
- `web/assets/models/shibuya_tower.glb` 从原工程的同一文件原样迁入。
  GLB 元数据显示生成器为 `ASCAI Shibuya Sculptor v1.0`；文件内不含纹理图片。
  原工程没有附单独的权利或授权记录，元数据本身不证明权利归属。
- 游戏内人物造型、建筑和特效大部分是代码生成，不包含漫画截图和外部角色 VRM。
  原作角色名称、设定及衍生视觉表达不因代码采用 MIT 而获授权。
  对公开发行、参赛传播和商业用途，应独立确认原作元素及单独美术资源的许可条件；
  无法确认时，使用有明确权利的原创名称、造型与素材替代。
- 拖入用户提供的 VRM/GLB 仅在本地预览，导出的项目不附这些用户文件。

- 林间工坊的木材灰度小样源自 ambientCG 的 CC0 资源 [Wood080](https://ambientcg.com/view?id=Wood080) 与 [TreeEnd004](https://ambientcg.com/view?id=TreeEnd004)，仅保留风格化木纹灰度数据；见 `tools/creative_corner/wood_swatch_data.mjs`。
