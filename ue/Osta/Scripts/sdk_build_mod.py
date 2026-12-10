# Turns a mod's ue/manifest.json into real editor assets under /Game/Mods/<Mod>.
#
# The manifest is the source of truth: this script wipes the mod folder and rebuilds everything
# from scratch, so never hand-edit assets in the editor and expect them to survive a rebuild.
# Edit the manifest (or the .glb/.png it points at) and run the build again instead.
#
# Order matters a little: textures -> materials -> meshes -> blueprints, because each step
# points at the previous one. Blueprints are built in manifest order, so a blueprint that lists
# other classes (the ZIS-5 handbook) must come after them.
import json, os
import unreal

EAL = unreal.EditorAssetLibrary
AT = unreal.AssetToolsHelpers.get_asset_tools()
BPL = unreal.BlueprintEditorLibrary
MEL = unreal.MaterialEditingLibrary
LT = unreal.LarpToolsLibrary

MANIFEST = os.environ["SDK_MANIFEST"]
SRC = os.path.dirname(MANIFEST)
with open(MANIFEST, encoding="utf-8") as f:
    M = json.load(f)
ROOT = "/Game/Mods/" + M["mod"]
problems = []


def log(msg):
    unreal.log("SDK_ " + msg)


def warn(msg):
    problems.append(msg)
    unreal.log_warning("SDK_ WARN " + msg)


def asset_path(folder, name):
    return ROOT + ("/" + folder if folder else "") + "/" + name


def obj(path):
    """'/Game/X/Y.Y' or '/Game/X/Y.Y_C' -> loaded object (class for _C). None stays None."""
    if not path:
        return None
    if path.endswith("_C"):
        return unreal.load_class(None, path) or BPL.generated_class(unreal.load_asset(path.rsplit(".", 1)[0]))
    o = unreal.load_object(None, path)
    if o is None:
        warn("missing asset " + path)
    return o


def vec(v):
    if isinstance(v, dict):
        return unreal.Vector(v.get("X", 0.0), v.get("Y", 0.0), v.get("Z", 0.0))
    return unreal.Vector(*v)


def import_file(src, folder, name):
    """Imports one file and deletes anything extra the importer made on the side (materials, textures)."""
    dest = asset_path(folder, name)
    before = set(EAL.list_assets(ROOT, recursive=True))
    t = unreal.AssetImportTask()
    t.filename, t.destination_path, t.destination_name = os.path.join(SRC, src), ROOT + "/" + folder, name
    t.automated, t.replace_existing, t.save = True, True, True
    AT.import_asset_tasks([t])
    for a in set(EAL.list_assets(ROOT, recursive=True)) - before:
        p = a.split(".")[0]
        if p != dest:
            EAL.delete_asset(p)
    asset = unreal.load_asset(dest)
    if asset is None:
        raise RuntimeError("import failed: " + src)
    return asset


# textures and materials ---------------------------------------------------------------------

def build_texture(t):
    tex = import_file(t["file"], t["folder"], t["name"])
    tex.set_editor_property("srgb", t.get("srgb", True))
    EAL.save_loaded_asset(tex)


