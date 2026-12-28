# 已独立验收的工具归档

这是可复用候选交付目录，**不是生产主线或已合入的功能**。每包正向与逆向补丁均从相应固定基线单独使用；不要将归档分支直接当作已应用候选，也不要未经联合验收盲目叠加两个包。历史报告保留交付时状态；2026-12-27 所有者明确要求入仓归档，因此另行将这些经过审查的纯文本交付放入独立分支。

## 推荐替代安装入口（2026-12-28 09:57）
[CONSOLIDATED-MAIN-CHAINS-1](CONSOLIDATED-MAIN-CHAINS-1/GUIDE.md) 以一个累计正向与逆向补丁代替下方21个历史包的原两条安装链。精确候选 926cd4e7fc78a058d4e16bbdd77a4cca14620be9，根33+65+61测试过及seed83/89实测，统一五域静态API，保留旧导入。固定眼睛与四个艺术包仍各自独立基线，未合并；浏览器/GPU/生产WAIT。不要在旧候选上重复套装。下方历史包仍保留用于追溯/独立验收/回退，不是26套都需安装。

| 工具 | 固定基线 | 候选树 | 验收与适用范围 |
|---|---|---|---|
| [MIRROR-1](MIRROR-1/USAGE.md) | LOOKDEV-1 7d4d3056 增量 | 80d98df95c331ea6ad7919a30607e0873fb71fdc | 30/30根复跑，实图冷启动与A/B/A、纹理7→8→7，单实际玻璃平面；限办公近景，通用机位/GPU/生产WAIT |
| [LOOKDEV-1](LOOKDEV-1/USAGE.md) | review/art-grammar-1 60b086bf | 7d4d30569a7fb7013b6dd93dbc3868e212107feb | 68/68根复跑，真实软件WebGL2 A/B/A及18原档像素守恒；两套可选静态光照与共享解析天空反射，原生GPU/生产WAIT |
| [GROUND-STREET-1](GROUND-STREET-1/USAGE.md) | c24d267 | 6ebe69337fc0a82d678c6dd377e15435e74229f4 | 13/13根复跑，独立文字种子接缝17样点零差、484真实三角，精确逆回；只东南横街真实坡面与人行道切片，整街/浏览器/GPU/生产WAIT；可另与926cd4e7合装，仍非生产 |
| [WALL-OPENING-1](WALL-OPENING-1/GUIDE.md) | c24d267 | 24667f1fb40b00c39b8a4f07d1c7302dca90c225 | 24/24，静态墙片开口与材质层；UI/GPU/生产未验 |
| [EYE-SOURCE-2](EYE-SOURCE-2/EYE-SOURCE-2.guide.md) | c24d267 | 9c7c2e0a048daffd1ebaefecdbbf5acd5a097634 | 20/20，固定两栋静态建筑编辑数据、来源与属性；UI/GPU/生产未验 |

| [MANUAL-PART-1](MANUAL-PART-1/GUIDE.md) | c24d267 | ed96c4384e08ee049f480ff61d5dd29c7892e837 | 18/18，创建、复制、尺寸、撤销；同ID换材/移动与真实UI待接 |
| [EDIT-INPUT-1](EDIT-INPUT-1/EDIT-INPUT-1.guide.md) | c24d267 | 400ad98081aafa410427925793c37716356cdade | 30/30，有限宽深输入/吸附/撤销；完整实际玩家输入未验 |

| [FREE-BUILD-CLOSURE-1](FREE-BUILD-CLOSURE-1/GUIDE.md) | c24d267 | eabd017d425408570cd2c011bacb3e9488bb3985 | 28/28原测与独立6/6交错编辑；636/657同事务，覆盖前两包相关功能；659可开发，UI/GPU/生产仍待验 |

| [FACADE-TRIM-JOINT-1](FACADE-TRIM-JOINT-1/GUIDE.md) | review/art-grammar-1 60b086bf | 4300e615152c8a123ea1a45777921ca48fdb063d | 8/8＋10/10额外真实楼，653–655共同立面与饰件工具；静态显示，屏幕/GPU/生产未验 |

| [MANUAL-MATERIAL-1](MANUAL-MATERIAL-1/GUIDE.md) | FREE-BUILD-CLOSURE-1 eabd017d | 7e02c24b48376f7598e14915a367cdd7053a0d01 | 34/34＋12/12真材质厚度、659输入白名单修复；静态工具，UI/GPU/生产待验 |

