# MANUAL-PART-1  交付与验收

状态为 OFFLINE_PREP。范围为虚构游戏静态矩形构件的编辑和显示数据。产品 main 未改动，无 push 或 PR。屏幕、原生 GPU、玩家输入与生产接入为 WAIT_INPUT。没有真洞口或实战能力结论。

## 使用

先在解压目录运行 `sha256sum -c SHA256SUMS`。以下命令从有指定提交的仓库根目录运行，将 P 设置为解压目录绝对路径。Node v24.24.0，Three r180，使用仓内 loader，其 ExperimentalWarning 不影响本次执行。

```sh
P=/absolute/path/to/MANUAL-PART-1
git worktree add --detach ../manual-part-1-test c24d267347167d932f0bc8b84139ff7ddfd53852
cd ../manual-part-1-test
git apply --check --index "$P/forward.patch"
git apply --index "$P/forward.patch"
git write-tree
sh "$P/example.sh"
node --no-warnings --experimental-loader ./tools/vw138_three_loader.mjs --input-type=module < "$P/repro.mjs"
node --no-warnings --experimental-loader ./tools/vw138_three_loader.mjs --test research/vw_633_635_r5/test*.mjs
node --test web/tests/tw-city.test.mjs tools/vw138143_city_adapter.test.mjs
git apply --check --index "$P/reverse.patch"
git apply --index "$P/reverse.patch"
git write-tree
git status --porcelain
```

- 基线提交 c24d267347167d932f0bc8b84139ff7ddfd53852，树 031f1e56c44b5c59385326641c1f3e8a7841e388。
- 候选树 ed96c4384e08ee049f480ff61d5dd29c7892e837，完整独立正向补丁 forward.patch。reverse.patch 从候选回到基线。
- 已单独应用原 634 R5、635 R5 且树恰为 70cc362bc3da342fb19ce3291949c5608c7b1366 时，改用 from-634-635-R5.patch 代替 forward.patch。复现旧结果时，在该中间树上运行上面 repro.mjs 的命令。两条路径都在第二份工作区实测，见 roundtrip.log。入口输出 evidence.log 在新副本逐字节一致，示例输出只差 Node 警告进程号。
- GUIDE.md 含完整使用方法。example.sh 直接摘自该指南。示例执行创建、取消、编辑、复制、删除、撤销及合批，实测 36 个三角形，见 example.log。

## 来源与改动

本机私有原件 helium-main-1746-originals.zip 为 17067 字节，SHA256 为 627526d661c0654168db6593cffd7b815660dbf6afe3e68bb58d219e0d82bfb6。逐字节核对其中的 0001 和 0002，未采用 350/351。原件散列详见 sources.txt。补入旧 633 R3 原测试，仅变更所在目录。保留原 634/635 R5 测试。633 仍负责创建与实际 Float32 烘焙检查，补充探针释放及冻结快照共享。634 复用原 ID 和撤销账本，增加编辑历史、版本和代际排序。635 修复局部轴并补上输出校验。新增 manualParts.mjs 提供一次导入的编辑会话。仓内研发索引增加一行。未改 city、Three 和其他产品源码。

旧 635 旋转用例只断言结果存在。按原始四点绕 XY 原点旋转 30°，中心锚点局部 x 增加 0.5。R5 用 XY 包围范围缩放，宽 2.23606797749979、高 3.1224989991991987，归一化点积 −0.12403473458920836，反向 NON_RECTANGULAR_POLY。现在沿 0→1、1→2 两条边位移，保持独立 z 和世界 yaw。每次从固定局部基准和累计偏移重新求角点，避免零点残差进入 Float32 位置与 UV。新宽 2.5、高 3，点积 5.921189464667501e-17，反向宽 2、高 3、点积 0。见 before.log、after.log 与 evidence.log 的 exactXY。原例三次独立烘焙，反向六缓冲逐字节一致。

## 实测结果

原 R5 的 2 项在修改前通过，见 original.log。候选 3 项原任务测试和 1 项入口回归均通过，见 tests.log。仓内 tw-city 与 vw138143_city_adapter 共 14 项通过，见 city.log。未跑全仓测试。下表为本次双件样本 position SHA256 前 12 位。它与旧批次的样本和单件测试分别记录。

| 轮廓与改动 | A1 | B | A2 |
| --- | --- | --- | --- |
| 0° 高 3→5→3 | f101016f4db5 | 587688aa1347 | f101016f4db5 |
| 30° 宽 2→2.5→2 | 81a8e7c9e4ab | 9f44c9d271bf | 81a8e7c9e4ab |
| 30° 高 3→4→3 | 81a8e7c9e4ab | 6141ca08dfe9 | 81a8e7c9e4ab |
| 30° 深 0.4→0.6→0.4 | 81a8e7c9e4ab | 5495d0c4151e | 81a8e7c9e4ab |

每组新建 detail 和 macro 两件，选件另有 yaw 0.37。每态独立调用 bakeSector，48 顶点、24 三角。逐面以顶点索引和输入顺序核实 memberAt，核对源 ID、代际、尺寸、四角点积及世界方向。比较 position、normal、aCol、aUv、aSem、index 字节。选件 B 位置变化，非选件六项不变，反向、重建、撤销都得到原缓冲。evidence.log 前四行是每态的字节数、完整散列、三角身份及非选件散列，第五行为原反例六散列数组，顺序同上。拒绝项覆盖 NaN、负尺寸、错 LOD、斜形、Float32 塌缩、重复与跨域 ID、删除及撤销新增后的 ID 复用、取消和过期预览。未声明任意长序列数值精确可逆，精确历史恢复使用 undo。