def build_material(m):
    path = asset_path(m["folder"], m["name"])
    mi = AT.create_asset(m["name"], ROOT + "/" + m["folder"], unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    MEL.set_material_instance_parent(mi, obj(m["parent"]))
    # The library setter refuses to work in a headless editor, so write the parameter list directly.
    tex_values = []
    for p, tex in m.get("textures", {}).items():
        v = unreal.TextureParameterValue()
        v.set_editor_property("parameter_info", unreal.MaterialParameterInfo(name=p))
        v.set_editor_property("parameter_value", obj(tex))
        tex_values.append(v)
    mi.set_editor_property("texture_parameter_values", tex_values)
    # base property overrides only kick in with their bOverride_ flag set, so the manifest lists
    # both, e.g. {"bOverride_OpacityMaskClipValue": true, "OpacityMaskClipValue": 0.5}
    ov = m.get("overrides", {})
    if ov:
        bo = mi.get_editor_property("base_property_overrides")
        snake = {"OpacityMaskClipValue": "opacity_mask_clip_value", "BlendMode": "blend_mode",
                 "TwoSided": "two_sided", "ShadingModel": "shading_model", "DitheredLODTransition": "dithered_lod_transition"}
        for k, v in ov.items():
            flag = k.startswith("bOverride_")
            name = snake.get(k[10:] if flag else k)
            if not name:
                warn("%s: override %s not supported" % (m["name"], k))
                continue
            try:
                bo.set_editor_property(("override_" + name) if flag else name, v)
            except Exception as e:
                warn("%s: override %s: %s" % (m["name"], k, e))
        mi.set_editor_property("base_property_overrides", bo)
    MEL.update_material_instance(mi)
    for p, v in m.get("scalars", {}).items():
        MEL.set_material_instance_scalar_parameter_value(mi, p, v)
    for p, v in m.get("vectors", {}).items():
        MEL.set_material_instance_vector_parameter_value(mi, p, unreal.LinearColor(v["R"], v["G"], v["B"], v.get("A", 1.0)))
    EAL.save_asset(path, only_if_is_dirty=False)


# meshes -------------------------------------------------------------------------------------

def build_mesh(m):
    sm = import_file(m["file"], m["folder"], m["name"])
    # the subsystem does not exist in a commandlet; the older library does the same job
    ses = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem) or unreal.EditorStaticMeshLibrary
    # the glb already carries normals, tangents and the lightmap UV, so keep them as they are
    bs = ses.get_lod_build_settings(sm, 0)
    bs.set_editor_property("recompute_normals", False)
    bs.set_editor_property("recompute_tangents", False)
    bs.set_editor_property("generate_lightmap_u_vs", False)
    ses.set_lod_build_settings(sm, 0, bs)
    sm.set_editor_property("light_map_coordinate_index", m.get("lightmap_index", 1))
    # Interchange turns Nanite on by default. The game then renders the Nanite fallback, a mesh
    # decimated to a fraction of the triangles, so mods always ship classic meshes.
    ns = sm.get_editor_property("nanite_settings")
    ns.set_editor_property("enabled", False)
    sm.set_editor_property("nanite_settings", ns)

    # slots: match by name, so reordering slots in Blender does not scramble the paint
    slots = list(sm.get_editor_property("static_materials"))
    wanted = {s["name"]: s["material"] for s in m["slots"]}
    got = [str(s.get_editor_property("material_slot_name")) for s in slots]
    if got != [s["name"] for s in m["slots"]]:
        warn("%s: slots %s, manifest says %s" % (m["name"], got, [s["name"] for s in m["slots"]]))
    for s in slots:
        n = str(s.get_editor_property("material_slot_name"))
        s.set_editor_property("material_interface", obj(wanted.get(n)))
    sm.set_editor_property("static_materials", slots)

    c = m.get("collision", {})
    hulls = [p for h in c.get("hulls", []) for p in h]
    LT.set_simple_collision(sm, [vec(p) for p in hulls], [len(h) for h in c.get("hulls", [])],
                            [vec(b["center"]) for b in c.get("boxes", [])], [vec(b["size"]) for b in c.get("boxes", [])],
                            [unreal.Rotator(pitch=b["rotation"][0], yaw=b["rotation"][1], roll=b["rotation"][2]) for b in c.get("boxes", [])],
                            c.get("trace", 0))
    if c.get("spheres") or c.get("capsules"):
        LT.add_round_collision(sm, [vec(s["center"]) for s in c.get("spheres", [])], [s["radius"] for s in c.get("spheres", [])],
                               [vec(s["center"]) for s in c.get("capsules", [])],
                               [unreal.Rotator(pitch=s["rotation"][0], yaw=s["rotation"][1], roll=s["rotation"][2]) for s in c.get("capsules", [])],
                               [s["radius"] for s in c.get("capsules", [])], [s["length"] for s in c.get("capsules", [])])

    # a cheap sanity check that units and axes survived the trip through glTF
    chk = m.get("check_bounds")
    if chk:
        b = sm.get_bounds()
        o, e = b.origin, b.box_extent
        d = max(abs(o.x - chk["origin"][0]), abs(o.y - chk["origin"][1]), abs(o.z - chk["origin"][2]),
                abs(e.x - chk["extent"][0]), abs(e.y - chk["extent"][1]), abs(e.z - chk["extent"][2]))
        if d > 0.5:
            warn("%s: bounds off by %.2f cm (got o=%s e=%s, want o=%s e=%s)" % (m["name"], d, o, e, chk["origin"], chk["extent"]))
    EAL.save_loaded_asset(sm)
    log("mesh %s %s" % (m["name"], LT.describe_collision(sm)))


