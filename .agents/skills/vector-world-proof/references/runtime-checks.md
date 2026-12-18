# Runtime checks

From the repository root in an environment with the relevant dependencies:

```text
python -m unittest discover -s engine -p "test_*.py"
node --test web/tests/*.test.mjs
python tools/verify_standalone_browser.py
```

The browser check needs the development requirements and a Playwright Chromium installation.
An existing Chromium path can be supplied with `--browser-path`; use `--software-webgl` for Linux software rendering, not hardware FPS claims. Use `--screenshot <path>` only when a visual artifact is useful. The runner starts and closes its own local server, on a separate port. Check `--help` before using optional feature flags.

| Change | Evidence | Counterexample to check |
|---|---|---|
| Skill loadout or aim | Same start, one changed module, actual paths and target HP before/after; preview uses server geometry | Drawn area without a hit, or repeated HP loss where the same cast's lanes overlap |
| Building destruction | Live VEC1 deltas and a player move through the exact affected opening | Nearby intact wall still blocks; no visual-only shell |
| Boss blueprint or detach | Validated blueprint; formed parts and moving colliders; record connection ID, poses and enabled moves | A graze away from the connection must not detach; after detachment the old collider and pending dependent attack must not survive |
| Scene change or reset | Observe JSON and VEC1 with a delayed full frame; capture the first rendered new scene | Old data cannot pair with the new scene; no empty ready frame or stale player input |
| Rendering or performance | Matched camera before/after and a real browser run; document viewport and renderer | Verify outside the chosen shot; do not call a synthetic or off-screen metric on-screen FPS |

This matrix includes future feature gates, not a claim that every mechanic or automation already exists. Inspect the current branch before testing.

## 许愿实验：只在主流程需要时打开

- **把愿望写成一张实验卡。** 例如「QFRONT 首次倒塌时，后端帧耗时 p99 比基线减半」。固定版本、场景、机位、触发输入、采样窗口和重复次数；碰撞、承重结果及玩法不能变。标明试验上限，没达到也要交基线、实测和取舍，不换指标充数。后端指标与浏览器帧时间分开。
- **从功能表进最短路径。** 先找上表对应功能、玩家入口、成功证据和最容易误判的反例。用仓库现有 CLI 或浏览器脚本保存命令、种子、日志和必要截图；手动跑通之前，不新造工具。相同操作经常重复且覆盖不到时，再把它收成可复用命令。
- **按风险提高验证强度。** 确定性问题先用回归测试；输入组合多时，用固定种子生成案例并保留失败例；规则状态少且代价高时，可枚举状态与不变量，或对关键子系统做形式化验证。把时间和算力优先用来证明最容易出错的地方。
- **先内环，再外环。** 同一个失败能稳定复现、同一个修复能稳定验证，才把它交给 CI 或告警任务。外环先报告证据；自动改动或推送必须在已授权范围内，不能拿坏流程扩大产量。
