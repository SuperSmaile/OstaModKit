// Mounts the game's IoStore paks plus the mod paks and dumps every package of the mods
// (/Game/Mods/...) to JSON; with "export" also writes meshes (glTF), textures (PNG) and sounds.
// usage: Extract <gamePaksDir> <modPaksDir> <outDir> [mappings.usmap] [export]
using CUE4Parse.Compression;
using CUE4Parse.FileProvider;
using CUE4Parse.MappingsProvider.Usmap;
using CUE4Parse.UE4.Versions;
using CUE4Parse.UE4.Assets.Exports.StaticMesh;
using CUE4Parse.UE4.Assets.Exports.SkeletalMesh;
using CUE4Parse.UE4.Assets.Exports.Texture;
using CUE4Parse.UE4.Assets.Exports.Sound;
using CUE4Parse_Conversion;
using CUE4Parse_Conversion.Options;
using Newtonsoft.Json;

var gameDir = args[0]; var modDir = args[1]; var outDir = Path.GetFullPath(args[2]);
var usmap = args.Skip(3).FirstOrDefault(a => a.EndsWith(".usmap"));
var doExport = args.Contains("export");

var oodle = Path.Combine(AppContext.BaseDirectory, OodleHelper.OODLE_NAME_CURRENT);
if (!File.Exists(oodle)) OodleHelper.DownloadOodleDll(ref oodle);
OodleHelper.Initialize(oodle);

var provider = new DefaultFileProvider(new DirectoryInfo(gameDir), new[] { new DirectoryInfo(modDir) },
    SearchOption.TopDirectoryOnly, new VersionContainer(EGame.GAME_UE5_5));
if (usmap != null) provider.MappingsContainer = new FileUsmapTypeMappingsProvider(usmap, StringComparer.OrdinalIgnoreCase);
provider.Initialize();
provider.Mount();
Console.WriteLine($"mounted {provider.MountedVfs.Count} vfs, {provider.Files.Count} files, mappings={(usmap ?? "none")}");

var mod = provider.Files.Keys.Where(k => k.Contains("/Mods/", StringComparison.OrdinalIgnoreCase)).OrderBy(k => k).ToList();
Directory.CreateDirectory(outDir);
File.WriteAllLines(Path.Combine(outDir, "files.txt"), mod);
Console.WriteLine($"mod files: {mod.Count}");

// summary: parent class of every blueprint, materials of every static mesh
var summary = new List<string>();
// extra game packages to dump as JSON: game:/Game/Path/Asset (repeatable)
foreach (var g in args.Where(a => a.StartsWith("game:")).Select(a => a[5..]))
{
    var gf = "Osta/Content" + g["/Game".Length..] + ".uasset";
    try
    {
        var ex = provider.LoadPackage(gf).GetExports().ToList();
        var jp = Path.Combine(outDir, "game", gf.Replace('/', Path.DirectorySeparatorChar) + ".json");
        Directory.CreateDirectory(Path.GetDirectoryName(jp));
        File.WriteAllText(jp, JsonConvert.SerializeObject(ex, Formatting.Indented));
        foreach (var c in ex.OfType<CUE4Parse.UE4.Objects.UObject.UStruct>())
            summary.Add($"GAME {g} {c.Name} super={c.SuperStruct?.ResolvedObject?.GetPathName()}");
        Console.WriteLine($"game dump {gf}");
    }
    catch (Exception ex) { Console.WriteLine($"FAIL game {gf}: {ex.Message.Split('\n')[0]}"); }
}

// public export hash -> candidate game object paths (UE5: CityHash64 of the lowercased object path
// inside its package, UTF-16LE, top 2 bits cleared). Lets us name imports of game objects without
// loading the game's unversioned packages.
static ulong ExportHash(string rel) =>
    CUE4Parse.Utils.CityHash.CityHash64(System.Text.Encoding.Unicode.GetBytes(rel.ToLowerInvariant())) & ~(3UL << 62);
