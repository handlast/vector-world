# CREATIVE-MATERIAL-REALISM-1｜精确累计源码重建包
此目录不是生产默认版本，也不是新修复通过标志；它解决Helium在origin找不到累计tree的阻塞。以产品main固定commit c24d267347167d932f0bc8b84139ff7ddfd53852/tree 031f1e56c44b5c59385326641c1f3e8a7841e388，累计补丁覆盖203份已有候选源文件变化，实际重建候选tree 5dd4c1943d799a302a314c49ae98295d1d745831。独立clean index git apply --check/apply --cached、反向均已复跑，正向等于候选树、逆向等于原main。来源为已独立验收的限定展示候选，原候选有REVISE问题，不能误称已经可玩合格。产品main保持原样。
 
完整补丁为 1,613,627 B，SHA-256 978eb72245a3faad51ca3fb3dfa147764267d33437591cf3e7622078a8a8f463。为上传与核查方便拆9个纯字节片，不能分别git apply。以下命令在已有clone中执行，切勿把归档分支作为源码开发基线：
 
```sh
git fetch origin main archive/verified-tools
tmp=$(mktemp -d)
for n in 00 01 02 03 04 05 06 07 08; do
  git show origin/archive/verified-tools:source-baselines/creative-material-realism-1-exact/part-$n > "$tmp/part-$n" || exit 1
done
git show origin/archive/verified-tools:source-baselines/creative-material-realism-1-exact/SHA256SUMS > "$tmp/SHA256SUMS"
(cd "$tmp" && sha256sum -c SHA256SUMS) || exit 1
cat "$tmp"/part-* > "$tmp/full.patch"
printf '%s  %s\n' 978eb72245a3faad51ca3fb3dfa147764267d33437591cf3e7622078a8a8f463 "$tmp/full.patch" | sha256sum -c - || exit 1
git worktree add --detach ../vw-creative-exact c24d267347167d932f0bc8b84139ff7ddfd53852
cd ../vw-creative-exact
git apply --index --check "$tmp/full.patch" && git apply --index "$tmp/full.patch" || exit 1
test "$(git write-tree)" = 5dd4c1943d799a302a314c49ae98295d1d745831 || exit 1
# 真实源码现已可直接读；可在此创建独立任务分支/做真实app、render、shader增量。
# 验证回退的独立副本中执行 git apply -R --index "$tmp/full.patch"，tree须回到031f1e56...。
```
 
所有源文件属于既有候选，未改写任何正式生产文件。新修复请以该精确树为base出增量patch，使用真实消费者和消融，不再只给main research目录独立工具。GPU/触屏/生产待验。原素材证据见 review/creative-material-realism-1。
