# DISPLAY-RESOURCE-1 独立根验（北京时间02:07）

**PARTIAL，静态展示资源管理工具。** 582/565资源共用/换代及归还可用，606正常及已测试同步替换路径可用，585仅未核验离线数值/WAIT，真实GPU未验。固定 c24d267347167d932f0bc8b84139ff7ddfd53852/tree031f1e56c44b5c59385326641c1f3e8a7841e388，前置PREVIEW 84424abe0a1a79d41cc5a0cb53055e58fe87f0ad，候选5bb9fa940834264d341befb75a952fcafba3a29e。根新副本正向、PREVIEW相对逆向、增量正向、累计逆向，再前置与增量双向实装，每个tree精确，恢复干净。根原交付35项清单全部核对。

根实际跑9正13反＋7正8反（37项）、四原套件候选版各8正12反、前置PREVIEW 30正30反、60552/52、HOST9正34反。开发方另城市16/16、实际每seed20次真实生成并最终20真实dispose；本增量未改城市源码。根复跑每seed真实几何、材质、纹理提前释放0、最终1，影格shadow 128→256实际替换不是假去重；失去/伪造的渲染器及非法代次仅WAIT或拒，真实计数不存在。585旧CAPTURED预期失效，更新为明确 UNVERIFIED，不拿伪上下文充当原生设备。

额外根真实3seed 11/17/23：一个读者退出、第二读者退出后另一个注册表仍保有同几何，直到其释放才得到1次真实事件；关闭后仍可由现有读者读取当前几何，最终材质/纹理各释放1次。过期/重复读者拒绝，实际预览替换成功。**新的真实限制**：606关闭时若旧group的removed监听器在对象已移除后抛异常，当前dispose直接抛错且getCity仍返回旧city（scene已无该group，根实际1/1）。此路径仍REVISE，不能宣称所有关闭故障可原子恢复；再次调用前先去除异常监听器。正常关闭及发布中的scene.add/remove故障恢复通过，不以额外未验路径阻塞其受限使用。长寿命注册表历史引用未证明CPU堆回收，不将dispose事件等同显存回收。

复跑 GUIDE 及 `node --no-warnings --loader ./tools/vw138_three_loader.mjs "$O/probe.mjs"`。原候选脚本 research/preview/vw582_shared_ownership/test_vw582.mjs、vw606_config_publication/test_vw606.mjs、vw585_renderer_info/test_vw585.mjs、web/tw-buildings/research/vw-565/capacity_lifecycle.test.mjs；旧固定源 grammar pin 未修改，R3/VW425仍WAIT。没有实际GPU、屏幕或生产数据。禁止重复叠加四级前置；本包累计已有PREVIEW/HOST/605。
