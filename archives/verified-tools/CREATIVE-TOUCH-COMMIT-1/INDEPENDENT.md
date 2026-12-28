# 独立验收：限定四按钮防误放
STATUS: LIMITED_PREVIEW_PASS。产品main不变，NEON ABC / STYLE / FACADE 不混入。
- 精确SOUND基线 e9d931ef2ff372e4e31962b8e93dd3af870d41ff → 候选 6a241a44098229e0b546a842241acb8c036bd89b。独立根从原对象打包、正向/反向/正向应用，树和HTML逐字节复现，原件51/51校验。候选 HTML 1500275 B SHA256 9e9c912a2752cb223491b2d21dd184d9d8f59f5d27afeb421df15a430e505e00。
- forward 7727 B SHA256 14032e7fa4149e0baffa3f29d865c4c544d94c4186a3bbb0910f9ca478fddc79; reverse 7731 B SHA256 45efc6b417ad06d62b76668d9dd0567887590f0841f39f1e60f1358f153d2c7c.
- 根独立112/112回归（63+15+26+3+5）。实际430×900/360×740 Chromium158 software WebGL2复跑8个按钮边缘，候选8/8均保持7件7修订7历史/有效虚影/audio0，旧8误放；根另8场中2合法真实触控各+1件/1音，长拖/显式cancel/外起内收6场0新增。外起点事件实际分发曾为SUMMARY，非证明任意canvas拖。
- Sol额外414×896真实触鼠键盘验证：滑出不误放，短滑出回来正例一次提交/一次音/中间动画，长拖浏览器cancel不提交，多指、切材、鼠标外起内收皆0。正常同源+六缓冲、相机、像素精确一致。旧及新都仍有两个缺口：取消放置按钮外2px释放误清虚影；按住Enter重复切换相机。仅限本批明确四按钮，不称全局防误触。
- 原交付51条校验已验；此公开纯文本归档保留补丁、可重包脚本和独立精选证据，SHA256SUMS为本归档本身。完整HTML可由相同基树及replay/rebuild.sh重现；未把视频、截图或私有运行路径入仓。
- 自备Node24、Python3.12+Playwright+Pillow、Chromium软件WebGL2。执行 `CHROME=/path/to/chromium bash replay/run.sh /path/to/sound-checkout`。Sol独验用 `TOUCH_RUN=/path/to/run CHROME=/path/to/chromium python sol/browser.py`，parity.py、adjacent.py同样。对应运行目录须含baseline.html、out/Vector-World-Corner.html。真实原生手机、GPU、真实扬声器听感及产品main未验。