# blueprints ---------------------------------------------------------------------------------

def body_instance_text(bi):
    """CUE4Parse's BodyInstance dict -> the text form UE's ImportText understands."""
    parts = []
    if "ObjectType" in bi:
        parts.append("ObjectType=%s" % bi["ObjectType"])
    if "CollisionEnabled" in bi:
        parts.append("CollisionEnabled=%s" % bi["CollisionEnabled"].split("::")[-1])
    if "CollisionProfileName" in bi:
        parts.append('CollisionProfileName="%s"' % bi["CollisionProfileName"])
    resp = bi.get("CollisionResponses", {}).get("ResponseArray")
    if resp:
        parts.append("CollisionResponses=(ResponseArray=(%s))" % ",".join('(Channel="%s",Response=%s)' % (r["Channel"], r["Response"]) for r in resp))
    return "(" + ",".join(parts) + ")"


def apply_component(comp, props, where):
    for k, v in props.items():
        if k == "StaticMesh":
            comp.set_editor_property("static_mesh", obj(v))
        elif k == "OverrideMaterials":
            comp.set_editor_property("override_materials", [obj(x) for x in v])
        elif k == "RelativeLocation":
            comp.set_editor_property("relative_location", vec(v))
        elif k == "RelativeRotation":
            comp.set_editor_property("relative_rotation", unreal.Rotator(pitch=v.get("Pitch", 0), yaw=v.get("Yaw", 0), roll=v.get("Roll", 0)))
        elif k == "RelativeScale3D":
            comp.set_editor_property("relative_scale3d", vec(v))
        elif k == "bVisible":
            comp.set_editor_property("visible", v)
        elif k == "ComponentTags":
            comp.set_editor_property("component_tags", [unreal.Name(t) for t in v])
        elif k == "BodyInstance":
            if not LT.set_property_from_text(comp, "BodyInstance", body_instance_text(v)):
                warn("%s: BodyInstance not applied" % where)
        else:
            warn("%s: unknown component property %s" % (where, k))


def default_value(v):
    if isinstance(v, str) and v.startswith(("/Game/", "/Script/", "/Engine/")):
        return obj(v)
    if isinstance(v, list):
        return [default_value(x) for x in v]
    if isinstance(v, dict) and ("Translation" in v or "Rotation" in v):
        t = unreal.Transform()
        r, tr, sc = v.get("Rotation", {}), v.get("Translation", {}), v.get("Scale3D", {"X": 1, "Y": 1, "Z": 1})
        t.set_editor_property("rotation", unreal.Quat(r.get("X", 0), r.get("Y", 0), r.get("Z", 0), r.get("W", 1)))
        t.set_editor_property("translation", vec(tr))
        t.set_editor_property("scale3d", vec(sc))
        return t
    return v


def parent_class(p):
    if p.startswith("/Script/"):
        return unreal.load_class(None, p)
    return BPL.generated_class(unreal.load_asset(p))


def parents_first(comps):
    """A component can only attach to one that already exists, so hinges go before their doors."""
    names = {c["name"] for c in comps}
    done, out = set(), []
    while len(out) < len(comps):
        ready = [c for c in comps if c["name"] not in done and (c.get("parent") not in names or c.get("parent") in done)]
        if not ready:
            raise RuntimeError("component parent loop: " + ", ".join(c["name"] for c in comps if c["name"] not in done))
        for c in ready:
            done.add(c["name"])
            out.append(c)
    return out


