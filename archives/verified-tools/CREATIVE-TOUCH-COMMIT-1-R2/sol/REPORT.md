# CREATIVE-TOUCH-COMMIT-1 R2 · Sol 独立增量验收

R1 6a241a44098229e0b546a842241acb8c036bd89b，R2 d33cdacae8309b52054dc778c1ea2c7d741a9c29；R2独立HTML SHA256 d4efe0f8acb9010cab7601bdc980fc8c62fdb4be514621c63b0a6ded1c98a7db。只读原文件，未改产品/远端。真实Chromium158 SwiftShader软件WebGL2，393×852及414×896 CSS/DPR.5模拟触点，CDP真实touch、Playwright真实鼠标与键盘，无直接调用提交。无外联、页面错误、GL错误。

## PASS：两个既有实际反例闭合

- R1取消按钮上沿内2px起、外2px松，真实捕获后的pointerup命中按钮外，随后浏览器生成可信touch click，虚影从有效且可见变为无且不可见。R2同操作虽生成同类可信click，仍保留完整有效虚影，revision7、7件、历史头、0声音/真实振荡器启动/0活跃生长帧不变。实际鼠标边沿溢出也不误取消：R1原本native click落DIV，R2新pointercapture把后续click交还取消按钮，但已被门禁拒绝；无回归。
- 真实长按Enter（1次非repeat＋2次repeat）聚焦“转视角”：R1 false→true→false→true，有3个可信click；R2 false→true→true→true，仅首次产生click，后2次真实keydown判为defaultPrevented=true。这是实现上确切阻止键盘自动重复，不是延时去抖。随后真实释放再按Enter、独立touch、独立mouse各自仍正常切换。

## 独立新增普通用例：未发现回归

- 按住取消按钮Space，保持焦点，用真实鼠标移入画布并实际改变有效预览的源；释放Space未生成误取消click，新虚影完整保留。正常独立Space仍可取消（R1、R2均通过），不写记录、不发音、不启动生长动画。
- 真正红色无效虚影（实际画布点260,247、确认按钮disabled）：取消边缘内2px、外2px抬仍保留同一红色虚影；正常touch取消可清除红色虚影并退出，无新增记录/音/动效。相机模式下确认disabled，正常mouse取消可彻底退出相机及建造状态，同样0新历史/声音/动画。
- 上述多次操作及输入后实际重新选墙板/确认，revision7→8、7→8件、历史深+1、真实running WebAudio oscillator start +1、出现动画7帧，实际提交源等于原预览，权威几何引用一致。
- 清洁两页面R1/R2另一次相同真实触点建造比对：预览源、初始板件、六组手建属性、城市几何、相机/选中/版本/历史完全一致；预览RGBA bfbd00195760a91fcdd780a61d0d15b326f3a0a90c8675efefa87cc92d8665d0，完成RGBA 004a676430fad7267d532aac63c5ffec9f021783d094b4080c1968f5bbb0ea9f，两个版本均逐位一致。两者均只新增一件/一步历史/一次真实音效启动，各16个生长活动帧。

建议限定普通离线创作预览的5个离散按钮通过；不扩大为全部UI/全部浏览器/实体手机。未验证真实辅助工具、硬件GPU、扬声器听感/延迟、生产及其他玩法。测试记录仅证明实际WebAudio启动数量而非硬件听感。

## 证据
python -u sol/browser.py → browser.log（两个旧反例＋跨状态Space、新红预览、相机模式取消和合法重新建造）
python -u sol/parity.py → parity.log（原与候选清洁合法操作＋几何/像素精确对照）
python -u sol/mouse.py → mouse.log（原与候选实际鼠标边沿取消、正常Space取消）
PNG为实际画布直出，不作新美术或产品发布。
