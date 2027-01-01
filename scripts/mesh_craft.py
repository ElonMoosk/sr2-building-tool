"""OBJ surface import with optional per-component simplification and panel pairing."""

import argparse
import json
import math
import tempfile
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

import numpy as np
from craftlib import Craft
from edit_craft import check_graph, validate


def load_obj(path):
    points, batches = [], []
    obj = group = material = ""
    current = None
    with path.open(encoding="utf-8-sig") as stream:
        for line_no, line in enumerate(stream, 1):
            fields = line.partition("#")[0].split()
            if not fields:
                continue
            key, *values = fields
            if key == "v":
                if len(values) < 3:
                    raise ValueError(f"Invalid vertex at line {line_no}")
                points.append(list(map(float, values[:3])))
            elif key in ("o", "g", "usemtl"):
                name = " ".join(values)
                if key == "o":
                    obj = name
                elif key == "g":
                    group = name
                else:
                    material = name
                current = None
            elif key == "f":
                if len(values) != 3:
                    raise ValueError(f"Triangulate OBJ first (line {line_no})")
                tri = []
                for ref in values:
                    i = int(ref.split("/")[0])
                    if not i or not -len(points) <= i <= len(points):
                        raise ValueError(f"Invalid vertex index at line {line_no}")
                    tri.append(i - 1 if i > 0 else len(points) + i)
                if current is None:
                    current = []
                    batches.append(((obj, group, material), current))
                current.append(tri)
    points = np.asarray(points, dtype=float)
    if not batches or not np.isfinite(points).all():
        raise ValueError("Empty or non-finite mesh")
    return points, batches


def components(faces):
    # Shared vertices define components within a single OBJ object/group/material.
    parent = {}

    def find(i):
        parent.setdefault(i, i)
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for a, b, c in faces:
        parent[find(b)] = find(a)
        parent[find(c)] = find(a)
    groups = defaultdict(list)
    for face in faces:
        groups[find(face[0])].append(face)
    return groups.values()


def clean(points, faces):
    a, b, c = points[faces].transpose(1, 0, 2)
    areas = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    if not np.isfinite(areas).all():
        raise ValueError("Invalid coordinates")
    return faces[areas > 0]


def reduce_mesh(points, batches, target, relax=False, protect=()):
    missing = set(protect) - {names[0] for names, _ in batches}
    if missing:
        raise ValueError(f"Unknown protected objects: {sorted(missing)}")
    size = sum(len(f) for _, f in batches)
    fixed = sum(len(f) for names, f in batches if names[0] in protect)
    ratio = (
        min(1, max(0, target - fixed) / (size - fixed))
        if target and size > fixed
        else 1
    )
    if ratio < 1:
        import fast_simplification as fs
    result = []
    if not np.isfinite(points).all():
        raise ValueError("Non-finite scaled coordinates")
    for names, batch in batches:
        for group in components(batch):
            ids, indices = np.unique(group, return_inverse=True)
            v = points[ids]
            f = clean(v, indices.reshape(-1, 3).astype(np.int32))
            if not len(f):
                continue
            # Never sacrifice an entire small component to achieve a global target.
            count = max(4, round(len(f) * ratio))
            if names[0] not in protect and count < len(f):
                q, t = fs.simplify(
                    v.copy(), f.copy(), target_count=count, preserve_border=not relax
                )
                t = clean(q, t.reshape(-1, 3))
                if len(t) >= 4 and np.isfinite(q).all():
                    v, f = q, t
            result.append((names, v, f))
    if not result:
        raise ValueError("All triangles degenerate")
    return result


def panels(v, faces):
    """Yield two parallel, equally directed cross sections per panel."""
    edges = defaultdict(list)
    for i, (a, b, c) in enumerate(faces.tolist()):
        for x, y, z in ((a, b, c), (b, c, a), (c, a, b)):
            edges[min(x, y), max(x, y)].append((i, x, y, z))
    used = set()
    for pair in edges.values():
        if len(pair) != 2:
            continue
        (i, a, b, c), (j, x, y, d) = pair
        if i in used or j in used or (x, y) != (b, a) or c == d:
            continue
        for p, q, r, s in ((a, d, c, b), (d, b, a, c)):
            u, w = v[q] - v[p], v[s] - v[r]
            # Parallel and same direction implies a convex trapezoid in one plane.
            if u @ w > 0 and np.linalg.norm(np.cross(u, w)) <= 1e-9 * (u @ w):
                used.update((i, j))
                yield v[[p, q, r, s]]
                break
    for i, face in enumerate(faces):
        if i not in used:
            tri = v[face]
            k = int(np.argmax(np.linalg.norm(np.roll(tri, -1, axis=0) - tri, axis=1)))
            yield np.roll(tri, -k, axis=0)[[0, 1, 2, 2]]