| [EDITOR-GESTURE-1](EDITOR-GESTURE-1/GUIDE.md) | c24d267 | 9731d18792a7de5854c3ac6cb8c0bbd26fa9fe6d | 76/76＋真实软件WebGL程序鼠标、DPR2额外3项，矩形构件宽高厚度水平编辑与撤销；包含前置，真人/触控/原生GPU/生产未验 |

| [STYLE-SOURCE-1](STYLE-SOURCE-1/GUIDE.md) | review/art-grammar-1 60b086bf | 18df90a273de93c3f9812e845d6bdb617b9b12fc | 34/34＋真实额外6楼12独立分叉；645/648同源不可变调色与昼夜、恢复新材质源；静态属性，屏幕/生产待验 |

| [DISTRICT-DATUM-1](DISTRICT-DATUM-1/GUIDE.md) | review/art-grammar-1 60b086bf | 8f56cf0b55d2e331491e45d41a1b12b26ae02b42 | 90/90 stock、0压扁、464实例197发光233遮挡同步；静态CPU数据，真实屏幕/生产待验；647未含 |

| [STREET-FOCUS-1](STREET-FOCUS-1/GUIDE.md) | review/art-grammar-1 60b086bf | d8a3e544671963509e07fcd2218f75c0c0b12202 | 647 R5真实三seed混合灯3/3及额外9组，原子招牌、未知绑定WAIT；静态显示，真实屏幕/生产未验 |

| [GENERATOR-HEIGHT-TAGS-1](GENERATOR-HEIGHT-TAGS-1/GUIDE.md) | c24d267 | 8064656a152d41581a032f381af24a2d52bcbd14 | 52/52＋原2/2＋城市16/16、根额外三seed18反例；真实高度、标签共源同进程可用。旧固定源R3整套与VW425 WAIT（未改哈希）；非生产 |

| [HOST-PORT-SHELL-1](HOST-PORT-SHELL-1/GUIDE.md) | 605 tree8064656a 或 c24d267累计二选一 | db261d17bf00e2586c19060ae95f1e4494afbc10 | 9正34反联合、根额外27反，3真实seed及正逆精确；静态当前源、局部构件锚点及显示壳。不可视为通行或物理，旧固定源/生产WAIT |

| [PREVIEW-CONSUMER-SAVE-1](PREVIEW-CONSUMER-SAVE-1/GUIDE.md) | HOST db261d17 或 c24d267累计二选一 | 84424abe0a1a79d41cc5a0cb53055e58fe87f0ad | 30正30反、17故障，真实3seed活动LOD/配方颜色及恢复；房间未测绘、改宽深UNVERIFIED，575真实像素/GPU/生产WAIT |

| [DISPLAY-RESOURCE-1](DISPLAY-RESOURCE-1/GUIDE.md) | PREVIEW 84424abe 或 c24d267累计二选一 | 5bb9fa940834264d341befb75a952fcafba3a29e | 37项独立/联合、根三seed真实借阅/释放；同步城市配置正常替换，异常关闭仍待修；585未核验数值、GPU/生产WAIT |

| [ENGINE-CONTRACT-1](ENGINE-CONTRACT-1/GUIDE.md) | DISPLAY 5bb9fa94 或 c24d267累计二选一 | 943f3d09e1e45a46eebb113e2cfe85c4b5927335 | 563/564/567真实共用活动范围/颜色、3seed错写24→0；仅可信独占静态副本，外部几何更改不获持续来源验证；GPU/生产WAIT |

| [RESOURCE-CLOSE-1](RESOURCE-CLOSE-1/GUIDE.md) | ENGINE 943f3d09 | b3042908ef8816c93415c98ad47976e81ab35191 | VW-606关闭前后异常真实专项3/3、原20/20、资源联合37/37；根独立seed17复现修复、精确正逆；回收自身异常/外部重挂/GPU/生产未验 |

| [SEMANTIC-SOURCE-1](SEMANTIC-SOURCE-1/GUIDE.md) | RESOURCE-CLOSE b3042908 或 c24d267累计二选一 | 2f3891cb807c142bbf6e3f28dbca3c50e3dbba2d | VW-457/458/459 静态PARTIAL，58项新测＋22前置脚本、根额外seed29同源选择/过期键拒绝/七数组恢复；宽深真源、旧R3/GPU/生产WAIT |

| [LOCAL-EDIT-COMMAND-1](LOCAL-EDIT-COMMAND-1/GUIDE.md) | SEMANTIC-SOURCE 2f3891cb 或 c24d267累计二选一 | 4e423b2db17ef83df09dbc643a1fa841e654099d | VW-461/463静态PARTIAL，60项＋A1 58项＋22回归脚本根验，额外seed31两楼真实旧重放不覆盖新色/七数组恢复；完整历史/GPU/生产WAIT |

