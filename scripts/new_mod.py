# Starts a new mod from scratch: a working pickup item you can build, install and find in a shop,
# ready to be renamed and reshaped into whatever you actually want.
#
#   python new_mod.py <ModName> <target folder> <chunk id> <first save id>
import json, os, shutil, struct, sys

NAME, DIR, CHUNK, FIRST_ID = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TPL = os.path.join(KIT, "templates", "NewMod")
ASSETS = NAME + "Assets"
ITEM = NAME + "Crate"


def box_glb(path, sx, sy, sz, slot):
    """A box in glTF units (meters, Y up). UV0 wraps each face, UV1 lays the six faces out in a 3x2
    grid so Unreal gets a clean lightmap channel without generating one."""
    hx, hy, hz = sx / 2, sy / 2, sz / 2
    faces = [((1, 0, 0), (0, 0, -1)), ((-1, 0, 0), (0, 0, 1)), ((0, 1, 0), (1, 0, 0)),
             ((0, -1, 0), (1, 0, 0)), ((0, 0, 1), (1, 0, 0)), ((0, 0, -1), (-1, 0, 0))]
    pos, nrm, uv0, uv1, idx = [], [], [], [], []
    for f, (n, u) in enumerate(faces):
        v = (n[1] * u[2] - n[2] * u[1], n[2] * u[0] - n[0] * u[2], n[0] * u[1] - n[1] * u[0])
        base = len(pos)
        gx, gy = f % 3, f // 3
        for cu, cv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            p = [n[i] + u[i] * cu + v[i] * cv for i in range(3)]
            pos.append((p[0] * hx, p[1] * hy, p[2] * hz))
            nrm.append(n)
            uv0.append(((cu + 1) / 2, (1 - cv) / 2))
            uv1.append(((gx + 0.05 + 0.9 * (cu + 1) / 2) / 3, (gy + 0.05 + 0.9 * (1 - cv) / 2) / 2))
        idx += [base, base + 1, base + 2, base, base + 2, base + 3]
    blob = b"".join(struct.pack("<3f", *p) for p in pos)
    o_n = len(blob); blob += b"".join(struct.pack("<3f", *p) for p in nrm)
    o_u0 = len(blob); blob += b"".join(struct.pack("<2f", *p) for p in uv0)
    o_u1 = len(blob); blob += b"".join(struct.pack("<2f", *p) for p in uv1)
    o_i = len(blob); blob += b"".join(struct.pack("<H", i) for i in idx)
    blob += b"\0" * ((4 - len(blob) % 4) % 4)
    nv = len(pos)
    views = [(0, o_n, 34962), (o_n, o_u0 - o_n, 34962), (o_u0, o_u1 - o_u0, 34962), (o_u1, o_i - o_u1, 34962), (o_i, len(idx) * 2, 34963)]
    j = {"asset": {"version": "2.0", "generator": "Osta Mod Kit"}, "scene": 0, "scenes": [{"nodes": [0]}],
         "nodes": [{"mesh": 0, "name": "SM_" + ITEM}],
         "materials": [{"name": slot, "pbrMetallicRoughness": {"baseColorFactor": [0.6, 0.45, 0.3, 1], "metallicFactor": 0, "roughnessFactor": 0.9}}],
         "meshes": [{"name": "SM_" + ITEM, "primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2, "TEXCOORD_1": 3},
                                                          "indices": 4, "material": 0}]}],
         "buffers": [{"byteLength": len(blob)}],
         "bufferViews": [{"buffer": 0, "byteOffset": o, "byteLength": l, "target": t} for o, l, t in views],
         "accessors": [{"bufferView": 0, "componentType": 5126, "count": nv, "type": "VEC3", "min": [-hx, -hy, -hz], "max": [hx, hy, hz]},
                       {"bufferView": 1, "componentType": 5126, "count": nv, "type": "VEC3"},
                       {"bufferView": 2, "componentType": 5126, "count": nv, "type": "VEC2"},
                       {"bufferView": 3, "componentType": 5126, "count": nv, "type": "VEC2"},
                       {"bufferView": 4, "componentType": 5123, "count": len(idx), "type": "SCALAR"}]}
    js = json.dumps(j, separators=(",", ":")).encode()
    js += b" " * ((4 - len(js) % 4) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(blob)))
        f.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
        f.write(struct.pack("<II", len(blob), 0x004E4942) + blob)


def fill(text):
    return (text.replace("{{NAME}}", NAME).replace("{{ASSETS}}", ASSETS).replace("{{ITEM}}", ITEM)
                .replace("{{ID}}", str(FIRST_ID)).replace("{{CHUNK}}", str(CHUNK)))


if os.path.exists(DIR) and os.listdir(DIR):
    sys.exit("Folder is not empty: " + DIR)
# templates/NewMod mirrors the layout of a finished mod; names in {{...}} get filled in
for root, dirs, files in os.walk(TPL):
    rel = os.path.relpath(root, TPL)
    out_root = os.path.join(DIR, fill(rel.replace("ModName", NAME))) if rel != "." else DIR
    os.makedirs(out_root, exist_ok=True)
    for f in files:
        with open(os.path.join(root, f), encoding="utf-8") as fi:
            text = fi.read()
        with open(os.path.join(out_root, fill(f)), "w", encoding="utf-8", newline="\n") as fo:
            fo.write(fill(text))
shutil.copytree(os.path.join(KIT, "lua", "osta"), os.path.join(DIR, "mod", NAME, "osta"))
os.makedirs(os.path.join(DIR, "ue", "source", "meshes"), exist_ok=True)
box_glb(os.path.join(DIR, "ue", "source", "meshes", "SM_" + ITEM + ".glb"), 0.40, 0.30, 0.30, "Wood")
print("Created " + DIR)
