# CREATIVE-ABC-CLOSURE-1 独立复核（2026-12-29 00:30 北京）
结论：REVISE，保留限定试玩候选；不是生产发布。原始交付独立审查分支 review/creative-abc-closure-1，commit a0f48e31fb5c84320e33ef7245248b0691fb2915，产品 main c24d267347167d932f0bc8b84139ff7ddfd53852 未改动。下载清单 11/11 SHA256 匹配，独立原始补丁正向、独立 reverse.patch、反向 -R 均精确复原：base 920122362fa9f41b30566ab04b8d01d2e365eba9 ↔ f426a5b6bff7ce5bf567aca2e9d1a4bba565b058。Node v24.24.0，完整可用套件 145/145 PASS。本次运行比报告列出的144项多1项；不是通过数字认证整体。
实际原HTML SHA256 e7907d94b88db4d601bf7ed30b58087a43eff133997e297c5056c00d08188439。根独立重跑软件 Chromium WebGL2 桌面1280×800及模拟触屏430×900，桌面五件、窗/门空洞射线均0、保存前后6缓冲完全一致，手机模拟窗洞0且撤销恢复，GL/页面异常/外联均0。原提交的桌面脚本直接注入四墙，不能单独证明玩家入口；Sol另使用4次实际界面墙板/旋转/鼠标放置，从空地完成墙、窗、屋顶、保存/清空/恢复，五件身份坐标偏航及基础元数据一致（实际鼠标而非四墙直接调用）。不可将这些结果外推到原生GPU、真实Android触控或正式多人游戏。
## 根验与Sol新增反例
详 SOL-INDEPENDENT-ABC.md、sol-adversarial-probes.log 和可复跑脚本。A 30°倾斜板局部真实命中高度1.38207250m，诊断误判2.35320508m水平支撑，还判浮空件stack_support。实际UI既有真实三角支持检查不受此结论直接覆盖。B 真实旧无遮挡射线在墙开洞后的当前revision可冒充新版宿主；实际UI第二窗重叠直接拒绝且无尺寸/位置控制。C 四墙每轴0.15m间隔、实际角间隙约0.212m仍被判闭环；L屋顶x→z参数变化却8子件几何SHA不变。保存和事务：513个合法实体件（预算1024）可导出不能恢复；合法复制源标识t/p变t/copy；一键清空5件后一次撤销只恢复1件。以上是现有已承诺范围的真实缺陷，不能混作已声明不支持的复杂曲线或任意多边形。缺真实底层非挤出曲面、谷线布尔、roll、实机GPU继续WAIT。真实房子可试玩但不要当成alpha正式验收。
## 对照 Tiny Glade（公开开发者主张与本次实拍）
- 操作从空地能放四墙并出屋顶是实质性进步；但选中后工程控件/按钮仍多，一面墙第二洞无法移动，欠直接拖动的持续反馈。
- 真实砖列和木栏已优于纯色块；同机位屋顶实拍仍为大面积平滑深蓝面、砖排列整齐、木材光泽与边缘加工弱，缺瓦片/木板/金属接缝的形态和微变化。用实际材质结构和可选表层差异，勿用纹理冒充真实开洞。
- 现有场景光线偏平，接地影不够细腻，地面周围是大片空白；需要同太阳角度接触影、柔和明暗层次、少量真实环境衍生物反馈。声效实机/整体风格尚未独验，不虚报。
- 优先：修真连接/开洞/屋顶/存档的可信闭环，之后材质加工、光影和声音并行。不要限制玩家手工自由组合；自动生成的美术规则与手动玩家仅可选提示明确分开。没有证据给量化总体相似度。
公开访谈 https://newsletter.gamediscover.co/p/how-tiny-glade-built-its-way-to-600k 与官方 https://steamcommunity.com/app/2198150/allnews 只能证明其设计取向和部分公开实现，不代表我们知道内部所有算法。
复跑命令：从与 checkout、receipts 相同布局的审查目录，node --no-warnings --loader ./checkout/tools/vw138_three_loader.mjs --test ./checkout/tools/creative_corner/*.test.mjs ./checkout/research/vw_633_635_r5/test_*.mjs ./checkout/research/vw_636/test_vw636.mjs ./checkout/research/vw_657/test_*.mjs ./checkout/research/vw_659/test_vw659.mjs；node --no-warnings --loader ./checkout/tools/vw138_three_loader.mjs ./sol-adversarial-probes.mjs；CHROME=/path/to/chromium python sol-browser-actual.py。原始作者文件仍在审查分支；本报告及证据不是生产合入。
