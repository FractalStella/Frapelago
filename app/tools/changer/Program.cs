// Does what two programs with windows of their own do, without the player having to press anything in them.
//   openkh <game> <where the game is> <folder for the finished mods> <mod> ...   the last mod wins
//   etrian <the player's game> <their patch> <the new game>
//   hammerwatch <where the game is>   makes one of its files wake up the mod beside it, like the mod's own installer
//   connect <file that says where> <file> ...   makes the mods in these connect there, whatever is typed in the game
using System.IO.Compression;
using System.Security.Cryptography;
using System.Text;
using OpenKh.Egs;
using OpenKh.Patcher;

return args switch
{
    ["openkh", var game, var place, var to, .. var mods] => KingdomHearts.Build(game, place, to, mods),
    ["openkh-files", var game, var place, var to, .. var names] => KingdomHearts.TakeOut(game, place, to, names.SelectMany(n => n.StartsWith('@') ? File.ReadAllLines(n[1..]) : [n])),
    ["etrian", var from, var patch, var to] => Etrian.Change(from, patch, to),
    ["hammerwatch", var place] => Hammerwatch.WakeUp(place),
    ["connect", var from, .. var files] => Connect.Change(from, files),
    _ => 2,
};

static class KingdomHearts
{
    /// Put mods together the way OpenKH's Mods Manager does. Only the game's files that they change are taken out of it.
    public static int Build(string game, string place, string to, string[] mods)
    {
        var temporary = Directory.CreateTempSubdirectory("frapelago-").FullName;
        try
        {
            var read = new List<(Metadata, string)>();
            foreach (var mod in mods)
            {
                var folder = mod;
                if (File.Exists(mod))
                {
                    folder = Path.Combine(temporary, "mod" + read.Count);
                    ZipFile.ExtractToDirectory(mod, folder);
                }
                // A mod straight from GitHub is in a folder of its own.
                var about = Directory.GetFiles(folder, "mod.yml", SearchOption.AllDirectories).OrderBy(f => f.Length).First();
                using var stream = File.OpenRead(about);
                read.Add((Metadata.Read(stream), Path.GetDirectoryName(about)));
            }
            var wanted = new HashSet<string>();
            foreach (var (about, _) in read)
                foreach (var asset in about.Assets ?? throw new Exception($"{about.Title} can't be read"))
                {
                    Inside(asset.Source, wanted);
                    if (asset.Method is "copy" or "imd")
                        continue; // these are all new
                    wanted.Add(asset.Name);
                    wanted.UnionWith((asset.Multi ?? []).Select(m => m.Name));
                }
            wanted.RemoveWhere(string.IsNullOrEmpty);
            var originals = Directory.CreateDirectory(Path.Combine(temporary, "originals")).FullName;
            if (wanted.Count > 0)
                TakeOut(game, place, originals, wanted);
            var target = Path.Combine(to, game);
            if (Directory.Exists(target))
                Directory.Delete(target, true);
            Directory.CreateDirectory(target);
            foreach (var (about, folder) in read)
            {
                Console.WriteLine($"adding {about.Title}");
                new PatcherProcessor().Patch(originals, target, about, folder, 2, false, null, game, "en");
            }
            return 0;
        }
        finally
        {
            Directory.Delete(temporary, true);
        }
    }

    static void Inside(IEnumerable<AssetFile> sources, HashSet<string> wanted)
    {
        foreach (var source in sources ?? [])
        {
            if (source.Type == "internal")
                wanted.Add(source.Name);
            Inside(source.Source, wanted);
        }
    }