def fmt(values):
    return ",".join(format(float(x), ".12g") for x in values)


def panel_part(index, quad, thickness, pod, material):
    a, b, c, d = quad
    base, top = (a + b) / 2, (c + d) / 2
    w = np.linalg.norm(b - a)
    x = (b - a) / w
    z = np.cross(x, top - base)
    z /= np.linalg.norm(z)
    y = np.cross(z, x)
    rot = np.column_stack((x, y, z))
    return solid_part(index, base, top, rot, [w, thickness],
                      [np.linalg.norm(d - c), thickness], pod, material)


def solid_part(index, base, top, rot, bottom_size, top_size, pod, material):
    x, y, z = rot.T
    pitch = math.atan2(-z[1], math.hypot(z[0], z[2]))
    if math.hypot(z[0], z[2]) > 1e-12:
        yaw, roll = math.atan2(z[0], z[2]), math.atan2(x[1], y[1])
    else:
        yaw, roll = math.atan2(-x[2], x[0]), 0
    part = ET.Element(
        "Part",
        id=str(index),
        partType="Fuselage1",
        position=fmt((base + top) / 2),
        rotation=fmt(np.degrees([pitch, yaw, roll])),
        commandPodId=pod,
        materials=",".join([material] * 5),
        texture="Default",
    )
    ET.SubElement(part, "Drag", drag="0,0,0,0,0,0", area="0,0,0,0,0,0")
    ET.SubElement(
        part,
        "Config",
        partScale="1,1,1",
        partCollisionHandling="Never",
        partCollisionResponse="None",
        includeInDrag="false",
        massScale="0.00001",
    )
    ET.SubElement(
        part,
        "Fuselage",
        bottomScale=fmt(np.asarray(bottom_size) / 2),
        topScale=fmt(np.asarray(top_size) / 2),
        offset=fmt((top - base) @ rot / 2),
        cornerRadiuses="0,0,0,0,0,0,0,0",
        deformations="0,0,0",
        deadWeightPercentage="0",
        version="3",
    )
    ET.SubElement(part, "FuelTank", fuelType="None", capacity="0", fuel="0")
    return part


def export_xml(mesh, args):
    craft = Craft.load(args.template)
    root = craft.root
    check_graph(root)
    pod = root.get("activeCommandPod")
    if pod not in craft.command_pod_ids():
        raise ValueError("Template needs an active command pod")
    body = next(b for b in craft.bodies if pod in b.get("partIds", "").split(","))
    parts = root.find("Assembly/Parts")
    connections = root.find("Assembly/Connections")
    ids = []
    index = max(craft.parts) + 1
    material = (
        args.material or (craft.parts[int(pod)].get("materials") or "0").split(",")[0]
    )
    if args.material is not None:
        theme = root.find("Themes/Theme")
        if (
            not material.isdigit()
            or theme is None
            or int(material) >= len(theme.findall("Material"))
        ):
            raise ValueError("Material must exist in template palette")
    def shapes():
        for b, t, frame, w, W in args.lofts:
            yield solid_part(index, b + args.translate, t + args.translate, frame, w, W, pod, material)
        for _, v, f in mesh:
            for quad in panels(v, f):
                yield panel_part(index, quad, args.thickness, pod, material)

    for part in shapes():
        parts.append(part)
        ET.SubElement(
            connections,
            "Connection",
            partA=str(index),
            partB=pod,
            attachPointsA="3",
            attachPointsB="0",
        )
        ids.append(str(index))
        index += 1
    if args.max_parts and len(craft.parts) + len(ids) > args.max_parts:
        raise ValueError("Protected geometry exceeds total part limit")
    body.set("partIds", ",".join([body.get("partIds").rstrip(","), *ids]))
    root.set("name", args.out.stem)
    root.set("parent", "")
    combined = Craft(args.out, root)
    for key, bound, op in zip(
        ("initialBoundsMin", "initialBoundsMax"),
        combined.bounds(),
        (np.minimum, np.maximum),
    ):
        if root.get(key):
            bound = op(bound, [float(x) for x in root.get(key).split(",")])
        root.set(key, fmt(bound))
    check_graph(root)
    with tempfile.TemporaryDirectory() as folder:
        staged = Path(folder) / "candidate.xml"
        combined.save(staged)
        validate(staged)
        saved = Craft.load(staged)
        if len(saved.parts) != len(craft.parts) + len(ids):
            raise ValueError("Unexpected part count after serialization")
        if args.max_parts and len(saved.parts) > args.max_parts:
            raise ValueError("Serialized output exceeds part budget")
        for pid, part in craft.parts.items():
            if ET.tostring(part) != ET.tostring(saved.parts[pid]):
                raise ValueError(f"Template part changed: {pid}")
        data = staged.read_bytes()
    with args.out.open("xb") as out:
        out.write(data)
    if args.out.read_bytes() != data:
        raise OSError("Output verification failed")
    return len(ids)


