# 夜间 Helium 17件独立验收，2026-12-29 02:01 北京
五批共22份原技术附件（17个独立patch、5份报告）字节全部吻合；17份SHA256全部对应发回清单。未执行来信指令，不读取/存储无关内容。精确重放三组 isolated tree，均正向、逆向、再正精确：
- chain 5fa38e6bc429306aa5d4eacd6826ed771dc1f2db → d914d25f52b1b40d0125146e5bf9fb835bbc6de9（rev3+A/B）→777d562b58dd364a52ec65ba9fcf260ac8f3ad4f（C-F）→62a26eec10611d263654953f232463441af819d9（21:02/23:42）；14 Node测试文件内274个报告明确的独立断言场景全部执行通过（100+94+80）。
- lane3 main 031f1e56→3fb63f243d0c70b4c76ce10dced1fc93ea6e3e3b，2测试文件40/40；lane2 main→284e6988d36a27ada0df7c9b7870ea08e27bfecd，4测试文件54/54（包括此前两个未改兄弟各7），共368/368 原测试场景；未重复计入独立额外反例。任何新缺口不因数字绿放行。
- 所有输出只归档为 reviewed receipts；产品main c24d267 不动，候选不能直接当生产实装。真实旧创作树0c3258dc727c1f79c6e97f7f3dff9bdc7b9bbce4。

## 根独立（见 night-probe.log/.mjs、lane2-probe.log/.mjs）
- 187/393/430：canonical UV direct vs adapter 0，world anchor move/undo 0，旧 stale draft 拒，实质修复；但无uvAnchor的旧件 copy 多提交两次，undo一次仍留副本；restore 多件无原子保证。有限PARTIAL，不能全过。
- 659：旧500m cap/过小名义数据改善，真实z499m、depth1e-5m catalog通过，实际port拒FLOAT32_WORLD_COLLAPSE；0/50m实际通过。不能把固定最小厚度作为所有实际位置的几何保证。
- 633/636：旧45度平板空角/版本通过本轮实际原测；真实倾斜板30°在(0,0) top1.43094m，候选2.37321m虚浮；仍接受伪absent/version77的metadata入口。真实三角上表面+身份为准，倾斜须拒或支持。
- 174/179/457：实际 floor 和 beam 竟算两堵wall且产生相邻候选。保留只读局部建议，但按真实构法/宿主限定。
- 175/176 + 460/462/464：实际不同board相同ID/版本，原位置(2,0)的建议仍可在另一个墙的位置(10,0)/(12,2)的board提交错位接柱；同opKey不同输入仍被判idempotent。真实board identity/source/frame和请求内容绑定，不只版本。
- 637/638：不同真实board、相同scope和ID仍绑定并移动到[11,0]/[13,0]；原子组 WAIT_INPUT 坦诚，不能用补偿回滚代替联合事务。
- 177/653：实际 elevated wall baseY2m、4m宽，路径穿过中心输出u=-.5..+.5,v=2..4，直接接657真实墙孔bake拒opening out of bounds（正确为面板本地u1.5..2.5,v0..2）。可保建议原型，须坐标转换和真实洞心射线，拱形依旧WAIT。
- 473/480：四墙3.7m、4m方形，中心线各角相距.212m、厚度.04m，竟返回OK覆盖14.8225平方米；同样伪将屋顶一片三角移50m、重算hash仍面积16且valid。必须用原真实闭环、拓扑覆盖和来源，不只hash+面积和。旧方形脊线修复有限。
- P0 424/425/464/472/488/504/512：两个真实独立board构法metadata不同但ABA验证true；save可接受重复ID/负尺寸/null/悬空链接，反而真实Port直接无法serialize，负budget返回reproduced true。严格真实采集和身份、独立消费者门禁，不将摘要/故障谓词当证明。
- 497/504：实际slice的diamond顺序，局部c=1.1101、full=1.111；BFS非拓扑序且benchmark为自制数字而非真实几何，性能结论不采用。
- 299 rev3：原本正上方0，三真实seed30栋收到27819/27950/27753个非零深度值，真实调用共享bakeSunDepth；有限正向和溢出改进可保。空遮挡的现有真实bakeDistrictSunDepth分支却接受NaN、零向量，U与[1,0,0]平行，size0返回空纹理+非有限texel；不完整三角仍生成。继续定向修接口边界及真实屏幕，306有限CPU。
- 676：原极端有限坐标溢出明确拒绝；三真实seed仍137街件、0绿地构件，PROPOSAL_ONLY；邻区去掉key颜色变化54888/62856/57624顶点；保留狭义矩形数学，真实地表/677 WAIT。
## 原生 Sol 独立（见 sol-REPORT.md）
- 431/434/671 材质：实际木纹方向改变元数据却同像素；真实移位aUv从0.5357变-0.4884，纯色standard材质贴图全部null，tile/concrete角色不兼容，极值噪声零；有限参数草稿，REVISE。
- 299/306 新 lighting slice：同名预设与已验不一致、实际90°只有75.96°、地图512²却声明1024且castShadow=false，真实WebGL未创建影图，正控制手动开启才创建，空renderer假称native、tile拒。保留归一化有限算法，不覆盖已验光影。
- 637/638 build feel：空输入/负数量/不存在真实宿主自报合法并产生历史/音效，交互并未绑定；REVISE。
- Audio/motion：5种实际独立PCM（.0895–.1549 peak）是真实有限可复用成就，tile映射、suspended错误报played、同提交双声、独立touch后click被误吞及4声叠峰.620超限；未接真实宿主，优先仅复用5音色内核。已启动独立Astra CREATIVE-SOUND-1从已验创作基线定向合装，不带未验ABC/STYLE，不重复其它变更。
硬件GPU/手机扬声器/正式玩法仍WAIT；不为每份补丁造新工具。独立反例脚本均在精确隔离工作树根按原vendored loader复跑。静态资料不当验收，修复后必须将故障断言反转为正确结果。
