#!/usr/bin/env python
"""存档体检器 —— 对 SimpleRockets 2 载具存档做结构 / 连接 / 镜像 / 几何一致性检查。

用法::

    python audit_craft.py "<存档路径>"            # 体检并打印报告
    python audit_craft.py "<存档路径>" --json     # 输出 JSON

覆盖的检查项对应《使用AI编辑载具模型前注入此文》中要求的验证清单：
XML 完整性、连接图遍历、镜像一致性、刚体归属、几何接缝与包围盒合理性。
退出码：0 = 无 ERROR；1 = 存在 ERROR（可继续但需修复）；2 = 存档无法解析。
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from craftlib import Craft, fuselage_vertices, rotation_matrix, vec3  # noqa: E402
from attach_defaults import DEFAULT_ATTACH_POINTS  # noqa: E402

ERROR, WARN, INFO = "ERROR", "WARN", "INFO"


def attach_point_ids(part) -> set[int] | None:
    """零件可用的挂点 id 集合。

    存档中零件可以显式写出 <AttachPoints>，也可以省略——省略时使用该 partType 的
    内置挂点。显式清单只覆盖部分挂点（脚本生成存档时常见只写 1~2 个），
    因此可用集合 = 显式清单 ∪ 零件类型内置挂点。
    返回 None 表示该 partType 的挂点布局未知。
    """
    aps = part.find("AttachPoints")
    explicit = set()
    if aps is not None:
        explicit = {int(a.get("id")) for a in aps if a.get("id") is not None}
    defaults = DEFAULT_ATTACH_POINTS.get(part.get("partType"))
    if defaults is None:
        return explicit or None
    return explicit | set(defaults)


class Report:
    def __init__(self):
        self.items = []

    def add(self, level, check, msg):
        self.items.append({"level": level, "check": check, "message": msg})

    def error(self, c, m): self.add(ERROR, c, m)
    def warn(self, c, m): self.add(WARN, c, m)
    def info(self, c, m): self.add(INFO, c, m)

    def count(self, lvl):
        return sum(1 for i in self.items if i["level"] == lvl)

    def grouped(self, lvl):
        """把同类重复消息聚合为一条，避免报告被同一类问题刷屏。"""
        buckets = {}
        order = []
        for it in self.items:
            if it["level"] != lvl:
                continue
            key = (it["check"], it["message"].split("：")[0].split("(")[0].strip())
            if key not in buckets:
                buckets[key] = {"level": lvl, "check": it["check"],
                                "message": it["message"], "count": 0}
                order.append(key)
            buckets[key]["count"] += 1
        return [buckets[k] for k in order]


def audit(path) -> Report:
    rep = Report()
    craft = Craft.load(path)
    root = craft.root
    parts = craft.parts

    if root.tag != "Craft" or not parts or root.find("Assembly/Parts") is None:
        rep.error("xml", "需要非空 Craft/Assembly/Parts")
        return rep
    if len(parts) != sum(1 for _ in root.iter("Part")):
        rep.error("id", "零件 ID 重复")
    if root.find("Assembly/Connections") is None:
        rep.error("xml", "缺少 Assembly/Connections")
    for pid, part in parts.items():
        for node, keys, size in (
            (part, ("position", "rotation"), 3),
            (part.find("Config"), ("partScale",), 3),
            (part.find("Fuselage"), ("topScale", "bottomScale"), 2),
            (part.find("Fuselage"), ("offset", "deformations"), 3),
            (part.find("Fuselage"), ("cornerRadiuses", "clampDistances"), 8),
        ):
            if node is None:
                continue
            for key in keys:
                if key in ("partScale", "deformations", "cornerRadiuses", "clampDistances") and key not in node.attrib:
                    continue
                try:
                    values = [float(x) for x in node.get(key, "").split(",")]
                    if len(values) != size or not all(map(math.isfinite, values)):
                        raise ValueError
                    if key in ("topScale", "bottomScale") and min(values) < 0:
                        raise ValueError
                except ValueError:
                    rep.error("numeric", f"零件 {pid} 的 {key} 非法，要求 {size} 个有限数值，截面不得为负")
    if rep.count(ERROR):
        return rep

    # ---------- 1. XML / 引用完整性 ---------- #
    if root.get("xmlVersion") is None:
        rep.warn("xml", "根节点缺少 xmlVersion 属性")
    cp_ids = set(craft.command_pod_ids())
    active = root.get("activeCommandPod")
    if active not in cp_ids:
        rep.error("commandpod", f"activeCommandPod={active} 不对应任何 CommandPod 零件")

    for p in parts.values():
        cpid = p.get("commandPodId")
        if cpid is not None and cpid not in cp_ids:
            rep.error("commandpod", f"零件 {p.get('id')} 的 commandPodId={cpid} 无对应命令舱")
        if p.find("Config") is None:
            rep.warn("config", f"零件 {p.get('id')} 缺少 <Config>")

    # Fuselage 数值合法性
    for p in parts.values():
        f = p.find("Fuselage")
        if f is None:
            continue
        for key in ("bottomScale", "topScale"):
            val = f.get(key)
            vals = [float(x) for x in val.split(",")]
            if all(v <= 0 for v in vals):
                # 顶截面收敛为点是合法锥体（NoseCone1 半球等），仅当底截面也退化才是异常
                other = "bottomScale" if key == "topScale" else "topScale"
                ovals = [float(x) for x in (f.get(other) or "0,0").split(",")]
                if all(o <= 0 for o in ovals):
                    rep.error("fuselage",
                              f"零件 {p.get('id')} 的 {key} 与 {other} 均退化（零体积）")
                else:
                    rep.info("fuselage",
                             f"零件 {p.get('id')} 的 {key} 收敛为点（锥体/刀刃）：{val}")
            elif any(v == 0 for v in vals):
                # 单轴为 0 是合法的刀刃/楔形截面，仅提示
                rep.info("fuselage", f"零件 {p.get('id')} 的 {key} 单轴为 0（刀刃截面）：{val}")
        if all(abs(float(x)) < 1e-9 for x in f.get("offset").split(",")):
            rep.warn("fuselage", f"零件 {p.get('id')} 的 offset 近似为零，截面可能退化")

    # ---------- 2. 连接图遍历 ---------- #
    adj = craft.adjacency()
    for c in craft.connections:
        a, b = int(c.get("partA")), int(c.get("partB"))
        if a not in parts or b not in parts:
            rep.error("connection", f"Connection 引用不存在的零件：{a} -> {b}")
            continue
        if a == b:
            rep.error("connection", f"Connection 自环：零件 {a}")
        pa = parts[a].find("AttachPoints")
        pb = parts[b].find("AttachPoints")
        ids_a = attach_point_ids(parts[a])
        ids_b = attach_point_ids(parts[b])
        for key, ids, pid, side in (("attachPointsA", ids_a, a, "A"),
                                    ("attachPointsB", ids_b, b, "B")):
            raw = c.get(key)
            if raw is None:
                rep.error("connection", f"Connection({a}->{b}) 缺少 {key}")
                continue
            if ids is None:
                rep.info("connection",
                         f"Connection({a}->{b}) 的 {key}={raw}，零件 {pid} "
                         f"({parts[pid].get('partType')}) 挂点布局未知，无法校验")
                continue
            for ap in raw.split(","):
                if ap.strip() not in {str(i) for i in ids}:
                    rep.error("connection",
                              f"Connection({a}->{b}) 的 {key}={ap} 在零件 {pid} "
                              f"({parts[pid].get('partType')}) 上不存在（可用：{sorted(ids)}）")

    # 根可达性：从 activeCommandPod / rootPart 出发
    roots = set()
    for p in parts.values():
        if p.get("rootPart") == "true":
            roots.add(int(p.get("id")))
    if active in cp_ids:
        roots.add(int(active))
    if not roots:
        roots = {min(parts)} if parts else set()
    seen = set()
    stack = [int(active) if active in cp_ids else min(roots)]
    while stack:
        i = stack.pop()
        if i in seen:
            continue
        seen.add(i)
        stack.extend(adj.get(i, set()) - seen)
    unreachable = set(parts) - seen
    if unreachable:
        rep.error("graph", f"{len(unreachable)} 个零件与主结构不连通（孤立零件）："
                            f"{sorted(unreachable)[:20]}{' …' if len(unreachable) > 20 else ''}")
    rep.info("graph", f"连接图可达 {len(seen)}/{len(parts)} 个零件")

    # ---------- 3. 刚体归属 ---------- #
    membership = craft.body_of()
    extra = set(membership) - set(parts)
    if extra:
        rep.error("body", f"刚体引用未知零件：{sorted(extra)[:20]}")
    missing = set(parts) - set(membership)
    if missing:
        rep.error("body", f"{len(missing)} 个零件未归属任何刚体：{sorted(missing)[:20]}")
    dup = [k for k, n in Counter(
        int(pid) for b in craft.bodies for pid in b.get("partIds", "").split(",") if pid.strip()
    ).items() if n > 1]
    if dup:
        rep.error("body", f"{len(dup)} 个零件被重复写入刚体：{dup[:20]}")

    # ---------- 4. 镜像一致性 ---------- #
    # 语义（已用 ISD / Wasp 存档验证）：<Group mode="Mirror"> 下恰有两个 <Slice>，
    # 两者的 parts 列表**逐位配对**——第 i 个零件互为镜像；位置关系为
    #   dB = H @ dA，  dA = posA - pos(rootPart)，  H = diag(-1, 1, 1)
    # mode="Custom" 是绕轴的环形对称（多 Slice，angle 递增），不做配对校验。
    for g in craft.symmetry_groups():
        mode = g.get("mode")
        root_pid = g.get("rootPartId")
        if not root_pid or int(root_pid) not in parts:
            rep.error("symmetry", f"Group rootPartId={root_pid} 不存在")
            continue
        slices = list(g.findall("Slice"))
        for s in slices:
            for pid in [int(x) for x in (s.get("parts") or "").split(",") if x.strip()]:
                if pid not in parts:
                    rep.error("symmetry", f"Slice 引用不存在的零件 {pid}")

        if mode != "Mirror":
            rep.info("symmetry", f"Custom 对称组 rootPartId={root_pid}，{len(slices)} 个 Slice（环形对称，跳过配对校验）")
            continue
        if len(slices) != 2:
            rep.error("symmetry", f"Mirror 组 rootPartId={root_pid} 应有 2 个 Slice，实际 {len(slices)}")
            continue
        a_ids = [int(x) for x in (slices[0].get("parts") or "").split(",") if x.strip()]
        b_ids = [int(x) for x in (slices[1].get("parts") or "").split(",") if x.strip()]
        if len(a_ids) != len(b_ids):
            rep.error("symmetry", f"Mirror 组 rootPartId={root_pid} 的两个 Slice 长度不等："
                                   f"{len(a_ids)} vs {len(b_ids)}")
            continue
        rp = parts.get(int(root_pid))
        rpos = vec3(rp.get("position")) if rp is not None else (0.0, 0.0, 0.0)
        for a, b in zip(a_ids, b_ids):
            if a not in parts or b not in parts:
                continue
            pa, pb = parts[a], parts[b]
            if pa.get("symmetryId") != pb.get("symmetryId"):
                rep.warn("symmetry", f"镜像对 {a}/{b} 的 symmetryId 不一致")
            if pb.get("mirrored") != "true":
                rep.info("symmetry", f"镜像件 {b} 未标记 mirrored=true")
            try:
                da = tuple(vec3(pa.get("position"))[i] - rpos[i] for i in range(3))
                db = tuple(vec3(pb.get("position"))[i] - rpos[i] for i in range(3))
            except (TypeError, ValueError):
                continue
            expect = (-da[0], da[1], da[2])
            if max(abs(expect[i] - db[i]) for i in range(3)) > 1e-2:
                rep.warn("symmetry",
                         f"镜像对 {a}/{b} 相对根零件的位置不满足 dB = H@dA："
                         f"dB={tuple(round(x, 4) for x in db)} 期望={tuple(round(x, 4) for x in expect)}")

    # ---------- 5. 转轴 / 关节约定 ---------- #
    for p in craft.rotators():
        pid = p.get("id")
        aps = attach_point_ids(p)
        if aps is not None and len(aps) < 2:
            rep.warn("rotator", f"转轴零件 {pid} 只有 {sorted(aps)} 号挂点（应至少两个）")
        jr = p.find("JointRotator")
        if jr is not None:
            if jr.get("scale") is None:
                rep.warn("rotator", f"转轴 {pid} 的 JointRotator 缺少 scale")
            if not jr.get("symmetryId"):
                rep.warn("rotator", f"转轴 {pid} 的 JointRotator 缺少 symmetryId")
        cfg = p.find("Config")
        if cfg is not None and not cfg.get("symmetryId"):
            rep.warn("rotator", f"转轴 {pid} 的 Config 缺少 symmetryId")
        if p.find("InputController") is None:
            rep.info("rotator", f"转轴 {pid} 没有 InputController（不可控）")

    # ---------- 6. 几何接缝 / 包围盒 ---------- #
    lo, hi = craft.bounds()
    if all(math.isfinite(x) for x in lo + hi):
        gmin = root.get("initialBoundsMin")
        gmax = root.get("initialBoundsMax")
        # 几何模型只覆盖 Fuselage 家族零件；存在其它外形零件时包围盒必然偏小，
        # 此时只做方向性比较，不报偏差错误。
        other_types = {p.get("partType") for p in parts.values()
                       if p.find("Fuselage") is None}
        if gmin and gmax:
            try:
                glo = vec3(gmin); ghi = vec3(gmax)
                tol = max(0.05, 0.01 * max(abs(x) for x in list(glo) + list(ghi)))
                drift = max(max(abs(lo[i] - glo[i]) for i in range(3)),
                            max(abs(hi[i] - ghi[i]) for i in range(3)))
                if other_types:
                    rep.info("bounds",
                             f"存档含非 Fuselage 零件 {sorted(other_types)[:6]}，"
                             f"几何包围盒只覆盖 Fuselage 家族（模型={tuple(round(x, 2) for x in lo)}"
                             f"~{tuple(round(x, 2) for x in hi)}，存档={gmin}~{gmax}），偏差 {drift:.3f} 属预期")
                elif drift > tol:
                    rep.warn("bounds",
                             f"存档 initialBounds 与几何模型不符，偏差 {drift:.3f}（容差 {tol:.3f}）；"
                             f"模型=[{', '.join(f'{x:.3f}' for x in lo)}]~[{', '.join(f'{x:.3f}' for x in hi)}] "
                             f"存档=[{gmin}]~[{gmax}]")
                else:
                    rep.info("bounds", f"包围盒与几何模型一致（偏差 {drift:.4f}）")
            except ValueError:
                rep.warn("bounds", "initialBoundsMin/Max 无法解析")
    else:
        rep.warn("bounds", "无法计算包围盒（存在非有限坐标）")

    # 统计摘要。几何接触另见 geometry_audit.py。
    rep.info("summary", json.dumps(
        {k: v for k, v in craft.summary().items() if k != "part_types"},
        ensure_ascii=False))
    rep.info("parttypes", str(Counter(p.get("partType") for p in parts.values()).most_common(12)))
    return rep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    p = Path(a.path)
    if not p.exists():
        print(f"存档不存在：{p}", file=sys.stderr)
        return 2
    try:
        rep = audit(p)
    except (ET_parse_error(), OSError, ValueError, TypeError, IndexError) as e:  # noqa
        print(f"XML 解析失败：{e}", file=sys.stderr)
        return 2

    if a.json:
        print(json.dumps(rep.items, ensure_ascii=False, indent=2))
    else:
        print(f"=== 存档体检：{p.name} ===")
        for lvl, mark in ((ERROR, "[ERROR]"), (WARN, "[WARN] "), (INFO, "[INFO] ")):
            for it in rep.grouped(lvl):
                n = f" x{it['count']}" if it["count"] > 1 else ""
                print(f"{mark} [{it['check']}]{n} {it['message']}")
        print(f"\n统计：ERROR={rep.count(ERROR)}  WARN={rep.count(WARN)}  INFO={rep.count(INFO)}")
    return 1 if rep.count(ERROR) else 0


def ET_parse_error():
    import xml.etree.ElementTree as ET
    return ET.ParseError


if __name__ == "__main__":
    sys.exit(main())