    public static int TakeOut(string game, string place, string to, IEnumerable<string> names)
    {
        const string Hd = "remastered/";
        var clean = names.Select(n => n.Trim().Replace('\\', '/')).Where(n => n != "").ToHashSet();
        // What is in there is named after a sum of its name.
        var plain = clean.Where(n => !n.StartsWith(Hd)).ToDictionary(n => Sum(n), n => n);
        var better = clean.Where(n => n.StartsWith(Hd)).Select(n => n[Hd.Length..]).ToHashSet();
        var roots = better.SelectMany(n => Enumerable.Range(1, n.Count(c => c == '/')).Select(i => string.Join('/', n.Split('/')[..i]))).Distinct().ToDictionary(n => Sum(n), n => n);
        var found = 0;
        var images = new[] { "Image/dt", "Image/en", "Image/jp" }.Select(f => Path.Combine(place, f)).Concat(Directory.Exists(Path.Combine(place, "Image")) ? Directory.GetDirectories(Path.Combine(place, "Image")) : []);
        var image = images.FirstOrDefault(f => Directory.Exists(f) && Lists(f, game).Length > 0) ?? throw new Exception($"{game} isn't in {place}");
        foreach (var list in Lists(image, game))
        {
            using var entries = File.OpenRead(list);
            using var data = File.OpenRead(Path.ChangeExtension(list, "pkg"));
            foreach (var entry in Hed.Read(entries))
            {
                var sum = Helpers.ToString(entry.MD5);
                var isPlain = plain.TryGetValue(sum, out var name);
                var isRoot = roots.TryGetValue(sum, out var root);
                if (!isPlain && !isRoot)
                    continue;
                data.Position = entry.Offset;
                var asset = new EgsHdAsset(data);
                if (isPlain && Save(Path.Combine(to, name), asset.OriginalData))
                    found++;
                if (isRoot)
                    foreach (var part in asset.Assets.Where(a => better.Contains($"{root}/{a.Replace('\\', '/')}")))
                        if (Save(Path.Combine(to, "remastered", root, part.Replace('\\', '/')), asset.RemasteredAssetsDecompressedData[part]))
                            found++;
            }
        }
        Console.WriteLine($"took {found} of {clean.Count} files out of {image}");
        return 0;
    }

    static string[] Lists(string folder, string game) => Directory.GetFiles(folder, "*.hed").Where(f =>
    {
        var name = Path.GetFileNameWithoutExtension(f).ToLowerInvariant();
        return name == game.ToLowerInvariant() || name.StartsWith(game.ToLowerInvariant() + "_");
    }).Order().ToArray();

    static string Sum(string name) => Helpers.ToString(MD5.HashData(Encoding.UTF8.GetBytes(name)));

    static bool Save(string file, byte[] bytes)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(file));
        File.WriteAllBytes(file, bytes);
        return true;
    }
}

static class Etrian
{
    public static int Change(string from, string patch, string to)
    {
        var game = new etrian_odyssey_ap_patcher.EtrianOdysseyPatcher(from);
        // The same steps in the same order as its own program.
        game.ApplyCodePatch();
        game.ApplyShopTextPatch();
        game.ApplyTreasureBoxTextPatch();
        game.ApplyRestCostReductionPatch();
        game.AddShinai();
        game.PatchQuest09();
        game.ApplyPearlFix();
        game.ApplyPondclawFix();
        game.PatchKeysEvents();
        using var changes = File.OpenRead(patch);
        game.ApplyAPPatch(changes);
        game.ApplyAPGameTitle();
        File.WriteAllBytes(to, game.SavePatchedRom());
        return 0;
    }
}

static class Hammerwatch
{
    public static int WakeUp(string place)
    {
        const string mod = "HammerwatchAP.dll";
        var file = Path.Combine(place, "SDL2-CS.dll");
        using var ours = Mono.Cecil.AssemblyDefinition.ReadAssembly(Path.Combine(place, mod));
        using var library = Mono.Cecil.AssemblyDefinition.ReadAssembly(new MemoryStream(File.ReadAllBytes(file)));
        var module = library.MainModule;
        if (module.AssemblyReferences.Any(r => r.Name == ours.Name.Name))
            return 0;
        // The game runs on an older .NET than this, so its own idea of these has to be named.
        var assembly = new Mono.Cecil.TypeReference("System.Reflection", "Assembly", module, module.TypeSystem.CoreLibrary);
        var load = new Mono.Cecil.MethodReference("LoadFrom", assembly, assembly);
        load.Parameters.Add(new(module.TypeSystem.String));
        var start = module.ImportReference(ours.MainModule.GetType("HammerwatchAP.HammerwatchAP").Methods[0]);
        var first = module.GetType("SDL2.SDL").Methods.First(m => m.IsConstructor && m.IsStatic).Body;
        var (writer, end) = (first.GetILProcessor(), first.Instructions[^1]);
        foreach (var step in new[]
        {
            writer.Create(Mono.Cecil.Cil.OpCodes.Ldstr, mod), writer.Create(Mono.Cecil.Cil.OpCodes.Call, load),
            writer.Create(Mono.Cecil.Cil.OpCodes.Pop), writer.Create(Mono.Cecil.Cil.OpCodes.Call, start),
        })
            writer.InsertBefore(end, step);
        library.Write(file);
        return 0;
    }
}
