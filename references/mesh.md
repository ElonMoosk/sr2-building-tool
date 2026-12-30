# OBJ 转 Craft 与面板减件

适用于三角化的几何模型。独立实现，不需要运行或分发 Mod 代码。原版 [Mesh2Craft](https://www.simplerockets.com/Mods/View/93780/Mesh2Craft) 可用于在游戏中继续导入减面后的 OBJ。

## P1 · 按总零件数减件

```powershell
python sr2.py mesh hull.obj --template core.xml --max-parts 12000 --material 0 --thickness 0.012 -o light.xml
python sr2.py audit light.xml
```

把需要原样保留的功能件、程序、灯光和手工细节放在单独的模板里。例子中的 core.xml 是用户准备的存档。若把整艘旧船直接作为模板，所有旧件都会占用预算。不要先按零件类别批量删除，先核对供电、指令舱、控制组、挂点与程序引用。对齐时先用 --scale 缩放，再用 --translate X Y Z 平移。--material 仅影响新面板，索引从零开始。

- --max-parts 与 --target 二选一。前者使用 NumPy，按总数限制 XML 输出。若输出 OBJ，仅限制 OBJ 的三角面数，原 Mod 可能另加手柄等零件。--target 仍为旧版的软目标。
- 优先检查可精确合并的三角形对。超出预算时按全局二次误差选择收缩边，保护折线、各分量的方向极值和长轮廓。默认锁定开放边界。用 --protect 对象名 锁定重点网格。每个分量至少保留原面数与 6 的较小值。保留条件可能导致输出少于上限或无法达标。
- 同一批边收缩不共享相邻面，检查局部拓扑、重复面和法线翻转。不会自动修复输入中的自交、内面或非流形。没有可靠解时停止且不输出超预算文件。总件数以回读 XML 为准，模板零件会逐一比对。
- 实测样例使用 45,362 个输入三角面、197 个连通分量、2,500 个预制件。得到 9,499 个面、9,483 个新面板，总计 11,983 件。样例的预制细节来自单独处理的模型，命令不会自动生成原文件中没有的喷口或设备。不同输入的压缩率不能据此保证。
- 验收应单独比较外壳中面和参考网格，固定相机、投影与采样分辨率，检查八方向投影交并比、可见面深度和局部误差。再检查完整载具的灯光、动作组和物理表现。

## 两条路径

在仓库根目录执行。减面使用可选的 fast-simplification，安装命令为 `python -m pip install -r requirements-mesh.txt`。使用 --max-parts 或只合并面板时可省略 --target 和可选依赖。

```powershell
python sr2.py mesh ship.obj --target 12000 -o ship-light.obj
python sr2.py mesh ship.obj --target 12000 --template base.xml --thickness 0.01 -o ship-light.xml
python sr2.py audit ship-light.xml
python sr2.py render ship-light.xml -o ship-light.png --fit global
```

- OBJ 路径把输出文件放到游戏的 UserData/Mesh2Craft/Models 后由 Mod 导入。三角面数是预计面板数，另有手柄等开销。
- XML 路径建议把仅含一个居中指令盘的完整存档副本作为 base.xml。模板必须有活动命令舱、连接表和刚体。保留模板原有结构，将新面板连接到命令舱所在刚体，采用命令舱第一种材质，禁用面板碰撞和阻力。每个面板直接接到命令舱，连接图可达不代表接缝贴合。输出另存为新文件，不覆盖游戏存档。
- 坐标原样保留，按需用 --scale 等比缩放。厚度沿中面两侧均分，单位为游戏坐标单位。模型应预先确定原点与轴向。材质分界用于阻止跨界合并，不转换贴图、UV、顶点色、法线、动画、功能部件或 MTL 文件。
- --target 为合并前的三角面软目标。按对象、组、材质和共享顶点的连通分量分别简化，保留小分量。默认锁定开放边界。--protect 对象名 可重复使用，保护指定 o 对象免于有损简化。--relax-border 允许移动边界，可能开缝。遇到 target_met=false 时明确报告实际数字。
- 直接生成 XML 时，同一分量内共边、绕序一致、能构成平行边梯形的两个三角形合为一个变截面件。其他三角形用一端收尖的机身件。重合但不同编号的顶点不会自动焊接。
- 仅在导入阶段减件，不自动重写已有的 Mod 存档。原始 OBJ、模板及结果应分别保留。先看八个方向的轮廓和局部接缝，再在游戏中检查载入、质量与性能。简化可能丢失凹槽或小特征，模板内物理缓存不代表最终游戏计算值。
