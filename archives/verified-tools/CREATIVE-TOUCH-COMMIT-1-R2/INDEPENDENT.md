# CREATIVE-TOUCH-COMMIT-1 R2 独立限定通过
LIMITED_PREVIEW_PASS；只限真实普通创作界面五个离散按钮，不修改产品 main。
R1 6a241a44098229e0b546a842241acb8c036bd89b → R2 d33cdacae8309b52054dc778c1ea2c7d741a9c29。原R1文件51/51未变，R2原件48/48。根独立R1与SOUND两条对象树，正反再正、两次回退及四次候选重包逐字节一致。R2 HTML 1500463B SHA256 d4efe0f8acb9010cab7601bdc980fc8c62fdb4be514621c63b0a6ded1c98a7db。
R1→R2 forward 1699B SHA05de9a4c027766d097e96eb37341033bc85e0ec256f305b0dffd34f9b232853d; reverse 1699B SHAd9a66e44b684f38c7bc0ae1456d103a7648bd974264dceeb8f566a229b50149a。SOUND→R2 7982B SHA8b650ec1380a951945b7f3e197af94c99c8eb13626c5678750e3419643fe6d00，反向7986B SHAab16eeff9e69e305dd8f8aa3d1afee09f3274b2418516f2c14496ea367a15437。
- 根112/112回归（63/15/26/3/5）；独立两视口62个实际操作：每视口6正常取消/8相机组/17代表反例；2组长按Enter只切一次，8边缘取消保虚影，12合法取消不写历史/发音。另原R1 430×900/360×740历史8边缘误建都保持7件/原预览/audio0；无异常/GL/外联。根原始脚本可复跑；root-cases-compact.json仅是精选事件和状态摘要。
- Sol真实393×852模拟触点确认R1取消误清、R2同触点保真；R1 Enter false→true→false→true、R2 false→true→true→true。重复keydown后二次preventDefault；独立鼠标/Space/Enter/触摸可合法操作。按住Space期间新虚影不会误取消、真红非法虚影滑出保持，正常取消红虚影和相机模式退出无新记录/音、实际重建1次声和动效。Sol清洁414×896真实同触点预览和结果像素、六缓冲、城市几何、源/相机等精确，正常分别各1振荡器与16活动帧。
- 原方11合法建造、24反例、5材质实际声音/非零PCM、几何与像素A1/B/A2通过。原生手机/GPU、实际辅助设备与扬声器听感仍WAIT。只修新增2项实际入口，并无新增相机功能、材质/几何/生产改动。
- 公共纯文本归档不含完整HTML、PNG或私有路径；原件全SHA已验。可从精确R1或SOUND工作树执行 replay/rebuild.sh 重建。完整复跑：CHROME=/path/to/chromium bash replay/run.sh /path/to/r1-checkout。Sol脚本用 TOUCH_R2_INPUTS=/path/to/input-parent CHROME=/path/to/chromium python sol/browser.py（同parity.py/mouse.py）；该目录需包含out/Vector-World-Corner.html原R1及out-r2/Vector-World-Corner.html候选。
