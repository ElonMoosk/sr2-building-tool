# SimpleRockets 2 / Juno: New Origins 存档 XML 格式速查

本文所有结构均由真实存档逆向验证得出（Wasp 3.1、AT-AT Off-Road RL v1、
ISD Imperial Star Destroyer(1of20)、055NANCHANG 等 281 份存档）。

## 文件级约定

| 项 | 值 |
|---|---|
| 编码 | UTF-8 **带 BOM**（`utf-8-sig`） |
| 换行 | **CRLF**（`\r\n`），全文件统一 |
| XML 声明 | `<?xml version="1.0" encoding="utf-8"?>` |
| 缩进 | 2 空格（ElementTree `ET.indent(root, space="  ")`） |
| 版本 | `xmlVersion="15"` |

写入必须严格遵循以上约定，否则游戏可能拒绝加载。

## 顶层结构

```xml
<Craft name="..." parent="..." initialBoundsMin="x,y,z" initialBoundsMax="x,y,z"
       removeInvalidParts="true" price="..." xmlVersion="15"
       activeCommandPod="1560" localCenterOfMass="x,y,z">
  <Assembly>
    <Parts>        <!-- Part 列表 -->
    <Connections>  <!-- Connection 列表 -->
    <Collisions>   <!-- Collision 列表，可为空 -->
    <Bodies>       <!-- Body 列表（刚体划分） -->
  </Assembly>
  <DesignerSettings><Theme name="Custom" id="uuid"><Material .../></Theme></DesignerSettings>
  <Themes><Theme name="Custom" id="uuid"><Material .../></Theme></Themes>
  <Symmetry><Group mode="Mirror|Custom" rootPartId="7" attachPointId="0">
    <Slice angle="0" rootPartId="1052" parts="1052,1053,..."/>
  </Group></Symmetry>
</Craft>
```

* `DesignerSettings/Theme` = 设计器里看到的材质表；`Themes/Theme` = 实际生效的材质表。
  **改配色时两处都要维护**，否则设计器显示与游戏内实际不一致。
* `Material` 属性：`name` / `color`(十六进制 RGB) / `m`(金属度) / `s`(光滑度) / `d`(不透明度)。
* `Part@materials` 是 5 个逗号分隔的材质索引，指向材质表位置（0=Base Color, 1=Detail Color, 2=Light Metal …）。

## Part 结构

```xml
<Part id="528" partType="Fuselage1" position="x,y,z" rotation="x,y,z"
      name="Main Fuel Tank" commandPodId="530" materials="0,0,0,0,0"
      texture="Fuselage11" textureTiling="2,1" textureOffset="0,0"
      mirrored="true" symmetryId="uuid" rootPart="true">
  <Drag drag="..." area="..." />
  <AttachPoints>
    <AttachPoint id="0" position="..." rotation="..." scale="1"
                 positionOffset="0,0,0" rotationOffset="0,0,0"
                 enabled="false" ignoreSurfaces="false" allowRotation="false"
                 jointType="Fused" connectionType="Normal" crewTraversable="false"/>
  </AttachPoints>
  <Config centerOfMass="x,y,z" fuelLine="true" heatShieldScale="0"
          partScale="1,1,1" massScale="0.01" symmetryId="uuid"
          partCollisionHandling="Never" autoResize="..." ... />
  <Fuselage bottomScale="0.5935,0.7454367" topScale="0.5935,0.7692"
            offset="-3.3e-08,2.347226,-0.01711249"
            cornerRadiuses="0.7,0.7,0.35,0.35,0.4,0.4,0.45,0.45"
            deadWeightPercentage="0" deformations="0,0,0" depthCurve="0"
            flattenNormals="Both" volume="7.881577" volumeInner="7.751755"
            version="3" />
  <FuelTank fuelType="None" fuel="0" ... />
  <JointRotator baseMode="None" scale="1.4" consumptionMultiplier="1"
                soundVolume="0.5" speed="0.3" symmetryId="uuid" version="2" />
  <InputController input="1" invert="true" zeroOnDeactivate="true"
                   inputId="Rotator" symmetryId="uuid" />
  <FlightProgram powerConsumptionPerInstruction="0.01">
    <Program name="New Program">
      <Variables /><Instructions><Event .../><ActivateStage id="1" .../></Instructions>
      <Expressions />
    </Program>
  </FlightProgram>
  <CommandPod activationGroupNames="..." activationGroupStates="..."
              pidPitch="10,0,25" pidRoll="10,0,25" powerConsumption="60" ...>
    <Controls />
  </CommandPod>
</Part>
```

