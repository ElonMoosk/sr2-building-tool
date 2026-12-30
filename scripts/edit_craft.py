#!/usr/bin/env python
"""载具编辑工具 —— 受控地修改存档，安全写入并验证。

用法::

    python edit_craft.py info "<存档路径>"
    python edit_craft.py diff "<旧路径>" "<新路径>"
    python edit_craft.py apply "<存档路径>" --script mod.py
    python edit_craft.py apply "<存档路径>" --script mod.py --backup-dir backups/

`--script` 指向一个 Python 文件，执行时提供变量 `craft`（Craft 实例）与 `helpers`，
脚本对 craft 的改动会在退出前被写回、备份、并回读校验。

编辑纪律（务必遵守）：
* 执行前脚本必须重新读取用户当前存档，核对修改时间与哈希；
  禁止直接运行旧生成脚本覆盖用户在游戏内的新修改。
* 修改前备份到工作目录，完成后写入目标存档并重新读取验证。
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import xml.etree.ElementTree as ET
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from craftlib import Craft, sha256_of  # noqa: E402


def cmd_info(path):
    c = Craft.load(path)
    s = c.summary()
    st = os.stat(path)
    print(f"文件      : {path}")
    print(f"名称      : {s['name']}")
    print(f"零件      : {s['parts']}   连接: {s['connections']}   "
          f"碰撞: {s['collisions']}   刚体: {s['bodies']}   转轴: {s['rotators']}")
    print(f"命令舱    : {s['active_command_pod']}")
    print(f"包围盒    : {s['bounds_min']}  ~  {s['bounds_max']}")
    print(f"大小      : {st.st_size:,} 字节")
    print(f"修改时间  : {__import__('datetime').datetime.fromtimestamp(st.st_mtime)}")
    print(f"SHA256    : {sha256_of(path)}")
    print(f"零件类型  : {s['part_types']}")
    return 0


def cmd_diff(old, new, as_json=False):
    from semantic_diff import report
    return report(Craft.load(old), Craft.load(new), as_json)


def validate(path):
    from audit_craft import audit, ERROR, WARN
    report = audit(path)
    errors = [item["message"] for item in report.items if item["level"] == ERROR]
    if errors:
        raise ValueError(f"audit: {len(errors)} errors: " + " | ".join(errors[:8]))
    print(f"audit: 0 errors, {report.count(WARN)} warnings")


def check_graph(root):
    if root.find("Assembly/Parts") is None or root.find("Assembly/Connections") is None:
        raise ValueError("missing Parts or Connections")
    ids=[x.get("id") for x in root.findall("Assembly/Parts/Part")]
    g={i:set() for i in ids}
    if not g or None in g or len(ids)!=len(g): raise ValueError("invalid IDs")
    for e in root.find("Assembly/Connections"):
        i,j=e.get("partA"),e.get("partB")
        if i==j: raise ValueError("self connection")
        if i not in g or j not in g: raise ValueError("unknown connection ID")
        g[i].add(j)
        g[j].add(i)
    seen=set()
    todo=[ids[0]]
    while todo:
        i=todo.pop()
        if i not in seen:
            seen.add(i)
            todo.extend(g[i]-seen)
    if len(seen)!=len(g): raise ValueError("disconnected")
    body=[i for b in root.findall("Assembly/Bodies/Body") for i in b.get("partIds","").split(",") if i]
    if body and sorted(body)!=sorted(ids): raise ValueError("Body IDs")
    for sl in root.findall(".//Symmetry//Slice"):
        for key in ("partIds","parts"):
            if set(sl.get(key,"").split(","))-set(g)-{""}: raise ValueError("slice IDs")

def cmd_apply(path, script, backup_dir, dry_run, expected):
    import time, tempfile

    target = Path(path)
    before_hash = sha256_of(target)
    before_mtime = os.stat(target).st_mtime
    print(f"修改前  SHA256={before_hash[:16]}…  mtime={before_mtime}")

    stamp=target.stat().st_mtime_ns
    if expected and expected.lower()!=before_hash.lower(): raise ValueError("baseline changed")
    if not dry_run:
        folder=Path(backup_dir or "backups").resolve()
        if folder.is_relative_to(target.resolve().parent): raise ValueError("use workspace backup folder")
        folder.mkdir(exist_ok=True,parents=True)
        b=folder/(target.stem+"-"+str(time.time_ns())+".xml")
        with b.open("xb") as f: f.write(target.read_bytes())
        if sha256_of(b)!=before_hash: raise ValueError("backup changed")
        print(b)
    craft = Craft.load(target)

    spec = importlib.util.spec_from_file_location("mod", script)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["mod"] = mod
    spec.loader.exec_module(mod)

    import craftlib
    helpers = craftlib
    if hasattr(mod, "main"):
        mod.main(craft, helpers)
    else:
        raise SystemExit(f"脚本 {script} 未定义 main(craft, helpers)")

    check_graph(craft.root)
    # Preview uses the same serialized candidate, without writing to the game folder.
    with tempfile.NamedTemporaryFile(dir=None if dry_run else target.parent,
                                     delete=False, suffix=".xml") as f:
        tmp = Path(f.name)
    try:
        craft.save(tmp)
        check_graph(Craft.load(tmp).root)
        validate(tmp)
        data=tmp.read_bytes()
        if sha256_of(target)!=before_hash or target.stat().st_mtime_ns!=stamp: raise ValueError("save changed")
        if dry_run: return 0
        os.replace(tmp,target)
        if target.read_bytes()!=data: raise IOError("readback")
        check_graph(Craft.load(target).root)
        print(sha256_of(target))
    finally: tmp.unlink(missing_ok=True)
    return 0

def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_info = sub.add_parser("info")
    p_info.add_argument("path")

    p_diff = sub.add_parser("diff")
    p_diff.add_argument("old")
    p_diff.add_argument("new")
    p_diff.add_argument("--json", action="store_true")

    p_apply = sub.add_parser("apply")
    p_apply.add_argument("path")
    p_apply.add_argument("--script", required=True)
    p_apply.add_argument("--backup-dir", default=None)
    p_apply.add_argument("--dry-run", action="store_true")

    p_apply.add_argument("--expect-sha256")
    a = ap.parse_args()
    try:
        return dispatch(a)
    except (ValueError, TypeError, OSError, KeyError, ET.ParseError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


def dispatch(a):
    if a.cmd == "info":
        return cmd_info(a.path)
    if a.cmd == "diff":
        return cmd_diff(a.old, a.new, a.json)
    return cmd_apply(a.path, a.script, a.backup_dir, a.dry_run, a.expect_sha256)


if __name__ == "__main__":
    sys.exit(main())
