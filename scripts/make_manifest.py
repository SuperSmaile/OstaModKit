# Builds a mod's editable source (ue/manifest.json + ue/source/...) from what tools/Extract dumped
# out of its cooked pak. Run once per mod to recover lost sources; afterwards edit the manifest by hand.
#
#   python make_manifest.py <extract dir> <ModName e.g. ZIS5Assets> <chunk id> <out dir (mod repo)/ue>
import json, os, re, shutil, struct, sys

EXTRACT, MOD, CHUNK, OUT = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
JSON_DIR = os.path.join(EXTRACT, "json", "Osta", "Content", "Mods", MOD)
ASSETS = os.path.join(EXTRACT, "assets", "Osta", "Content", "Mods", MOD)
ROOT = "/Game/Mods/" + MOD
TRACE = {"CTF_UseDefault": 0, "CTF_UseSimpleAndComplex": 1, "CTF_UseSimpleAsComplex": 2, "CTF_UseComplexAsSimple": 3}

def load(rel):
    with open(os.path.join(JSON_DIR, rel), encoding="utf-8") as f:
        return json.load(f)

def norm_ref(p):
    """'/Game/Materials/OliveGreen.<export 7355..>' -> '/Game/Materials/OliveGreen.OliveGreen'; '' -> None"""
    if not p:
        return None
    m = re.match(r"^(.*?)\.<export [0-9A-F]+>$", p)
    if m:
        pkg = m.group(1)
        return pkg + "." + pkg.rsplit("/", 1)[1]
    return p

summary = open(os.path.join(EXTRACT, "summary.txt"), encoding="utf-8").read().splitlines()
mesh_slots, bp_super, sections = {}, {}, {}
for line in summary:
    if line.startswith("MESH " + ROOT + "/"):
        path, rest = line[5:].split(" mats=", 1)
        slots = []
        for s in rest.strip("[]").split(", "):
            if not s:
                continue
            n, _, mat = s.partition("=")
            slots.append({"name": n, "material": norm_ref(mat)})
        mesh_slots[path.split(".")[0]] = slots
    elif line.startswith("BP " + ROOT + "/"):
        path, sup = line[3:].split(" super=", 1)
        sup = norm_ref(sup) or ""
        bp_super[path.split(".")[0]] = sup.split(".")[0] if sup.startswith("/Game/") else sup
    elif line.startswith("SECTIONS " + ROOT + "/"):
        parts = line.split()
        sections[parts[1].split(".")[0]] = {"uvs": int(parts[2][4:]), "count": len(parts) - 4}

os.makedirs(os.path.join(OUT, "source", "meshes"), exist_ok=True)
os.makedirs(os.path.join(OUT, "source", "textures"), exist_ok=True)

def fix_glb(src, dst, slot_names, uvs):
    """CUE4Parse writes one glTF material per resolved UE material, so meshes that use game materials
    come out with every section on one 'None' material. Rename/split them back to the slot names
    (section i uses slot i, checked by Extract's SECTIONS line), keep only the real UV sets."""
    b = open(src, "rb").read()
    jlen = struct.unpack_from("<I", b, 12)[0]
    j = json.loads(b[20:20 + jlen])
    binchunk = b[20 + jlen:]
    j["materials"] = [{"name": n, "pbrMetallicRoughness": {"baseColorFactor": [0.8, 0.8, 0.8, 1], "metallicFactor": 0, "roughnessFactor": 0.8}} for n in slot_names]
    for mesh in j["meshes"]:
        for i, p in enumerate(mesh["primitives"]):
            p["material"] = min(i, len(slot_names) - 1)
            for k in list(p["attributes"]):
                if (k.startswith("TEXCOORD_") and int(k[9:]) >= uvs) or k.startswith("_UE_"):
                    del p["attributes"][k]
    for t in ("textures", "images", "samplers"):
        j.pop(t, None)
    js = json.dumps(j, separators=(",", ":")).encode()
    js += b" " * ((4 - len(js) % 4) % 4)
    out = struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + len(binchunk)) + struct.pack("<II", len(js), 0x4E4F534A) + js + binchunk
    open(dst, "wb").write(out)
    return len(mesh["primitives"])