def set_default(cdo, k, v):
    if isinstance(v, list) and v and isinstance(v[0], str) and v[0].startswith("/"):
        # arrays of object references: Python will not convert them, UE's text import will
        if not LT.set_property_from_text(cdo, k, "(" + ",".join('"%s"' % x for x in v) + ")"):
            raise RuntimeError("text import refused")
        return
    cdo.set_editor_property(k, default_value(v))


def build_blueprint(b):
    path = asset_path(b["folder"], b["name"])
    bp = BPL.create_blueprint_asset_with_parent(path, parent_class(b["parent"]))
    for var, props in b.get("inherited", {}).items():
        comp = LT.get_inherited_component_override(bp, var)
        if comp is None:
            warn("%s: parent has no component %s" % (b["name"], var))
            continue
        apply_component(comp, props, b["name"] + "." + var)
    for c in parents_first(b.get("components", [])):
        comp = LT.add_scs_component(bp, getattr(unreal, c["class"]), c["name"], c.get("parent") or "None")
        if comp is None:
            warn("%s: could not add component %s" % (b["name"], c["name"]))
            continue
        if c.get("guid"):
            LT.set_scs_node_guid(bp, c["name"], c["guid"])
        apply_component(comp, c.get("props", {}), b["name"] + "." + c["name"])
    BPL.compile_blueprint(bp)
    cdo = unreal.get_default_object(BPL.generated_class(bp))
    for k, v in b.get("defaults", {}).items():
        try:
            set_default(cdo, k, v)
        except Exception as e:
            warn("%s: default %s not set (%s)" % (b["name"], k, e))
    EAL.save_asset(path, only_if_is_dirty=False)


def build_label():
    """Everything under /Game/Mods/<Mod> goes to its own pak chunk, which becomes LogicMods/<Mod>.pak."""
    # The asset manager keys labels by asset name alone, so every mod needs its own label name:
    # two labels called the same would silently merge and one mod would land in the other's pak.
    label = "ChunkLabel_" + M["mod"]
    f = unreal.DataAssetFactory()
    f.set_editor_property("data_asset_class", unreal.PrimaryAssetLabel)
    a = AT.create_asset(label, ROOT, unreal.PrimaryAssetLabel, f)
    r = a.get_editor_property("rules")
    r.set_editor_property("chunk_id", M["chunk"])
    r.set_editor_property("priority", M["chunk"])
    r.set_editor_property("cook_rule", unreal.PrimaryAssetCookRule.ALWAYS_COOK)
    r.set_editor_property("apply_recursively", False)
    a.set_editor_property("rules", r)
    a.set_editor_property("label_assets_in_my_directory", True)
    EAL.save_asset(ROOT + "/" + label, only_if_is_dirty=False)


def refers_to_mod_classes(b):
    return ROOT + "/" in json.dumps(b.get("defaults", {})) and "_C" in json.dumps(b.get("defaults", {}))


def main():
    if EAL.does_directory_exist(ROOT):
        EAL.delete_directory(ROOT)
    # blueprints whose defaults list other mod classes (the handbook) wait until those exist
    bps = sorted(M.get("blueprints", []), key=refers_to_mod_classes)
    steps = [("texture", build_texture, M.get("textures", [])), ("material", build_material, M.get("materials", [])),
             ("mesh", build_mesh, M.get("meshes", [])), ("blueprint", build_blueprint, bps)]
    for kind, fn, items in steps:
        for it in items:
            try:
                fn(it)
            except Exception as e:
                warn("%s %s failed: %s" % (kind, it.get("name"), e))
        log("%d %s(s) done" % (len(items), kind))
    build_label()
    EAL.save_directory(ROOT, only_if_is_dirty=False, recursive=True)
    log("%s %s with %d problem(s)" % ("OK" if not problems else "DONE", M["mod"], len(problems)))


main()
