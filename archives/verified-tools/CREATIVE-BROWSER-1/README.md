# CREATIVE-BROWSER-1：街角工坊（独立最低限度可玩候选）
 
本归档为可逆增量，未应用产品 main。基础为上一阶段 [CONSOLIDATED-MAIN-CHAINS-1](../CONSOLIDATED-MAIN-CHAINS-1/) 精确候选树 926cd4e7fc78a058d4e16bbdd77a4cca14620be9；先从精确产品 c24d267347167d932f0bc8b84139ff7ddfd53852 对应树 031f1e56c44b5c59385326641c1f3e8a7841e388 应用前包，再应用本 forward.patch，最终树 ae5528119e288117b0ba4f15cf2ad48741d2ab6d；reverse.patch 回到合装树，之后前包逆回产品基线。根独立实测精确。
 
直接仓根启动 `python -m http.server 8618 --bind 127.0.0.1`，打开 `http://127.0.0.1:8618/tools/creative_corner/`。可试玩单文件 HTML 已交付所有者，本公开归档保留精确源补丁和可复现构建脚本，不公开导出文件和完整私有截图。将本目录 pack.mjs 拷贝至候选仓根外的合法位置，在候选仓根调用 Node24：`O=/absolute/output-dir node --experimental-vm-modules /path/to/pack.mjs`（输出目录预先存在）；产物 1,326,355 B，SHA256 6c675b4b09276b0a4f8fe61457e9715dd0a3fb3f407116a7fe19c111a8f82b39。报告和说明内的相对截图/HTML链接对应原始交付目录，不是本公开目录。
 
根验证全部交付SHA、本包正反树、实际本地离线HTML打开且无网页错误/网络。原生 Sol 6.2 High 独立以 file:// 真浏览器运行，实际选中屋顶、concrete→metal→撤销，原尺寸保持；真实点击放置墙板后厚0.72得到z[-.36,.36]，种子生成保持手建状态，街面相机Y1.68，无页面错误。提交方 HTTP/file 各50项、材质像素42964变化且撤销零差；根和Sol未复跑所有100项，不宣称硬件 GPU。限定可试玩：旋转观察、种子街区、真实手建件选中/放置/宽高厚/材质/撤销。真正第一人称行走、花枝鼠、重做、门洞、存档、其他风格、地形、GPU和联机仍未接入或WAIT；不得将此视为正式生产功能。
 
本包原始报告 [REPORT.md](REPORT.md)，试玩说明 [PLAY.md](PLAY.md)，精确 SHA [SHA256SUMS](SHA256SUMS)。所有外形/构件仅作虚构游戏普通创作展示。
