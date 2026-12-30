# OBJ 转 Craft 与面板减件

适用于三角化的几何模型。独立实现，不需要运行或分发 Mod 代码。原版 [Mesh2Craft](https://www.simplerockets.com/Mods/View/93780/Mesh2Craft) 可用于在游戏中继续导入减面后的 OBJ。

## 两条路径

在仓库根目录执行。减面使用可选的 fast-simplification，安装命令为 `python -m pip install -r requirements-mesh.txt`。只合并面板时可省略 --target 和可选依赖。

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
