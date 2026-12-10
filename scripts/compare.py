# Compares two Extract dumps of the same mod (say, the released pak vs a fresh rebuild) and prints
# every difference that could matter in game. Pure noise (GUIDs of new packages, cooked byte sizes,
# float jitter below 0.01) is ignored.
#
#   python compare.py <extract dir A> <extract dir B> <ModName>
import json, os, sys

A, B, MOD = sys.argv[1], sys.argv[2], sys.argv[3]
IGNORE = {"Guid", "LightingGuid", "VariableGuid", "AssociatedGuid", "SerializedSize", "LightmapUVDensity",
          "AssetImportData", "ThumbnailInfo", "NavCollision", "SourceModels", "bHasNavigationData",
          "SkeletalBodySetup", "ElementCount", "ConvexMeshes", "TriMeshGeometries", "BodySetupGuid",
          "BlueprintGuid", "LightMapResolution", "PackageGuid", "Bounds", "CachedMeshData",
          "ExpressionGUID", "LocalUVDensities"}


def load(root, rel):
    p = os.path.join(root, "json", "Osta", "Content", "Mods", MOD, rel)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def files(root):
    base = os.path.join(root, "json", "Osta", "Content", "Mods", MOD)
    out = set()
    for d, _, fs in os.walk(base):
        for f in fs:
            if f.endswith(".json") and not f.endswith(".refs.json"):
                out.add(os.path.relpath(os.path.join(d, f), base))
    return out


NODE_KEYS = {"ChildNodes", "RootNodes", "AllNodes", "ComponentTemplate", "Outer", "Template"}


def exports(data):
    """Exports keyed by something stable, properties only. SCS_Node_12 vs SCS_Node_7 just reflects the
    order components were created in, so nodes are keyed by their variable name instead, and the
    node-to-node links (which carry those numbers) are left to the parent names in each node."""
    out = {}
    for e in data or []:
        p = {k: v for k, v in e.get("Properties", {}).items() if k not in NODE_KEYS}
        key = e.get("Name")
        if e.get("Type") == "SCS_Node":
            key = "node:" + str(p.get("InternalVariableName"))
        elif e.get("Type") == "NavCollision":
            key = "NavCollision"
        out[key] = {"Type": e.get("Type"), "Properties": p}
    return out


def refs_by_owner(data, raw):
    """refs.json is keyed by export name too; remap SCS nodes the same way and drop node links."""
    if data is None:
        return None
    names = {e.get("Name"): "node:" + str(e.get("Properties", {}).get("InternalVariableName"))
             for e in (raw or []) if e.get("Type") == "SCS_Node"}
    out = {}
    for k, v in data.items():
        if isinstance(v, dict):
            v = {kk: vv for kk, vv in v.items() if kk not in NODE_KEYS}
        out[names.get(k, "NavCollision" if k.startswith("NavCollision") else k)] = v
    return out


def diff(a, b, path, out):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k in IGNORE:
                continue
            if k not in a:
                out.append("%s.%s only in new: %s" % (path, k, short(b[k])))
            elif k not in b:
                out.append("%s.%s missing in new (was %s)" % (path, k, short(a[k])))
            else:
                diff(a[k], b[k], path + "." + k, out)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append("%s: %d items -> %d" % (path, len(a), len(b)))
        for i, (x, y) in enumerate(zip(a, b)):
            diff(x, y, "%s[%d]" % (path, i), out)
    elif isinstance(a, float) or isinstance(b, float):
        try:
            if abs(float(a) - float(b)) > 0.01:
                out.append("%s: %s -> %s" % (path, a, b))
        except (TypeError, ValueError):
            out.append("%s: %s -> %s" % (path, short(a), short(b)))
    elif a != b:
        out.append("%s: %s -> %s" % (path, short(a), short(b)))


def short(v):
    s = json.dumps(v, ensure_ascii=False)
    return s if len(s) < 120 else s[:117] + "..."


def summary(root):
    rows = {}
    with open(os.path.join(root, "summary.txt"), encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if ("/Mods/" + MOD + "/") in line and line.split(" ", 1)[0] in ("MESH", "SECTIONS", "BP"):
                key = line.split(" ", 2)[:2]
                rows[" ".join(key)] = line
    return rows


total = 0
sa, sb = summary(A), summary(B)
for k in sorted(set(sa) | set(sb)):
    if sa.get(k) != sb.get(k):
        total += 1
        print("SUMMARY", k, "\n   was", sa.get(k), "\n   now", sb.get(k))

fa, fb = files(A), files(B)
for rel in sorted(fa - fb):
    total += 1; print("MISSING", rel)
for rel in sorted(fb - fa):
    print("EXTRA  ", rel)
for rel in sorted(fa & fb):
    out = []
    name = rel[:-5]
    ja, jb = load(A, rel), load(B, rel)
    diff(exports(ja), exports(jb), name, out)
    diff(refs_by_owner(load(A, name + ".refs.json"), ja), refs_by_owner(load(B, name + ".refs.json"), jb), name + " refs", out)
    for line in out:
        total += 1
        print("DIFF   ", line)
print("\n%d difference(s)" % total)