### Fuselage 几何语义（已验证）

* `bottomScale` / `topScale` = **截面半尺寸**，格式 `x半径,z半径`（两维，不是三维）。
  底截面在 `bottomScale`，顶截面在 `topScale`。
* `offset` = **底截面中心到顶截面中心位移向量的一半**（局部坐标）。
  也就是说两端截面中心分别为 `∓offset`。
* `Config@partScale` 作用于整体缩放：实测 `offset` 逐分量乘 `partScale`，
  截面半径按 `partScale.x`（x 半径）与 `partScale.z`（z 半径）缩放。
* `cornerRadiuses` 存在 = 截面是**带圆角矩形**（8 个数 = 4 角 × 2 项）；
  不存在 = 圆形截面。
* `depthCurve` 控制纵向曲率；`deformations` 为形变参数。

验证方法：`craftlib.fuselage_vertices()` 还原的世界包围盒与存档
`initialBoundsMin/Max` 的偏差在 0.25 以内（AT-AT 存档实测 0.245，纯 Fuselage 存档
ISD 偏差 0.224，来源是非 Fuselage 零件不计入该模型）。

### 零件类型与默认挂点数

`Fuselage1`/`CargoBay1`/`Gyroscope1`/`Block1` 6 个；`Cockpit1`/`JetEngine1` 4 个；
`Strut1`/`Wing1`/`NoseCone1`/`Fin1` 3 个；`Rotator1`/`HingeRotator1`/`Inlet1` 等 2 个；
`RocketEngine1`/`Light1`/`Eva`/`CommandChip1` 等 1 个。
完整表见 `scripts/attach_defaults.py`。

零件可以显式写 `<AttachPoints>`，也可以省略（用内置挂点）。**显式清单只覆盖部分挂点**，
因此校验连接引用的挂点时，可用集合 = 显式清单 ∪ 该 partType 的内置挂点。

### Rotator1 约定

* `AttachPoint id="0"` = 固定端，`id="1"` = 运动端。
  连接时 `attachPointsA="1"` 表示 A 侧用 1 号点。运动端挂载的是被驱动的零件。
* `JointRotator@scale` 与 `Config@partScale` / `massScale` 联动：
  常用隐藏转轴设置 Size=1000%、Mass Scale=0.001%、Part Scale=20%
  对应 `JointRotator scale="10"`、`Config massScale="0.00001" partScale="0.2,0.2,0.2"`。
  注意百分比与 XML 数值换算：**百分比 20% → partScale 0.2**，**Size 1000% → scale 10**。
* `InputController` 决定输入绑定与方向；`invert` / `invertOnMirror` 控制反转。
* 新增隐藏转轴默认用 **Glass Exterior** 材质，索引**必须从当前存档主题确认**，不可硬编码。

## Connection / Collision / Body

```xml
<Connection partA="781" partB="528" attachPointsA="1" attachPointsB="0"
            symmetryId="uuid" />
<Collision partA="555" partB="885" colliderNameA="RotatorCylinder" colliderNameB="Collider" />
<Body id="1" partIds="528,529,..." mass="139.42" position="x,y,z"
      rotation="0,0,0" centerOfMass="0,0,0" />
```

* `attachPointsA` / `attachPointsB` 可为逗号分隔的多值（多挂点合并连接）。
* `Bodies` 划分刚体：每个零件**有且仅有一个**刚体归属；
  跨越活动关节的零件必须分属不同刚体，否则铰链失效。
* `Collisions` 显式声明碰撞对。装饰性零件通常不应出现在 Collisions 中。

## Symmetry 结构（已验证）

`<Group mode="Mirror">` 下**恰有两个** `<Slice>`，两者的 `parts` 列表**逐位配对**：
第 i 个零件互为镜像。位置关系：

```
dA = pos(A) - pos(rootPartId)
dB = pos(B) - pos(rootPartId)
dB = H @ dA          H = diag(-1, 1, 1)
```

`mode="Custom"` 是绕轴环形对称（多个 Slice，`angle` 递增），不做配对校验。

镜像件应带 `mirrored="true"`，且与原件共享同一个 `symmetryId`。

## 连接图层级要求

从 `activeCommandPod` / `rootPart="true"` 出发必须能遍历到**全部**零件。
连接关系应形成主控 → 主体 → 子组件 → 末端零件的清晰层级：
外壳/装甲/设备挂到实际承载它们的结构上，子零件随父级运动继承。
禁止把所有零件挂到根节点、跨活动关节建立刚性连接、或出现左右串联。
