# 已独立验收的工具归档

这是可复用候选交付目录，**不是生产主线或已合入的功能**。每包正向与逆向补丁均从相应固定基线单独使用；不要将归档分支直接当作已应用候选，也不要未经联合验收盲目叠加两个包。历史报告保留交付时状态；2026-12-27 所有者明确要求入仓归档，因此另行将这些经过审查的纯文本交付放入独立分支。

| 工具 | 固定基线 | 候选树 | 验收与适用范围 |
|---|---|---|---|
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

各包内 SHA256SUMS 为本归档实际文件的校验清单；文档提供真实复跑、边界、原结论与回退步骤。原始内部日志不公开。所有文件仅为虚构游戏通用建筑显示/编辑用途。
