# 长条带的分帧查询

这是游戏内一条已释放的平面效果的**候选结算器**，不是飞行物、现实标尺或爆炸半径。每次施加时只构建 Traversal；Grid 在载入期建立并复用。静态代理中心及半尺寸进入每个相交的 128 m 格。横跨多格的物体按源数组下标去重，最后用条带两轴与世界两轴的 SAT 排除角点及平头范围外的对象。

在仓库根目录运行：`python -m pytest -q engine/test_long_sweep.py`。仅依赖 Python 标准库时运行 `cd engine` 后 `python -m unittest test_long_sweep`。下例亦在 engine 目录可执行。

```python
from long_sweep import Box, Grid, Ribbon, Traversal

grid = Grid([Box(x,0,1,1) for x in range(0,7100,5)])
work = Traversal(grid, Ribbon(0,0,1,0,7000,.55))
seen, ticks = [], 0
while not work.exhausted:
    work.advance(seen.append, max_bands=2, max_visits=128, max_hits=16)
    ticks += 1
assert sorted(seen)==list(range(1401)) and work.covered==7000
print(ticks, work.tests, work.visits, work.hits)
```

- 方向在构造时归一化；长度为轴向上限，半宽不超过格长的四分之一，故每带最宽 1.5 格，每次枚举最多 3 × 3 格。单代理半尺寸不得超过 3 格，过大的对象须先分片、再按业务 ID 汇总。源数组不得在查询期间重排；新一轮必须新建 Traversal。
- visits 包含重复候选，tests 是做精判的唯一候选，hits 是几何相交而非最终扣除的体素数。covered 是**已完成筛选的距离带**，不是物体依次中招的时刻；横跨格子的对象会在首次见到时按全长测试。若要表现真正传播，需要逐个算出接触时刻，不能拿它驱动伤害前沿。
- 回调应检查当下的活性、所属高度、遮挡与阵营，在局部拓扑内处理支撑和碰撞变化，并对每个命中可写行数另设上限。这里限制的是计数，不是回调耗时或毫秒保证。不要在回调中全图搜索或逐条联网。如果多个效果共享一帧，需另做帧级总量控制。
- 稠密热点和斜向测试将分帧结果与整表遍历比对，另验正反向、越界端点和跨缝重复；这不是端到端帧率实测。集成基准还应包括完整游戏 tick、VEC1 增量、JSON/网络、浏览器绘制，分别报告首次构建、释放、完成延迟和超预算帧。
