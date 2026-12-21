#!/usr/bin/env python
"""离线多视角渲染器 —— 在无游戏环境下预览载具外形，用于造型比对。

用法::

    python render_craft.py "<存档路径>" -o out.png
    python render_craft.py "<存档路径>" -o out.png --views front,side,top,iso
    python render_craft.py "<存档路径>" -o out.png --part-filter "机头"

原理：用 craftlib 的几何模型还原每个零件的截面环（圆环或带圆角矩形），
以 z-buffer 做画家算法消隐 + 朗伯光照，输出 2x2 或 1xN 视图拼图。
这是**离线近似**，不能替代游戏内实测；部分零件类型（Wing/Strut/Engine 等）
按其包围盒近似成方盒。

依赖：numpy、Pillow（用 Python 3.12 环境：见 SKILL.md 的解释器说明）。
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageColor

sys.path.insert(0, str(Path(__file__).resolve().parent))
from craftlib import Craft, rotation_matrix, vec2, vec3  # noqa: E402

#: 视图预设：(yaw, pitch) 度。yaw 绕 Y，pitch 绕 X。
VIEWS = {
    "front": (0, 0),
    "side": (90, 0),
    "top": (0, 89),
    "bottom": (0, -89),
    "iso": (42, 21),
    "iso2": (30, -18),
    "rear": (180, 0),
}


def _ring(n=24):
    u = np.arange(n) * 2 * math.pi / n
    return np.column_stack((np.sin(u), np.cos(u)))


def _rounded_rect(radiuses, n_corner=6):
    """cornerRadiuses 是 8 个数（4 角 × 2 项），生成近似圆角矩形轮廓。"""
    r = [float(x) for x in radiuses.split(",")]
    # 引擎给出的是 4 组 (a, b)；此处取每组第一个作为圆角比例，生成近似轮廓
    prof = []
    corners = [(-1, -1), (-1, 1), (1, 1), (1, -1)]
    for idx, (sx, sy) in enumerate(corners):
        rr = r[idx * 2] if idx * 2 < len(r) else 0.0
        rr = max(0.0, min(1.0, rr))
        cx = sx * (1 - rr)
        cy = sy * (1 - rr)
        for t in np.linspace(0, math.pi / 2, n_corner):
            prof.append((cx + sx * rr * math.cos(t) * 0 + rr * math.cos(t),
                         cy + rr * math.sin(t)))
    return np.array(prof)


def part_mesh(craft: Craft):
    """生成 (顶点数组, 颜色) 列表。"""
    pal = []
    for mat in craft.root.iter("Material"):
        try:
            pal.append(np.array(ImageColor.getrgb("#" + mat.get("color")), float))
        except (TypeError, ValueError):
            pal.append(np.array([160.0, 160.0, 160.0]))

    from sr2_bell import nozzle
    from sr2_curved import curved
    from sr2_adaptive import modified,polygons
    meshes = []
    bell_ok=True
    for p in craft.parts.values():
        try:
            idx = int((p.get("materials") or "0").split(",")[0])
        except ValueError:
            idx = 0
        col = pal[idx] if 0 <= idx < len(pal) else np.array([160.0, 160.0, 160.0])
        pos = vec3(p.get("position"))
        rot = _rot(p.get("rotation"))

        f = p.find("Fuselage")
        cfg=p.find("Config")
        A=rot@np.diag(vec3(cfg.get("partScale","1,1,1")) if cfg is not None else np.ones(3))
        shape=curved(p,A,np.array(pos),col)
        if f is not None and p.get("partType")=="Fuselage1" and (modified(f) or p.get("style")=="Inlet-1"):
            shape=polygons(f,A,np.array(pos),col,inlet=p.get("style")=="Inlet-1")
        if bell_ok and p.find("RocketEngine") is not None:
            try:
                shape=list(nozzle(p)) or shape
            except Exception as exc:
                print("Bell preview unavailable:",exc,file=sys.stderr)
                bell_ok=False
        if shape is not None:
            meshes.extend(([face],color) for face,color in shape)
            continue
        if f is not None:
            cfg = p.find("Config")
            ps = (vec3(cfg.get("partScale")) if (cfg is not None and cfg.get("partScale"))
                  else (1.0, 1.0, 1.0))
            off = vec3(f.get("offset"))
            so = (off[0] * ps[0], off[1] * ps[1], off[2] * ps[2])
            rings = []
            for sign, key in ((-1.0, "bottomScale"), (1.0, "topScale")):
                w, d = vec2(f.get(key))
                w *= ps[0]
                d *= ps[2]
                if "cornerRadiuses" in f.attrib:
                    prof = _rounded_rect(f.get("cornerRadiuses"))
                else:
                    prof = _ring()
                ring = np.column_stack((prof[:, 0] * w, np.zeros(len(prof)), prof[:, 1] * d))
                ring += np.array([sign * so[0], sign * so[1], sign * so[2]])
                rings.append(ring @ rot.T + np.array(pos))
            meshes.append((rings, col))
        else:
            # 非 Fuselage 零件：按 size 近似成方盒
            size = 0.5
            cfg = p.find("Config")
            if cfg is not None and cfg.get("partScale"):
                ps = vec3(cfg.get("partScale"))
                size = 0.25 * max(ps)
            h = size
            box = np.array([[sx * h, sy * h, sz * h]
                            for sz in (-1, 1) for sy in (-1, 1) for sx in (-1, 1)])
            rings = [box @ rot.T + np.array(pos)]
            meshes.append((rings, col))
    return meshes


def _rot(euler_deg):
    """craftlib.rotation_matrix 返回嵌套元组，这里转成 numpy 矩阵。"""
    return np.array(rotation_matrix(euler_deg))


def _faces(mesh):
    """把截面环展开成三角面片（顶点数组, 颜色）。"""
    out = []
    for rings, col in mesh:
        if len(rings) == 2:
            A, B = rings
            n = len(A)
            out.append((A, col))
            out.append((B, col))
            for i in range(n):
                out.append((np.array([A[i - 1], A[i], B[i], B[i - 1]]), col))
        else:
            pts = rings[0]
            out.append((pts, col))
    return out


def render(faces, yaw, pitch, w, h, scale, center):
    view = _rot((-pitch, yaw, 0))
    Z = np.full((h, w), -1e5)
    img = np.empty((h, w, 3), dtype="uint8")
    img[:] = [32, 41, 53]

    for a, col in faces:
        b = (a - np.array(center)) @ view * np.array([scale, -scale, 1.0]) \
            + np.array([w / 2, h / 2, 0.0])
        if len(b) < 3:
            continue
        x, y, z = np.cross(b[1] - b[0], b[-1] - b[0])
        if abs(z) < 0.005:
            continue
        x0 = max(int(np.ceil(b.min(0)[0])), 0)
        y0 = max(int(np.ceil(b.min(0)[1])), 0)
        x1 = min(int(np.ceil(b.max(0)[0])), w)
        y1 = min(int(np.ceil(b.max(0)[1])), h)
        if x0 >= x1 or y0 >= y1:
            continue
        Y, X = np.ogrid[y0:y1, x0:x1]
        depth = b[0, 2] - (x * (X - b[0, 0]) + y * (Y - b[0, 1])) / z
        sub = Z[y0:y1, x0:x1]
        mask = depth > sub
        if not mask.any():
            continue
        for i in range(len(b)):
            dx, dy, _ = b[i] - b[i - 1]
            mask &= (((Y - b[i, 1]) * dx - (X - b[i, 0]) * dy) * np.sign(z) >= -1e-6)
        sub[mask] = depth[mask]
        n = np.array([x * scale, y * scale, z]) * np.sign(z)
        n /= np.linalg.norm(n)
        light = 0.52 + max(0.0, float(n @ np.array([-0.38, -0.73, 0.52]))) * 0.54 + 0.09 * n[2]
        img[y0:y1, x0:x1][mask] = np.clip(col * light, 0, 255)

    ao = np.ones_like(Z)
    for i in (1, 3, 6):
        for axis in (0, 1):
            for d in (-i, i):
                dif = np.roll(Z, d, axis=axis) - Z
                ao -= np.where((dif > 0.026 * i) & (Z > -100),
                               np.minimum(0.072, dif * 0.6 / i), 0.0)
    return Image.fromarray((img * ao[:, :, None]).astype("uint8"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("-o", "--out", default="render.png")
    ap.add_argument("--views", default="front,side,top,iso")
    ap.add_argument("--size", default="1200,800", help="单视图宽,高")
    ap.add_argument("--margin", type=float, default=1.06)
    ap.add_argument("--fit", choices=["global", "view"], default="view",
                    help="global=所有视图共用同一比例（便于跨视图比对尺寸）；"
                         "view=每个视图按自身投影范围自适应缩放（默认，画面利用率更高）")
    a = ap.parse_args()

    craft = Craft.load(a.path)
    faces = _faces(part_mesh(craft))
    if not faces:
        print("没有可渲染的几何", file=sys.stderr)
        return 2

    lo = np.array([min(f[0][:, i].min() for f in faces) for i in range(3)])
    hi = np.array([max(f[0][:, i].max() for f in faces) for i in range(3)])
    center = (lo + hi) / 2
    span = max((hi - lo).max(), 1e-3)

    vw, vh = (int(x) for x in a.size.split(","))
    names = [v.strip() for v in a.views.split(",") if v.strip()]
    cols = min(len(names), 3)
    rows = (len(names) + cols - 1) // cols
    sheet = Image.new("RGB", (vw * cols, vh * rows), (20, 24, 30))

    for i, name in enumerate(names):
        yaw, pitch = VIEWS.get(name, (0, 0))
        view = _rot((-pitch, yaw, 0))
        if a.fit == "view":
            # 按该视图自身的投影范围缩放并居中，让画面尽量填满
            xs, ys, zs = [], [], []
            for f in faces:
                pts = f[0] @ view
                xs.append(pts[:, 0]); ys.append(pts[:, 1]); zs.append(pts[:, 2])
            xs = np.concatenate(xs); ys = np.concatenate(ys); zs = np.concatenate(zs)
            w = max(xs.max() - xs.min(), 1e-3)
            h = max(ys.max() - ys.min(), 1e-3)
            scale = min(vw / w, vh / h) * 0.92 / a.margin
            # 视图空间中心 → 反变换回世界坐标，保证该视图居中
            vc = np.array([(xs.max() + xs.min()) / 2,
                           (ys.max() + ys.min()) / 2,
                           (zs.max() + zs.min()) / 2])
            center = tuple(vc @ view.T)
        else:
            scale = vw * 0.45 / (span * a.margin)
        img = render(faces, yaw, pitch, vw, vh, scale, center)
        sheet.paste(img, ((i % cols) * vw, (i // cols) * vh))

    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    sheet.save(a.out)
    print(f"已输出 {a.out}（{len(names)} 视图：{', '.join(names)}；fit={a.fit}；"
          f"包围盒 {np.round(lo, 2)} ~ {np.round(hi, 2)}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
