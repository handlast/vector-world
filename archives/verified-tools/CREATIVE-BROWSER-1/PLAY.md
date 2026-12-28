# 街角工坊

打开交付目录中的 **Vector-World-Corner.html** 即可试玩，无需联网、安装 npm 包或启动服务。使用支持 WebGL 2 和 import maps 的新版桌面浏览器。若本地 HTML 受浏览器限制，已应用候选的仓库也可离线运行。在仓根执行以下命令后打开 [街角工坊](http://127.0.0.1:8618/tools/creative_corner/)。

```bash
python -m http.server 8618 --bind 127.0.0.1
```

## 第一次玩

1. 点小店屋顶、柜台或任意手建件，右侧显示实际选中构件。也可以从下拉框选取。
2. 点「放置墙板」，把鼠标移到柜台旁边的浅色网格。看到半透明预览后单击空地。Esc 取消。初始墙板为 1.8 × 1.8 × 0.18 米。
3. 点「金属」给新墙板换材质。把厚度改成 0.72，按 Enter 或点该行「应用」。宽度和厚度以中心为锚，高度固定下沿。一次提交一行，其他未提交输入会重置。
4. 点「撤销」或让焦点离开输入框后按 Ctrl / ⌘ + Z。一次退一步，退到开场小店为止。没有重做或保存，刷新会重置。
5. 输入种子 17，点「生成」，再改回 11。街景独立生成，手建不会被重新配色。正整数种子采用十进制，不带前导零，最大为 9007199254740991。
6. 拖动画面旋转，滚轮缩放。「街面视角」把相机降至 1.68 米，「回到全景」恢复初始机位。两者均为绕点观察。

## 范围与后续接入

只读街景采用原 city/render.mjs 的 createCity，固定日间六栋。真实生成链为 planDistrict → generateBuilding → bakeSector。构件使用原 636 单一事务板、633/635 尺寸与 659 材质和厚度。公共 Node 入口依赖文件系统，浏览器直接导入同一批原模块。面拾取来自原 bake 的 memberAt。网格为 10 米见方的放置表面，允许重叠，未做碰撞检测。尺寸遵守原接口的正数、上界 1000 米及浮点几何校验。极大构件可超出机位，极小构件可能不可见。

网页不接实战、物理或网络。未引入 ART、LOOKDEV、镜面、新材质、坡地候选。没有第一人称移动、角色、爪、指针锁、保存、其他风格或联机。后续控制模块可替换 app.mjs 中独占画布的 OrbitControls，并对接现有 camera、canvas 与 draw。角色交给同一 scene 的独立显示节点。建造适配继续使用 board 和 refresh，街景继续使用 loadDistrict 的替换与释放边界。现阶段不加载在途代码。

## 复核

Python Playwright、Pillow 与本地 Chromium 仅用于复验。以下命令由仓根运行。若浏览器路径不在 PATH 中，先设置 CHROME 为实际可执行文件绝对路径。测试会自行启动和关闭回环 HTTP 服务，结果目录由 EVIDENCE 指定。

```bash
EVIDENCE=/tmp/corner-http python -B tools/creative_corner/browser_check.py
EVIDENCE=/tmp/corner-file CORNER_HTML=/absolute/path/to/Vector-World-Corner.html python -B tools/creative_corner/browser_check.py
```

检查使用真实鼠标和键盘输入。非法角色、旧草稿和跨宿主等无法由常规按钮表达的反例直接调用同一页面的原事务 API。原始页面截图保留界面，另取隐藏 HTML 层后的全尺寸画布截图来比较渲染像素。固定 1280 × 800、DPR 1，测试使用软件 WebGL 2，不代表原生 GPU 或真人体验。
