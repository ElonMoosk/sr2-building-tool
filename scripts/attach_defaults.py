"""各零件类型的默认挂点（AttachPoint）数量。

存档中零件可以显式写出 <AttachPoints>，也可以省略——省略时使用零件类型的内置挂点。
下表由 70 份真实存档中"无显式 AttachPoints 的零件被 Connection 引用到的挂点 id"统计得出，
用于在体检时判断连接引用的挂点是否越界。

Fuselage1 / CargoBay1 / Gyroscope1 / Block1 为 6 挂点；
CommandDisc1 / CrewCompartment 为 5（编号 0,1,2,4,5）；
Cockpit1 / JetEngine1 / CommandPod3 / CommandPod4 为 4；
Ball1 为 4（编号 0,1,2,5）；
Strut1 / Wing1 / NoseCone1 / Fin1 / StructuralPanel1 / Detacher1 为 3；
Inlet1 / Rotator1 / HingeRotator1 等为 2；
其余多为 1。
"""

DEFAULT_ATTACH_POINTS: dict[str, set[int]] = {}


def _reg(part_type: str, ids) -> None:
    DEFAULT_ATTACH_POINTS[part_type] = set(ids)


for _t in ("Fuselage1", "CargoBay1", "Gyroscope1", "Block1"):
    _reg(_t, range(6))
_reg("CommandDisc1", (0, 1, 2, 3, 4))
_reg("CrewCompartment", (0, 1, 2, 4, 5))
for _t in ("Cockpit1", "JetEngine1", "CommandPod3", "CommandPod4"):
    _reg(_t, range(4))
_reg("Ball1", (0, 1, 2, 5))
for _t in ("Strut1", "Wing1", "NoseCone1", "Fin1", "StructuralPanel1", "Detacher1"):
    _reg(_t, range(3))
for _t in ("Inlet1", "Rotator1", "HingeRotator1", "DetacherSide1", "ElectricMotor1",
           "FuelAdapter1", "Piston1", "EvaChair1", "Shock1", "FairingBase1", "Fairing1",
           "DockingPort1", "ElectricMotor2"):
    _reg(_t, (0, 1))
_reg("CommandPod1", (0, 1, 2))
for _t in ("CockpitCanopy1", "RocketEngine1", "Parachute1", "Mfd1", "Eva",
           "LandingGear1", "Light1", "BeaconLight1", "Label1", "Engine2", "Camera1",
           "CommandChip1", "IonEngine1", "RCSNozzle1", "LandingLeg3", "RCSNozzle2",
           "HeatShield1", "Generator2", "SolarPanel1", "Generator1",
           "SolarPanelArray", "RoverWheel1", "PropellerAssembly1", "LandingLeg2",
           "FairingNoseCone1", "Grid Fin", "Windward Side Grid Fin"):
    _reg(_t, (0,))