| [EDITABILITY-ABA-1](EDITABILITY-ABA-1/GUIDE.md) | LOCAL-EDIT-COMMAND 4e423b2d | 29e35e7258e3f2b3fe878f2bdddf49dfe2ee3078 | VW-464限定静态PARTIAL，46+60+58项、22前置脚本根验，额外seed37双LOD真独立A/B/A、A2七缓冲恢复；宽深高度/跨进程/旧425/GPU/生产WAIT |

| [APPEARANCE-HISTORY-1](APPEARANCE-HISTORY-1/GUIDE.md) | EDITABILITY-ABA 29e35e72 | 0799b8bc7948c305b430c7e15830f8384c49e511 | VW-561/562 静态PARTIAL，55项根复验，seed41/43每组48顶点、七数组撤销重做一致；2–32件同楼原子组、64组；旧425/GPU/生产WAIT |

| [VARIANT-ROLE-1](VARIANT-ROLE-1/GUIDE.md) | APPEARANCE-HISTORY 0799b8bc | 5eeaca2346a91b9d3747977cb64c4f1995ef6d3c | 566 静态PARTIAL，47项根验及seed47/53实际72/48顶点、七数组撤销重做一致；角色配色真实当前源、整楼超限WAIT，GPU/生产未验 |

| [INSTANCE-APPEARANCE-1](INSTANCE-APPEARANCE-1/GUIDE.md) | VARIANT-ROLE 5eeaca23 | 1c5cb7d9acb1dc7d21d66915d8c6ef119fec450f | 568 静态PARTIAL，51项根验、seed59/61两真实视图改色/七数组/释放隔离；独立快照共享0B，真实共享/GPU/生产WAIT |

| [LAYOUT-EDIT-1](LAYOUT-EDIT-1/GUIDE.md) | INSTANCE-APPEARANCE 1c5cb7d9 | e0772e7d32e22e784743c3cb3f2dce0249c51dbf | 576/577 PLAN_ONLY，78项根验、seed67/71实际开间位置、取消锁定正反与七数组不动；当前规划提交，生成器写回/GPU/生产WAIT |

| [ORNAMENT-PLAN-1](ORNAMENT-PLAN-1/GUIDE.md) | LAYOUT-EDIT e0772e7d | a5fce9734d0dcbfbe28141cf295e5a861d74c38d | 578/579/581 PLAN_ONLY，107项根验、seed73/79真实招牌/饰框、7项CPU线层和释放，双楼七缓冲不动；写回/580/GPU/生产WAIT |

| [SEAM-PLAN-1](SEAM-PLAN-1/GUIDE.md) | ORNAMENT-PLAN a5fce973 | b636c68dfae332e889c43d84bde83a1f0163923c | VW-580 PLAN_ONLY，61项根验，seed83/89两真实楼体零残差/拒绝异深/22释放，双楼七缓冲不动；拓扑/写回/GPU/生产WAIT |

各包内 SHA256SUMS 为本归档实际文件的校验清单；文档提供真实复跑、边界、原结论与回退步骤。原始内部日志不公开。所有文件仅为虚构游戏通用建筑显示/编辑用途。

## 冷启动快速说明（2026-12-28 00:41）
建议 Node 24、Python 3.12、Git，先检查实际版本及每包 GUIDE。三个旧包命名不同：EDIT-INPUT-1 与 EYE-SOURCE-2 使用包名前缀的 guide/patch/rollback，WALL-OPENING-1 使用 WALL-OPENING-1.patch / WALL-OPENING-1.reverse.patch 与 GUIDE.md；不要猜统一名字或改旧文件引用。STYLE-SOURCE-1 示例使用仓内 research/vw_art_v2/example.mjs 相对路径，按 GUIDE 从配好基线的独立工作区运行。EDITOR-GESTURE-1 是累计包，包含旧依赖；禁止重复叠加 closure/659/EDIT-INPUT 或 WALL-OPENING 的重叠前置。艺术四包仅代码合接成功，索引文档冲突须显式处理，这不是跨工具共同调用通过。
冷启动提交方Node18/Python3.11为三包WAIT；根按指定支持环境复验 WALL-OPENING-1（8/8 profile opening +16/16回归），FREE-BUILD-CLOSURE-1（28/28），EYE-SOURCE-2（两栋A1/B/A2共六次真实读取）；均独立回到精确基线。见 [冷启动报告根复验](https://github.com/handlast/agent-briefs/blob/main/batches/cold-start-and-batch-a-review-20261228-0041.md)。仅有限静态域，不代表全栈实际组合或生产通过。无真实硬件/屏幕则仍标WAIT。
