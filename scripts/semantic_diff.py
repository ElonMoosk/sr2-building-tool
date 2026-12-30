"""XML comparison keyed by part ID and connection endpoints, preserving program order."""
from collections import Counter
import json
import xml.etree.ElementTree as ET


def changes(old, new):
    result = []

    def record(path, before, after):
        if before != after:
            result.append({"path": path, "before": before, "after": after})

    def raw(node):
        return ET.tostring(node, encoding="unicode") if node is not None else None

    def parts(node):
        index = {}
        for part in node.findall("Part"):
            key = part.get("id")
            if not key or key in index:
                raise ValueError(f"Missing or duplicate part ID: {key}")
            index[key] = part
        return index

    def compare(a, b, path):
        if a is None or b is None or a.tag != b.tag:
            record(path, raw(a), raw(b))
            return
        for key in sorted(set(a.keys()) | set(b.keys())):
            record(path + "/@" + key, a.get(key), b.get(key))
        for field in ("text", "tail"):
            x, y = getattr(a, field), getattr(b, field)
            record(path + "/#" + field, x if x and x.strip() else None,
                   y if y and y.strip() else None)
        left, right = list(a), list(b)
        if a.tag == "Parts" and path.startswith("/Craft/Assembly["):
            first, second = parts(a), parts(b)
            for key in sorted(first.keys() | second.keys()):
                compare(first.get(key), second.get(key), f"{path}/Part[id={key}]")
            left, right = ([p for p in group if p.tag != "Part"] for group in (left, right))
        elif a.tag == "Connections" and path.startswith("/Craft/Assembly["):
            # Unordered multiset. Keep duplicates, attachment IDs and all nested data.
            def canonical(p):
                if not len(p) and not (p.text or "").strip():
                    return ET.tostring(ET.Element(p.tag, dict(sorted(p.items()))),
                                       encoding="unicode")
                return ET.canonicalize(raw(p), strip_text=True)

            def links(group):
                return Counter(canonical(p) for p in group if p.tag == "Connection")
            first, second = links(left), links(right)
            for key in sorted(first.keys() | second.keys()):
                if first[key] != second[key]:
                    record(path + "/Connection", {"xml": key, "count": first[key]},
                           {"xml": key, "count": second[key]})
            left, right = ([p for p in group if p.tag != "Connection"] for group in (left, right))
        for i in range(max(len(left), len(right))):
            x = left[i] if i < len(left) else None
            y = right[i] if i < len(right) else None
            tag = x.tag if x is not None else y.tag
            compare(x, y, f"{path}/{tag}[{i+1}]")

    compare(old.root, new.root, "/Craft")
    return result


def report(a, b, as_json=False):
    rows = changes(a, b)
    counts = {k: [len(getattr(c, k)) for c in (a, b)]
              for k in ("parts", "connections", "bodies")}
    if as_json:
        print(json.dumps({"counts": counts, "changes": rows}, ensure_ascii=False))
    else:
        for key, (old, new) in counts.items():
            print(f"{key}: {old} -> {new}")
        print(f"Changes: {len(rows)}")
        for row in rows[:50]:
            print(row["path"], str(row["before"])[:240], "->", str(row["after"])[:240])
        if len(rows) > 50 or any(len(str(v)) > 240 for r in rows for v in r.values()):
            print("Truncated. Use --json for full details.")
    return 0
