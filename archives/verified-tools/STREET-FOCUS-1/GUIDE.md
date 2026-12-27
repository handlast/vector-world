# STREET-FOCUS-1｜VW-647 R5 静态招牌与发光件预算

固定艺术候选 60b086bf24ee2de539083231789032951184d3bb，基线 tree 9c7ac29492ce8518ccd5242b0c2521561c07c578。独立增量 tree d8a3e544671963509e07fcd2218f75c0c0b12202。归档分支不是候选源码。下载本目录两个 patch 到独立工作区之外，使用 `sha256sum -c SHA256SUMS` 核对，创建 detached worktree 固定基线；`git apply --index /path/forward.patch`，核 `git write-tree`。逆向 `git apply --index /path/reverse.patch`，恢复准确基线树。

运行 `node --experimental-loader ./tools/vw138_three_loader.mjs --test research/vw_art_v2/test_vw647.mjs`。实际消费者 `applyStreetFocusBudget(buildings, opts)`，输入真实 generateBuilding 返回的楼组，明确 expectedBlock、heroLotIds、maxVisibleSigns，输出 buildings、budgetMeta。招牌组合原子保留/去除；只处理明确 ownerPartId/signGroupKey 的真实展示发光件，未知或矛盾归属保留并报告 WAIT_INPUT。实际生成器目前无完整绑定，绝不称夜景灯全部完成。真实街段身份/真实面映射、完整STYLE-SOURCE/646联合作用、软件屏幕/原生GPU及生产仍未验；仅静态候选。例子是原有测试脚本，不需要额外依赖。
