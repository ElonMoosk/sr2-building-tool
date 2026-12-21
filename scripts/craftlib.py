"""simplerockets.craftlib — SimpleRockets 2 / Juno: New Origins 载具存档 XML 工具库

已验证的格式事实（由 Wasp 3.0 / AT-AT Off-Road RL v1 / 055NANCHANG / ISD Imperial
Star Destroyer 四份存档交叉验证得出）：

* 存档为 UTF-8 **带 BOM**、**CRLF** 换行的 XML，声明 `<?xml version="1.0" encoding="utf-8"?>`。
* 顶层 `<Craft>` → `<Assembly>` → `<Parts>` / `<Connections>` / `<Collisions>` / `<Bodies>`；
  同级还有 `<DesignerSettings><Theme>`、`<Themes><Theme>`、`<Symmetry><Group><Slice>`。
* `Part` 的几何用 `<Fuselage>` 描述：
  - `bottomScale` / `topScale` = 底/顶截面的**半尺寸**（x 向半径, z 向半径），单位米。
  - `offset` = 底截面中心与顶截面中心**位移向量的一半**（局部坐标）。
  - `Config@partScale` 为整体缩放，实测作用于 `offset`（逐分量）与截面半径（x/z 分量）。
* 旋转为 Unity 的 **ZXY** 欧拉序，等价矩阵 `Ry @ Rx @ Rz`。
* `Rotator1` 的 `<AttachPoint id="0">` 固定端、`id="1"` 运动端（连接时 `attachPointsA="1"`
  表示 A 侧用 1 号点接固定端）。见 references/craft_xml_format.md。
* `<Symmetry><Group mode="Mirror|Custom" rootPartId attachPointId><Slice angle rootPartId parts>`；
  `parts` 为**等长两列**，前半列原件、后半列镜像件（列序一一对应）。

坐标约定（Juno）：X 左右、Y 上下、Z 前后，具体朝向以实际载具为准。

用法::

    from craftlib import Craft
    c = Craft.load(r'...\\CraftDesigns\\X.xml')
    print(c.summary())
"""

from __future__ import annotations

import hashlib
import math
import os
import shutil
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

__all__ = [
    "Craft", "SAVE_DIR", "rotation_matrix", "mirror_x_matrix", "mirror_x_rotation",
    "mirror_x_position", "vec2", "vec3", "fuselage_vertices", "fmt", "sha256_of",
    "clone_part", "next_free_id",
]

#: 《SimpleRockets 2 / Juno: New Origins》用户存档目录
SAVE_DIR = Path.home() / "AppData/LocalLow/Jundroo/SimpleRockets 2/UserData/CraftDesigns"

XML_DECL = '<?xml version="1.0" encoding="utf-8"?>'


# --------------------------------------------------------------------------- #
# 基础数学
# --------------------------------------------------------------------------- #

def vec3(s: str):
    """把 'x,y,z' 解析为 float 三元组。"""
    a, b, c = (float(x) for x in s.split(","))
    return (a, b, c)


def vec2(s: str):
    """把 'x,y' 解析为 float 二元组（bottomScale / topScale 是截面半尺寸，只有两维）。"""
    a, b = (float(x) for x in s.split(","))
    return (a, b)


def _mat_mul(a, b):
    return tuple(
        tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3))
        for i in range(3)
    )


def _mat_vec(a, v):
    return tuple(sum(a[i][k] * v[k] for k in range(3)) for i in range(3))


def rotation_matrix(euler_deg):
    """Unity ZXY 欧拉角 → 3x3 旋转矩阵（Ry @ Rx @ Rz）。

    `euler_deg` 为 'x,y,z' 字符串或三元组。注意 Unity 的 ZXY 序**不是**简单相加，
    必须走矩阵乘法；离线推算的旋转方向曾与游戏实际表现相反，最终以游戏实测为准。
    """
    ex, ey, ez = (euler_deg if isinstance(euler_deg, str) else
                  (",".join(map(str, euler_deg)))).split(",")
    ex, ey, ez = math.radians(float(ex)), math.radians(float(ey)), math.radians(float(ez))
    cx, cy, cz = math.cos(ex), math.cos(ey), math.cos(ez)
    sx, sy, sz = math.sin(ex), math.sin(ey), math.sin(ez)
    ry = ((cy, 0.0, sy), (0.0, 1.0, 0.0), (-sy, 0.0, cy))
    rx = ((1.0, 0.0, 0.0), (0.0, cx, -sx), (0.0, sx, cx))
    rz = ((cz, -sz, 0.0), (sz, cz, 0.0), (0.0, 0.0, 1.0))
    return _mat_mul(_mat_mul(ry, rx), rz)