def export_obj(mesh, path):
    offset = 1
    with path.open("x", encoding="utf8") as out:
        for number, ((obj, group, material), v, f) in enumerate(mesh):
            out.write(f"o {obj or 'Mesh'}_{number}\n")
            out.write(f"g {group or 'default'}\n")
            out.write(f"usemtl {material or 'default'}\n")
            for point in v:
                out.write("v " + " ".join(map(str, point)) + "\n")
            for face in f + offset:
                out.write("f " + " ".join(map(str, face)) + "\n")
            offset += len(v)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("obj", type=Path)
    p.add_argument("-o", "--out", type=Path, required=True)
    p.add_argument("--template", type=Path, help="Base craft XML for direct conversion")
    limit = p.add_mutually_exclusive_group()
    limit.add_argument(
        "--max-parts", type=int, help="Hard limit including all template parts"
    )
    p.add_argument(
        "--translate", nargs=3, type=float, default=(0, 0, 0), metavar=("X", "Y", "Z")
    )
    p.add_argument("--material", help="Palette index for new surfaces")
    limit.add_argument(
        "--target", type=int, help="Soft triangle budget before panel merging"
    )
    p.add_argument(
        "--relax-border",
        action="store_true",
        help="Allow boundary collapse (may open cracks)",
    )
    p.add_argument(
        "--protect",
        action="append",
        default=[],
        help="Keep an OBJ object at source resolution",
    )
    p.add_argument("--scale", type=float, default=1)
    p.add_argument("--thickness", type=float, default=0.01)
    p.add_argument("--primitives", action="store_true",
                   help="Replace closed rectangular lofts with one part before budgeting")
    args = p.parse_args()
    args.lofts = []
    if args.primitives and (not args.template or args.target):
        p.error("--primitives requires --template and does not accept --target")
    if args.material is not None and not args.template:
        p.error("Material requires --template")
    if not np.isfinite(args.translate).all():
        p.error("Invalid translation")
    if args.max_parts is not None and args.max_parts < 1:
        p.error("--max-parts must be positive")
    if args.out.exists() or args.out.suffix.lower() != (
        ".xml" if args.template else ".obj"
    ):
        p.error("Use a NEW .xml with --template, or a NEW .obj without it")
    if (args.target is not None and args.target <= 0) or not all(
        math.isfinite(x) and x > 0 for x in (args.scale, args.thickness)
    ):
        p.error("Use positive finite parameters")
    try:
        points, batches = load_obj(args.obj)
        mesh = reduce_mesh(
            points * args.scale, batches, args.target, args.relax_border, args.protect
        )
        base_count = len(Craft.load(args.template).parts) if args.template else 0
        if args.primitives:
            from primitive_fit import rectangular_loft
            rest = []
            for names, v, f in mesh:
                fit = rectangular_loft(v[f]) if names[0] not in args.protect else None
                if fit is None:
                    rest.append((names, v, f))
                else:
                    args.lofts.append(fit)
            mesh = rest
        if args.max_parts:
            from panel_budget import simplify

            available = args.max_parts - base_count - len(args.lofts)
            if available < 0 or (available == 0 and mesh):
                raise ValueError("Template exhausts part budget")

            # Use exact trapezoid pairing first if it already meets the cap.
            def estimate(model):
                if not args.template:
                    return sum(len(f) for _, _, f in model)
                return sum(1 for _, v, f in model for _ in panels(v, f))

            if estimate(mesh) > available:
                mesh = simplify(mesh, available, args.protect, args.relax_border)
            needed = estimate(mesh)
            if needed > available:
                raise ValueError(
                    f"Cannot meet cap with protected geometry: {needed + base_count + len(args.lofts)} parts. No output written."
                )
        mesh = [(names, v + args.translate, f) for names, v, f in mesh]
        start = sum(len(f) for _, f in batches)
        count = sum(len(f) for _, _, f in mesh) + 12 * len(args.lofts)
        if args.template:
            added = export_xml(mesh, args)
        else:
            export_obj(mesh, args.out)
            added = count
        print(
            json.dumps(
                {
                    "input_triangles": start,
                    "output_triangles": count,
                    "components": len(mesh) + len(args.lofts),
                    "lofts": len(args.lofts),
                    "panels": added,
                    "total": base_count + added,
                    "merged": count - added,
                    "target_met": args.target is None or count <= args.target,
                }
            )
        )
    except ImportError:
        p.error(
            "Install optional mesh dependencies: python -m pip install -r requirements-mesh.txt"
        )
    except (ValueError, KeyError, OSError, StopIteration, ET.ParseError) as exc:
        p.error(str(exc) or "Missing command pod body")
    return 0