var hashNames = new Dictionary<ulong, List<string>>();
static string MountToPkg(string k)
{
    var p = k[..k.LastIndexOf('.')];
    if (p.StartsWith("Osta/Content/")) return "/Game/" + p["Osta/Content/".Length..];
    if (p.StartsWith("Engine/Content/")) return "/Engine/" + p["Engine/Content/".Length..];
    var i = p.IndexOf("/Content/");
    if (i > 0) return "/" + p[..i][(p[..i].LastIndexOf('/') + 1)..] + "/" + p[(i + "/Content/".Length)..];
    return null;
}
var comps = new[] { "RootMesh", "PriceTag", "PriceText", "StaticMesh", "SpawnOrigin", "DefaultSceneRoot", "Box", "Collision", "Mesh" };
foreach (var gf in provider.Files.Keys.Where(k => (k.EndsWith(".uasset") || k.EndsWith(".umap")) && !k.Contains("/Mods/")))
{
    var pkgName = MountToPkg(gf);
    if (pkgName == null) continue;
    var n = pkgName[(pkgName.LastIndexOf('/') + 1)..];
    var cl = new List<string> { n, n + "_C", "Default__" + n + "_C" };
    foreach (var c in comps) { cl.Add(n + "_C/" + c + "_GEN_VARIABLE"); cl.Add(n + "_C/" + c); }
    foreach (var cand in cl)
    {
        var h = ExportHash(cand);
        if (!hashNames.TryGetValue(h, out var l)) hashNames[h] = l = new List<string>();
        l.Add(pkgName + "." + cand);
    }
}

// extra candidate names: words:<file> with one identifier per line (top-level export hash depends only on the name)
foreach (var wf in args.Where(a => a.StartsWith("words:")).Select(a => a[6..]))
    foreach (var wd in File.ReadAllLines(wf).Select(s => s.Trim()).Where(s => s.Length > 0).Distinct())
    {
        var cl = new List<string> { wd, wd + "_C", "Default__" + wd + "_C" };
        foreach (var c in comps) { cl.Add(wd + "_C/" + c + "_GEN_VARIABLE"); }
        foreach (var cand in cl)
        {
            var h = ExportHash(cand);
            if (!hashNames.TryGetValue(h, out var l)) hashNames[h] = l = new List<string>();
            if (!l.Any(x => x.EndsWith("." + cand))) l.Add("word:" + cand);
        }
    }

// package id -> game file, and package id -> its imported package ids (from every container header)
var idToFile = new Dictionary<ulong, string>();
foreach (var k in provider.Files.Keys.Where(k => k.EndsWith(".uasset") || k.EndsWith(".umap")))
{
    var pn = MountToPkg(k);
    if (pn != null) idToFile[CUE4Parse.UE4.IO.Objects.FPackageId.FromName(pn).id] = k;
}
var importsOf = new Dictionary<ulong, CUE4Parse.UE4.IO.Objects.FPackageId[]>();
foreach (var r in provider.MountedVfs.OfType<CUE4Parse.UE4.IO.IoStoreReader>())
{
    var ch = r.ContainerHeader;
    if (ch?.PackageIds == null) continue;
    for (int i = 0; i < ch.PackageIds.Length; i++) importsOf[ch.PackageIds[i].id] = ch.StoreEntries[i].ImportedPackages;
}
Console.WriteLine($"package ids: {idToFile.Count}, store entries: {importsOf.Count}");
string NameInGamePackage(string gameFile, ulong hash)
{
    try
    {
        if (provider.LoadPackage(gameFile) is not CUE4Parse.UE4.Assets.IoPackage gp) return null;
        foreach (var e in gp.ExportMap)
            if (e.PublicExportHash == hash)
            {
                var parts = new List<string> { gp.CreateFNameFromMappedName(e.ObjectName).Text };
                var o = e.OuterIndex;
                while (o.IsExport) { var oe = gp.ExportMap[o.AsExport]; parts.Insert(0, gp.CreateFNameFromMappedName(oe.ObjectName).Text); o = oe.OuterIndex; }
                return MountToPkg(gameFile) + "." + string.Join(":", parts);
            }
        return MountToPkg(gameFile) + ".<hash not found>";
    }
    catch (Exception)
    {
        // package needs mappings to open: fall back to the computed-hash candidates inside that package
        var pn = MountToPkg(gameFile);
        if (hashNames.TryGetValue(hash, out var c) && c.FirstOrDefault(x => x.StartsWith(pn + ".")) is { } hit) return hit;
        return pn + $".<export {hash:X16}>";
    }
}

