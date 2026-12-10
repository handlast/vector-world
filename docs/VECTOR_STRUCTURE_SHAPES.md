# 向量建筑构件：实心格、空格与连接面

`engine/vector_structure_shapes.py` 在加载时产生有序的实际占用格坐标。一根梁是一个构件，不是一整个建筑的刚体。**材质由场景另选**，同一个形状可以是钢、玻璃或混凝土。换材质不改变孔洞和几何；连接强度、质量和碎块运动由上层系统决定。

| 形状 ID | 局部轮廓（Y 向上） | 适用位置 |
|---|---|---|
| `beam` | 指定三维尺寸的长条 | 过梁、檩条、柱 |
| `panel` | 指定三维尺寸的板 | 楼板、外墙板、窗扇 |
| `angle` | XY 平面的 L 形，两腿厚度为 `wall`，沿 Z 延伸 | 阳角、角钢、折边 |
| `brace` | 从左下到右上，逐格走台阶且始终共面相接，沿 Z 延伸 | 斜撑、桁架腹杆 |
| `wedge` | 上缘逐级升高，下方占实 | 坡边、屋檐、三角支座 |
| `frame` | 中间贯穿 Z 的框；`door=True` 时去掉底槛 | 门框、窗框、开口隔断 |

例如，使用同一份格坐标创建钢制门框和混凝土过梁，检测两个构件有几格实际接触。装配时不要另外加一块填满整面墙的大碰撞盒。

```python
from bonded_structure import Member
from vector_structure_shapes import compile_shape

door = compile_shape("frame", (6, 8, 1), door=True)
lintel = compile_shape("beam", (6, 1, 1), origin=(0, 8, 0))
assert len(door.contact_faces(lintel)) == 6
members = (Member("entry", "steel", door.cells, anchored=True),
           Member("lintel", "concrete", lintel.cells))
```

**坐标约定：**尺寸顺序 X、Y、Z；整数坐标是格子的中心索引。`origin` 始终是构件旋转后最小的占用格坐标；`mirror` 在局部轴先镜像，`turns` 再按 X、Y、Z 顺序执行右手 90° 旋转。`cell_bounds` 返回左闭右开的整格包围盒，**只能粗筛**。`boundary_faces` 包括孔洞内侧；`contact_faces` 只计两件之间真正共享的面，边碰边或顶点碰顶点不算，重叠格报错。

**比例约定：**目录本身按格，不冒充米。示例按每格 0.30 m 标定，上述门框的净开口为 4 格宽、7 格高，即 1.20 × 2.10 m，可以容纳名义身高 1.80 m 的角色。换到既有地图，场景须明确每格多少引擎单位；把这个同一比例用于绘制、碰撞和落定，不把米数硬当引擎坐标。`physical_bounds(cell_size, zero_center=...)` 给出同一标定下真实格面的外包围尺寸，不代表洞中也有实体。

**精度边界：**当前 VEC1 流是统一尺度的立方采样，所以斜撑和楔块是真实共面的台阶，不是光滑斜面；门窗孔贯通，模型与碰撞不会为美术封口。想要亚格薄玻璃、平滑可走的斜坡或不规则曲面，需同时扩充渲染协议与物理几何，而不是只换 Three.js 网格。