def vec(d):
    return [d.get("X", 0.0), d.get("Y", 0.0), d.get("Z", 0.0)]

manifest = {"mod": MOD, "chunk": CHUNK, "textures": [], "materials": [], "meshes": [], "blueprints": []}
warnings = []

# textures
for f in sorted(os.listdir(os.path.join(JSON_DIR, "Textures"))) if os.path.isdir(os.path.join(JSON_DIR, "Textures")) else []:
    if not f.endswith(".json") or f.count(".") > 1:
        continue
    name = f[:-5]
    shutil.copyfile(os.path.join(ASSETS, "Textures", name + ".png"), os.path.join(OUT, "source", "textures", name + ".png"))
    t = next(e for e in load("Textures/" + f) if e["Type"] == "Texture2D")
    p = t.get("Properties", {})
    manifest["textures"].append({"name": name, "folder": "Textures", "file": "source/textures/" + name + ".png",
                                 "srgb": p.get("SRGB", True), "compression": p.get("CompressionSettings", "TC_Default")})

# material instances
for f in sorted(os.listdir(os.path.join(JSON_DIR, "Materials"))) if os.path.isdir(os.path.join(JSON_DIR, "Materials")) else []:
    if not f.endswith(".json") or f.count(".") > 1:
        continue
    name = f[:-5]
    mi = next(e for e in load("Materials/" + f) if e["Type"] == "MaterialInstanceConstant")
    refs = load("Materials/" + name + ".refs.json").get(name, {})
    p = mi.get("Properties", {})
    tex = {}
    for tp in p.get("TextureParameterValues", []):
        tex[tp["ParameterInfo"]["Name"]] = tp["ParameterValue"]["ObjectPath"].rsplit(".", 1)[0] + "." + tp["ParameterValue"]["ObjectPath"].rsplit("/", 1)[1].split(".")[0]
    manifest["materials"].append({
        "name": name, "folder": "Materials", "parent": norm_ref(refs.get("Parent")),
        "textures": tex,
        "scalars": {sp["ParameterInfo"]["Name"]: sp["ParameterValue"] for sp in p.get("ScalarParameterValues", [])},
        "vectors": {vp["ParameterInfo"]["Name"]: vp["ParameterValue"] for vp in p.get("VectorParameterValues", [])},
        "overrides": p.get("BasePropertyOverrides", {})})

# meshes
for f in sorted(os.listdir(os.path.join(JSON_DIR, "Meshes"))):
    if not f.endswith(".json") or f.count(".") > 1:
        continue
    name = f[:-5]
    path = ROOT + "/Meshes/" + name
    data = load("Meshes/" + f)
    sm = next(e for e in data if e["Type"] == "StaticMesh")
    bs = next((e for e in data if e["Type"] == "BodySetup"), {"Properties": {}})
    slots = mesh_slots[path]
    sec = sections[path]
    if sec["count"] != len(slots):
        warnings.append(f"{name}: {sec['count']} sections vs {len(slots)} slots")
    n = fix_glb(os.path.join(ASSETS, "Meshes", name + ".glb"), os.path.join(OUT, "source", "meshes", name + ".glb"), [s["name"] for s in slots], sec["uvs"])
    agg = bs["Properties"].get("AggGeom", {})
    for k in ("TaperedCapsuleElems", "LevelSetElems", "SkinnedLevelSetElems"):
        if agg.get(k):
            warnings.append(f"{name}: {k} not supported, dropped")
    rot = lambda r: [r.get("Pitch", 0), r.get("Yaw", 0), r.get("Roll", 0)]
    col = {"trace": TRACE.get(bs["Properties"].get("CollisionTraceFlag", "CTF_UseDefault"), 0),
           "hulls": [[vec(v) for v in c.get("VertexData", [])] for c in agg.get("ConvexElems", [])],
           "boxes": [{"center": vec(b.get("Center", {})), "size": [b.get("X", 0), b.get("Y", 0), b.get("Z", 0)],
                      "rotation": [b.get("Rotation", {}).get("Pitch", 0), b.get("Rotation", {}).get("Yaw", 0), b.get("Rotation", {}).get("Roll", 0)]}
                     for b in agg.get("BoxElems", [])],
           "spheres": [{"center": vec(s.get("Center", {})), "radius": s.get("Radius", 0)} for s in agg.get("SphereElems", [])],
           "capsules": [{"center": vec(s.get("Center", {})), "rotation": rot(s.get("Rotation", {})), "radius": s.get("Radius", 0),
                         "length": s.get("Length", 0)} for s in agg.get("SphylElems", [])]}
    bounds = sm["Properties"].get("ExtendedBounds", {})
    manifest["meshes"].append({"name": name, "folder": "Meshes", "file": "source/meshes/" + name + ".glb", "slots": slots,
                               "lightmap_index": sm["Properties"].get("LightMapCoordinateIndex", 1),
                               "collision": col,
                               "check_bounds": {"origin": vec(bounds.get("Origin", {})), "extent": vec(bounds.get("BoxExtent", {}))}})