var session = new ExportSession(null);
int ok = 0, bad = 0, queued = 0;
foreach (var f in mod.Where(f => f.EndsWith(".uasset") || f.EndsWith(".umap")))
{
    var rel = f[..f.LastIndexOf('.')].Replace('/', Path.DirectorySeparatorChar);
    try
    {
        var exports = provider.LoadPackage(f).GetExports().ToList();
        var jp = Path.Combine(outDir, "json", rel + ".json");
        Directory.CreateDirectory(Path.GetDirectoryName(jp));
        File.WriteAllText(jp, JsonConvert.SerializeObject(exports, Formatting.Indented));
        ok++;
        // raw import list: which game objects this package points to
        var pkg = provider.LoadPackage(f);
        var importNames = new List<string>();
        if (pkg is CUE4Parse.UE4.Assets.IoPackage iop)
        {
            for (int i = 0; i < iop.ImportMap.Length; i++)
            {
                string name;
                try
                {
                    var idx = iop.ImportMap[i];
                    name = iop.ResolveObjectIndex(idx)?.GetPathName();
                    if (name == null && idx.IsPackageImport)
                    {
                        var r = idx.AsPackageImportRef;
                        var hash = iop.ImportedPublicExportHashes[r.ImportedPublicExportHashIndex];
                        var gp = iop.ImportedPackages.Value[r.ImportedPackageIndex];
                        var selfId = CUE4Parse.UE4.IO.Objects.FPackageId.FromName(MountToPkg(f)).id;
                        if (gp == null && importsOf.TryGetValue(selfId, out var ips) && r.ImportedPackageIndex < ips.Length
                            && idToFile.TryGetValue(ips[r.ImportedPackageIndex].id, out var gfile))
                            name = "GAME " + NameInGamePackage(gfile, hash);
                        else if (gp == null) name = hashNames.TryGetValue(hash, out var cands) ? "GAME " + string.Join(" | ", cands) : $"? pkg#{r.ImportedPackageIndex} hash={hash:X16}";
                        else
                        {
                            var ex = gp.ExportMap.FirstOrDefault(e => e.PublicExportHash == hash);
                            var on = ex.PublicExportHash == hash ? gp.CreateFNameFromMappedName(ex.ObjectName).Text : "?";
                            name = $"{gp.Name}.{on}";
                        }
                    }
                    name ??= "?";
                }
                catch (Exception ie) { name = "ERR " + ie.Message.Split('\n')[0]; }
                summary.Add($"IMPORT {f[..f.LastIndexOf('.')]} [{i}] {name}");
                importNames.Add(name.StartsWith("GAME ") ? name[5..] : name);
            }
        }
        string Ref(CUE4Parse.UE4.Objects.UObject.FPackageIndex pi) =>
            pi == null || pi.IsNull ? "" : pi.ResolvedObject?.GetPathName() ?? (pi.IsImport && -pi.Index - 1 < importNames.Count ? importNames[-pi.Index - 1] : "?");
        foreach (var c in exports.OfType<CUE4Parse.UE4.Objects.Engine.UBlueprintGeneratedClass>())
            summary.Add($"BP {c.GetPathName()} super={Ref(c.SuperStruct)}");
        foreach (var m in exports.OfType<UStaticMesh>())
        {
            var lod = m.RenderData?.LODs?.FirstOrDefault();
            if (lod != null)
                summary.Add($"SECTIONS {m.GetPathName()} uvs={lod.VertexBuffer?.NumTexCoords} lods={m.RenderData.LODs.Length} " +
                    string.Join(" ", lod.Sections.Select(s => $"{s.MaterialIndex}:{s.NumTriangles}")));
        }
        foreach (var m in exports.OfType<UStaticMesh>())
            summary.Add($"MESH {m.GetPathName()} mats=[{string.Join(", ", m.StaticMaterials?.Select(s => s.MaterialSlotName?.Text + "=" + Ref(s.MaterialInterface)) ?? [])}]");
        foreach (var ich in exports.Where(e => e.ExportType == "InheritableComponentHandler"))
            if (ich.TryGetValue(out CUE4Parse.UE4.Assets.Objects.FStructFallback[] recs, "Records"))
                foreach (var rec in recs)
                    if (rec.TryGetValue(out CUE4Parse.UE4.Assets.Objects.FStructFallback key, "ComponentKey"))
                    {
                        key.TryGetValue(out CUE4Parse.UE4.Objects.UObject.FPackageIndex owner, "OwnerClass");
                        key.TryGetValue(out CUE4Parse.UE4.Objects.UObject.FName v, "SCSVariableName");
                        key.TryGetValue(out CUE4Parse.UE4.Objects.Core.Misc.FGuid g, "AssociatedGuid");
                        summary.Add($"ICH {f[..f.LastIndexOf('.')]} var={v.Text} guid={g} owner={Ref(owner)}");
                    }
        foreach (var e in exports)
            foreach (var p in e.Properties)
                summary.Add($"PROP {f[..f.LastIndexOf('.')]} {e.Name} {p.Name.Text} {p.PropertyType.Text} {p.TagData?.InnerType} {p.TagData?.StructType}");
        // every object reference of every export, resolved to a path ("" = really empty)
        var refs = new Dictionary<string, Dictionary<string, object>>();
        foreach (var e in exports)
            foreach (var p in e.Properties)
            {
                object v = p.Tag?.GenericValue;
                object rv = v switch
                {
                    CUE4Parse.UE4.Objects.UObject.FPackageIndex pi => Ref(pi),
                    CUE4Parse.UE4.Assets.Objects.UScriptArray arr when arr.Properties.Count > 0 && arr.Properties[0].GenericValue is CUE4Parse.UE4.Objects.UObject.FPackageIndex
                        => arr.Properties.Select(x => Ref(x.GenericValue as CUE4Parse.UE4.Objects.UObject.FPackageIndex)).ToArray(),
                    _ => null
                };
                if (rv == null) continue;
                if (!refs.TryGetValue(e.Name, out var d)) refs[e.Name] = d = new Dictionary<string, object>();
                d[p.Name.Text] = rv;
            }
        File.WriteAllText(Path.Combine(outDir, "json", rel + ".refs.json"), JsonConvert.SerializeObject(refs, Formatting.Indented));
        // null object refs in CDOs / components of game objects: list them raw so nothing is lost
        File.WriteAllLines(Path.Combine(outDir, "json", rel + ".imports.txt"), importNames.Select((n, i) => $"[{i}] {n}"));
        if (doExport)
            foreach (var e in exports)
                if (e is UStaticMesh or USkeletalMesh or UTexture2D or USoundWave) { session.Add(e); queued++; }
    }
    catch (Exception ex)
    {
        bad++;
        Console.WriteLine($"FAIL {f}: {ex.GetType().Name}: {ex.Message.Split('\n')[0]}");
    }
}
Console.WriteLine($"json ok={ok} bad={bad}; export queued={queued}");
File.WriteAllLines(Path.Combine(outDir, "summary.txt"), summary);
if (doExport && queued > 0)
{
    var opts = new ExportOptions(meshFormat: EMeshFormat.Gltf2, textureFormat: ETextureFormat.Png);
    var results = await session.RunAsync(Path.Combine(outDir, "assets"), opts, null, CancellationToken.None);
    foreach (var r in results)
        Console.WriteLine((r.Success ? "  ok   " : "  FAIL ") + r.ObjectPath + (r.Success ? "" : " : " + r.Error?.Message.Split('\n')[0]));
}


