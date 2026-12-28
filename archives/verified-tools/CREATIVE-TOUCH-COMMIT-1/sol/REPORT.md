# CREATIVE-TOUCH-COMMIT-1 · Sol 独立实际交互验收

基树 e9d931ef2ff372e4e31962b8e93dd3af870d41ff，候选树 6a241a44098229e0b546a842241acb8c036bd89b。独立实际HTML SHA256 9e9c912a2752cb223491b2d21dd184d9d8f59f5d27afeb421df15a430e505e00。只读，不改源、不推远端。Chromium158 software WebGL2，414×896 CSS DPR .5 模拟触屏，真实 CDP touch、Playwright 鼠标/键盘，读现有 ledger、真实渲染与 WebAudio oscillator start。没有合成事件提交或直接调用建造函数。

## PASS 限四个离散确认按钮的当前普通创作入口

- 实际确认按钮左边缘：内1 px按下外4 px松开，旧SOUND从revision7变8，交付多一件、一步历史、1次真实振荡器与17帧左右生长。候选同样真实捕获/外释放，浏览器随后还生成可信touch click，仍保持revision7/7件/原历史头/有效虚影/0音/0动效。候选同样鼠标边缘滑出也无效，浏览器可信mouse click不会补交。
- 触摸拖向相邻取消按钮，浏览器实际触发pointercancel，候选无建造、无附带取消，原有效预览保留。100px长拖再返回，浏览器已取消序列，所以仍0。短滑出5px再返回同一按钮并松开，无浏览器取消时正例成功，从7→8，1次真实音效、9个出现动画帧；允许同一有效源短距离返回。
- 浏览器显式pointercancel：不提交，保留有效预览。按住确认通过可信键盘进入另材质（金属）改变预览，再松开确认，原交易不提交，revision9、7件、原history头不变。鼠标从外DIV起始到确认内松开不提交。第一指按住确认、第二真实触点在画布上开始，两个真实pointerId结束，不提交；紧接新独立确认成功1次、1音、17帧左右。所有负例无新增board修订、件数、历史深、historyHead、audioPlays/真实start/活跃动效帧，正例真源等于实际预览，manual.geometry===baked.geometry。
- 另一对独立清洁原版/候选相同实际触屏正例。原版与候选完整预览、相机、手建六属性、城市各块几何、源记录、选中件、修订和历史深精确一致；每次只新增一次真实建造和一次实际 running AudioContext oscillator start。预览RGBA bfbd00195760a91fcdd780a61d0d15b326f3a0a90c8675efefa87cc92d8665d0，建成RGBA 004a676430fad7267d532aac63c5ffec9f021783d094b4080c1968f5bbb0ea9f，均逐像素一致。音频实际 start 次数证明触发，不等同硬件扬声器可听；PCM另有交付方完整实测，根同时复验。
- 此独立矩阵各页面无GL错误/页面异常/外联。桌面真实鼠标按钮及模拟触屏输入均有证据，非真机 Android。

## 两个仍有意义的 UX 旧缺口，不是本轮新回归

1. 未纳入四按钮门禁的「取消放置」：内2px按下、外2px松开，可信 pointerup 实际落在按钮外、浏览器随后合成可信touch click。旧SOUND和候选都清除有效虚影（visible true→false, valid true→null），无任何板修订/音效。这是玩家轻微滑出时误取消，建议将相邻取消按钮纳入同一门禁，仍保持输入合法时取消不写历史。不能把确认修复描述成所有按钮都防误触。
2. 「转视角」真实键盘 Enter 按住重复keydown（repeat=true），旧SOUND和候选都反复翻转相机模式 false→true→false→true；三个可信键盘click detail0且pointerType空。无新建造。建议该离散切换屏蔽键盘重复事件，但仍允许新的独立Enter/Space或辅助技术激活。非新回归，不是四按钮触点修复的阻塞。

范围限定：按钮防误触/真实提交一次通过；未承诺所有控制、真机触摸浏览器、GPU、听感、线上生产或其它玩法。旧缺口可独立小补丁，不必推翻已验证的修复。

## 证据

运行 python -u sol/browser.py → browser.log，原误触、候选多类正确拒绝/短离开返回/正常成功。 
运行 python -u sol/parity.py → parity.log，清洁原版/候选实际触点正例与精确源/像素对照。
运行 python -u sol/adjacent.py → adjacent.log，原版和候选共同剩余的按钮/键盘反例。
browser-initial-large-drag.log 为最初本方错将浏览器pointercancel后100px长拖返回设为必成功，真实事件证明已取消。独立 harness 修正为长拖取消、短拖返回正例，保留日志，不误报产品失败。