def mirror_x_matrix():
    """X 轴镜像矩阵 H = diag(-1, 1, 1)。"""
    return ((-1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def mirror_x_rotation(rot):
    """镜像一个旋转：H @ R @ H。同时需要反向输入（invert / invertOnMirror）。"""
    return _mat_mul(_mat_mul(mirror_x_matrix(), rot), mirror_x_matrix())


def mirror_x_position(pos):
    """镜像一个位置：(-x, y, z)。"""
    x, y, z = pos
    return (-x, y, z)


def fmt(*vals) -> str:
    """按游戏风格格式化浮点（保留有效位，去掉多余尾零）。"""
    out = []
    for v in vals:
        s = f"{v:.9g}"
        out.append(s)
    return ",".join(out)


def sha256_of(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _unit_ring(n=36):
    return [(math.sin(i * 2 * math.pi / n), math.cos(i * 2 * math.pi / n))
            for i in range(n)]


def _unit_corners():
    return ((-1.0, -1.0), (-1.0, 1.0), (1.0, 1.0), (1.0, -1.0))


def fuselage_vertices(part) -> list:
    """按已验证语义还原一个 Fuselage 零件的世界坐标顶点。

    局部构型：截面位于局部 XZ 平面（y=0），半径向量 (w, 0, d)，
    底/顶截面中心 = ∓offset（再乘 partScale），随后整体经 R 与 position 变换。
    `bottomScale`/`topScale` 为截面半尺寸（x 半径, z 半径）。
    返回 [(x, y, z), ...]。
    """
    f = part.find("Fuselage")
    if f is None:
        return []
    pos = vec3(part.get("position"))
    rot = rotation_matrix(part.get("rotation"))

    cfg = part.find("Config")
    ps = (vec3(cfg.get("partScale")) if (cfg is not None and cfg.get("partScale"))
          else (1.0, 1.0, 1.0))
    off = vec3(f.get("offset"))
    scaled_off = (off[0] * ps[0], off[1] * ps[1], off[2] * ps[2])

    verts = []
    for sign, key in ((-1.0, "bottomScale"), (1.0, "topScale")):
        w, d = vec2(f.get(key))
        w *= ps[0]
        d *= ps[2]
        profile = _unit_corners() if "cornerRadiuses" in f.attrib else _unit_ring()
        cx = sign * scaled_off[0]
        cy = sign * scaled_off[1]
        cz = sign * scaled_off[2]
        for px, pz in profile:
            local = (px * w + cx, cy, pz * d + cz)
            world = _mat_vec(rot, local)
            verts.append((world[0] + pos[0], world[1] + pos[1], world[2] + pos[2]))
    return verts


# --------------------------------------------------------------------------- #
# 存档对象
# --------------------------------------------------------------------------- #

class Craft:
    """一个载具存档。"""

    def __init__(self, path, root):
        self.path = Path(path)
        self.root = root
        self.parts: dict[int, ET.Element] = {
            int(p.get("id")): p for p in root.iter("Part")
        }
        self.connections: list[ET.Element] = list(root.iter("Connection"))
        self.bodies: list[ET.Element] = list(root.iter("Body"))
        self.collisions: list[ET.Element] = list(root.iter("Collision"))

    # -- 载入 / 保存 ------------------------------------------------------- #

    @classmethod
    def load(cls, path):
        path = Path(path)
        root = ET.parse(path).getroot()
        return cls(path, root)

    @classmethod
    def from_string(cls, xml_text: str, path="<memory>"):
        return cls(path, ET.fromstring(xml_text))

    def to_bytes(self) -> bytes:
        """序列化为游戏可读的字节：BOM + CRLF + 2 空格缩进。"""
        ET.indent(self.root, space="  ")
        body = ET.tostring(self.root, encoding="unicode")
        return (XML_DECL + "\n" + body).replace("\n", "\r\n").encode("utf-8-sig")

    def save(self, path=None, backup_dir=None):
        """写入存档。默认备份旧文件到 `backup_dir`。返回写入后重新读回校验的结果。"""
        path = Path(path) if path else self.path
        if backup_dir:
            backup_dir = Path(backup_dir)
            backup_dir.mkdir(parents=True, exist_ok=True)
            dst = backup_dir / path.name
            if path.exists():
                shutil.copy2(path, dst)
        data = self.to_bytes()
        path.write_bytes(data)
        # 回读验证：游戏不接受非法 XML
        ET.fromstring(path.read_bytes().decode("utf-8-sig"))
        return {"path": str(path), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}

    # -- 查询 -------------------------------------------------------------- #

    def part(self, pid) -> ET.Element | None:
        return self.parts.get(int(pid))

    def part_type(self, pid) -> str:
        p = self.parts.get(int(pid))
        return p.get("partType") if p is not None else None

    def body_of(self) -> dict[int, str]:
        """零件 → 所属刚体 id 的映射。"""
        out = {}
        for b in self.bodies:
            for pid in b.get("partIds", "").split(","):
                if pid.strip():
                    out[int(pid)] = b.get("id")
        return out

    def adjacency(self) -> dict[int, set]:
        """无向连接图。"""
        adj = defaultdict(set)
        for c in self.connections:
            a, b = int(c.get("partA")), int(c.get("partB"))
            adj[a].add(b)
            adj[b].add(a)
        return adj

    def rotators(self) -> list[ET.Element]:
        return [p for p in self.parts.values() if p.find("JointRotator") is not None]

    def command_pod_ids(self) -> list[str]:
        return [p.get("id") for p in self.parts.values()
                if p.find("CommandPod") is not None]

    def symmetry_groups(self) -> list[ET.Element]:
        sym = self.root.find("Symmetry")
        return list(sym) if sym is not None else []

    def summary(self) -> dict:
        return {
            "name": self.root.get("name"),
            "parts": len(self.parts),
            "connections": len(self.connections),
            "collisions": len(self.collisions),
            "bodies": len(self.bodies),
            "part_types": Counter(p.get("partType") for p in self.parts.values()).most_common(),
            "rotators": len(self.rotators()),
            "active_command_pod": self.root.get("activeCommandPod"),
            "bounds_min": self.root.get("initialBoundsMin"),
            "bounds_max": self.root.get("initialBoundsMax"),
        }

    def bounds(self):
        """按已验证几何模型计算世界包围盒。"""
        lo = [math.inf] * 3
        hi = [-math.inf] * 3
        for p in self.parts.values():
            for v in fuselage_vertices(p):
                for i in range(3):
                    lo[i] = min(lo[i], v[i])
                    hi[i] = max(hi[i], v[i])
        return tuple(lo), tuple(hi)

    def recompute_bounds(self):
        """用几何模型重算 initialBoundsMin/Max 并写回存档根节点。"""
        lo, hi = self.bounds()
        if all(math.isfinite(x) for x in lo + hi):
            self.root.set("initialBoundsMin", fmt(*lo))
            self.root.set("initialBoundsMax", fmt(*hi))
        return lo, hi


def clone_part(src: ET.Element, new_id: int, name: str | None = None) -> ET.Element:
    """深拷贝一个 Part 并赋予新 id / 名称。用于克隆用户已调好的模板。"""
    import copy
    p = copy.deepcopy(src)
    p.set("id", str(new_id))
    if name:
        p.set("name", name)
    for attr in ("symmetryId", "mirrored"):
        if attr in p.attrib:
            del p.attrib[attr]
    return p


def next_free_id(craft: Craft, start: int = 1) -> int:
    used = set(craft.parts)
    i = start
    while i in used:
        i += 1
    return i
