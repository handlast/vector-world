# 向量世界 · 六角色像素体素版

独立 3D 资产预览。下载本目录的 `models-and-preview.zip` 可获取已导出的六个 GLB 与离线预览。解压后运行 `python -m http.server 8772`（Windows 也可 `py -m http.server 8772`），打开 http://127.0.0.1:8772/ 。可拖动卡片转视角，切换待机及示范动作。GLB 可导入 Blender 或 Three.js。各模型在预览中独立取景，不用于比较设定中的体型比例。

五条悟、宿傩为七头身，乙骨忧太六头身。里香、魔虚罗、鄂吐为异形资产，不套人形外观。默认 Y 向上、+Z 朝前。具体角色的武器配件、骨架及动作可用范围见源码。未接入正式战斗，也没有改变线上仓库。

也可直接在仓库根目录运行 `python -m http.server 8772`，浏览 http://127.0.0.1:8772/web/previews/character-voxel/ 。Three.js 授权见 [vendor/three/LICENSE](../../vendor/three/LICENSE)。源模型自带示范动作，导出脚本写入独立的 `glb/` 目录，不改变战斗资源加载。
