# VW-464 · 同源单件静态改色复跑

在 LOCAL-EDIT-COMMAND-1 树 4e423b2db17ef83df09dbc643a1fa841e654099d 上安装本增量。使用 Node 24 和仓内 Three r180。仓根命令如下。

```bash
set -eu
A=research/preview/editability_aba
run_vw464() { node --no-warnings --loader ./tools/vw138_three_loader.mjs "$A/cli.mjs" "$@"; }
pick=$(run_vw464 pick 11 1 0 all 171)
echo "$pick"
run_vw464 run 11 1 0 all "$pick" '[0.1,0.7,0.3]' '[0.9,0.23,0.4]'
node --no-warnings --loader ./tools/vw138_three_loader.mjs "$A/test.mjs"
```

函数入口在 editability_aba.mjs。describeFace(seed,count,index,lod,face) 从真实预览拾取三角形，返回规范 JSON 数组字符串。字段依次是正整数 seed、规划数量、从零开始的地块序号、绘制 LOD、从零开始的活动 faceIndex、楼 ID、构件 ID、role、构件 LOD、源序号、活动 index 起点与不含的终点。绘制 LOD 支持 all、macro、detail。先查看所选件，确认后原样传入 runABA(seed,count,index,lod,pick,a,b)。选择只描述本次规划和命中条件，无授权作用。换规划或 LOD 需另选。不要跨代码版本复用。

a 和 b 是两组三个分量的普通 JS 数组，CLI 传 JSON 数组。固定 exact 和 color。每个分量为 [0,1] 的有限线性 RGB，拒绝负零。两色按 Float32 舍入后须彼此不同，且都要区别于真实原色。目标应为独占顶点、可恢复均匀原色的可见构件。失败抛异常，CLI 报 REJECTED 并退出 1。没有候选快照、键、SHA 或旧回执输入。

pick 只帮助选择。每次 run 另开三份同进程独立会话，各自规划、保存、加载，按本代真实面与语义重新选择，用当次活键各提交一条命令，依次写 a、b、a。旧键拒绝试验不会推进版本。每代在退出时释放。A2 重建并重新应用 a，无撤销栈和自动迁移。工具核对全楼、标签、当前代与活动范围，独立重烘同一真实源，逐面检查 memberAt，逐字节比较整份属性、活动 index 与 triangle_member，并通过 DISPLAY-RESOURCE 和 Three Mesh 读回。faults.mjs 仅用于测试进程模拟读回损坏。

输出 STATIC_COLOR_ABA_OK 只表示本次受信任进程的 CPU 实跑通过。各 stage 的 before 和 after 含七项字节长度及摘要，changedBytes 是逐字节差异数。time 为进程 CPU 微秒及墙钟毫秒。报告可复制，无签名和身份效力。跨进程证明、改宽深、高度路径、持久编辑、真实屏幕、原生 GPU、玩家和生产均 WAIT。旧固定源校验仍拒绝 grammar.mjs。
