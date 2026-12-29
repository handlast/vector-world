# H9 与 H1–H3 独立验收：有限几何前置，部分返修
两真实回件（认证发送地址与用户授权对应）：B23 UTC15:46:26.101Z BotmailMessage_f46783df84e48191ae64690137228320；B24 UTC15:48:01.597Z BotmailMessage_6aa45f4791648191af25f348fb625c4b。10/10文件字节与8 patch SHA256匹配，精确共同基线754fd43538a82a850921c900cc053cf67258cbfd，B23 b0ca6398dc53930b39cb967d1e9b7e572586f1d6 与B24 e85f4dca9ed6de52b630c54c0049c48b5aa90c10 独立应用→逆→再正均精确。根Node24各575/575，含实际原501和74新项，不用对端259替代全量。
## H9：墙转角几何 LIMITED_PREP；真实材质/身份 REVISE
根真实 planGesture → bakeCreativeParts 对两段1m×2.4×.2m tile/runningBond真实60子件，外侧三射线0→独立12三角真实接头后均2命中，外部负对照仍0。说明转角实体填补核心可复用，但独立额外BufferGeometry只含position/normal，实际city消费还需aCol/aUv/aSem、身份/拾取/预算同源，不是实际玩家接角。实际角色tile，material spans的preserveMortarPhase=false（只认brick/stone）；真实同样墙段换颜色仍compatible；平移(4,8)接角key随坐标改变。长度相位与子件稳定ID须真实消费；不能把单独接头mesh当向量源或擦盖原砖缝。root-h9-probe.mjs/json记录。
## H1：为方形横截面有限实几何前置，未接真实编译
真实32三角竖向轮廓切角，可保外包络；零切角实际16三角而报告plainBox12，四额外三角应明确或保原几何直通，预算从实值。该模块只提供position/normal；原材质编译有6属性，不能直接覆盖消费者。保源/碰撞/拾取/uv/sem/真实子件及倾斜和局部面。在水平XZ切角，非任意3D多面倒角。
## H2/H3：REVISE（真实反例）
真实20子砖源 corner/board，首件 corner/board/derived/panel/r0c0/whole，已有stableSubpartSeed=0.2844929670682177；新重复函数返回2080708785，身份种子不是同合同；三个seed几何扰动描述不同但实际用相同.005 bevel，顶点SHA完全同（5148981b...），未消费offset且实际材质属性未改。应复用原种子函数，派生受限通道，不能改旧种子；真实顶点差异、露边且不越母件和实际间隙。
根用两个真实.24×.06×.12实体砖相邻同朝向，yaw0 AABB识别+X/-X接合，yaw .47真实同一接合关系却两砖matingFaces均空；不能以世界AABB面近似替代真实局部接合。须同宿主真实局部面/OBB窄相、真实ray与正交/斜向测试，保洞口和故意缝隙。此不是已测所有角或阴影；真实GPU/视觉/玩家入口均WAIT。
B23/B24为H9与H1–H3（仅4/15关卡回件、8 patch），其余11关卡未见回件。实际游戏基线仍754fd...；保持main c24d267。不盲封装、不直接提升到可玩，H9填角及H1有限只是可用前置，先修真实消费者合同再考虑Astra。