# blueprints
COMP_KEEP = {"StaticMesh", "OverrideMaterials", "RelativeLocation", "RelativeRotation", "RelativeScale3D", "bVisible", "ComponentTags", "BodyInstance"}

def comp_props(exp, refs):
    out = {}
    for k, v in exp.get("Properties", {}).items():
        if k not in COMP_KEEP:
            warnings.append(f"component {exp['Name']}: property {k} not handled, dropped")
            continue
        if k in refs:
            r = refs[k]
            v = [norm_ref(x) for x in r] if isinstance(r, list) else norm_ref(r)
        out[k] = v
    return out

for folder in ("Items", "Vehicles", ""):
    d = os.path.join(JSON_DIR, folder) if folder else JSON_DIR
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if not f.endswith(".json") or f.count(".") > 1:
            continue
        name = f[:-5]
        rel = (folder + "/" if folder else "") + f
        data = load(rel)
        if not any(e["Type"] == "BlueprintGeneratedClass" for e in data):
            continue
        refs = load(rel[:-5] + ".refs.json")
        byname = {e["Name"]: e for e in data}
        path = ROOT + "/" + (folder + "/" if folder else "") + name
        bp = {"name": name, "folder": folder, "parent": bp_super[path], "inherited": {}, "components": [], "defaults": {}}
        for e in data:
            if e["Type"] == "InheritableComponentHandler":
                for rec in e["Properties"]["Records"]:
                    tn = rec["ComponentTemplate"]["ObjectName"].split(":")[-1].rstrip("'")
                    bp["inherited"][rec["ComponentKey"]["SCSVariableName"]] = comp_props(byname[tn], refs.get(tn, {}))
        parent_of = {}
        for e in data:
            if e["Type"] == "SCS_Node":
                for child in refs.get(e["Name"], {}).get("ChildNodes", []):
                    parent_of[child.rsplit(".", 1)[1]] = e["Properties"]["InternalVariableName"]
        for e in data:
            if e["Type"] != "SCS_Node":
                continue
            p = e["Properties"]
            var = p["InternalVariableName"]
            if var == "DefaultSceneRoot":
                continue
            tn = p["ComponentTemplate"]["ObjectName"].split(":")[-1].rstrip("'")
            bp["components"].append({"name": var, "class": p["ComponentClass"]["ObjectName"].split("'")[1],
                                     "parent": p.get("ParentComponentOrVariableName") or parent_of.get(e["Name"]),
                                     "guid": p["VariableGuid"], "props": comp_props(byname[tn], refs.get(tn, {}))})
        bp["components"].sort(key=lambda c: c["name"])
        cdo = next((e for e in data if e["Name"].startswith("Default__")), None)
        if cdo:
            crefs = refs.get(cdo["Name"], {})
            for k, v in cdo.get("Properties", {}).items():
                if k in crefs:
                    r = crefs[k]
                    v = [norm_ref(x) for x in r] if isinstance(r, list) else norm_ref(r)
                bp["defaults"][k] = v
        manifest["blueprints"].append(bp)

with open(os.path.join(OUT, "manifest.json"), "w", encoding="utf-8") as fo:
    json.dump(manifest, fo, indent=1, ensure_ascii=False)
print(f"{MOD}: {len(manifest['meshes'])} meshes, {len(manifest['textures'])} textures, {len(manifest['materials'])} materials, {len(manifest['blueprints'])} blueprints")
for w in warnings:
    print("WARN", w)
