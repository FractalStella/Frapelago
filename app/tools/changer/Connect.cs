// Most mods for .NET games connect through one library, Archipelago.MultiClient.Net. This makes a mod's copy of it use the
// address and name that the launcher left in a file, whatever is typed in the game. Without that file it's as before.
using Mono.Cecil;
using Mono.Cecil.Cil;

static class Connect
{
    /// `from` has the host, the port and the name, on a line each. Tells which files connect that way.
    public static int Change(string from, IEnumerable<string> files)
    {
        foreach (var file in files)
        {
            try
            {
                if (Change(from, file))
                    Console.WriteLine(file);
            }
            catch (Exception error) // the player can still type it in
            {
                Console.Error.WriteLine($"{file}: {error.Message}");
            }
        }
        return 0;
    }

    static bool Change(string from, string file)
    {
        // A mod that has the library inside its own file also needs the game's files to be read.
        using var others = new DefaultAssemblyResolver();
        others.AddSearchDirectory(Path.GetDirectoryName(file));
        if (Path.GetDirectoryName(from) is { } game && Directory.Exists(game))
            foreach (var folder in Directory.GetDirectories(game, "*_Data").Select(d => Path.Combine(d, "Managed")).Concat([Path.Combine(game, "BepInEx", "core"), Path.Combine(game, "BepInEx", "interop"), Path.Combine(game, "MelonLoader", "Il2CppAssemblies")]))
                others.AddSearchDirectory(folder);
        using var library = AssemblyDefinition.ReadAssembly(new MemoryStream(File.ReadAllBytes(file)), new ReaderParameters { AssemblyResolver = others });
        var module = library.MainModule;
        // Some mods have the library inside their own file.
        var types = module.GetTypes().Where(t => t.Name is "ArchipelagoSessionFactory" or "ArchipelagoSession" && !t.IsInterface).ToList();
        if (types.Count == 0)
            return false;
        if (module.GetType("Frapelago", "Connection") is { } before)
        {
            if (before.Fields.Any(f => f.Name == "From" && (string)f.Constant == from))
                return true;
            throw new Exception("made for another folder");
        }
        var core = module.TypeSystem.CoreLibrary as AssemblyNameReference;
        if (core?.Name != "mscorlib")
        {
            // Every .NET has this one, and knows where the rest went.
            core = module.AssemblyReferences.FirstOrDefault(r => r.Name == "mscorlib")
                ?? new AssemblyNameReference("mscorlib", new Version(4, 0, 0, 0)) { PublicKeyToken = [0xb7, 0x7a, 0x5c, 0x56, 0x19, 0x34, 0xe0, 0x89] };
            if (!module.AssemblyReferences.Contains(core))
                module.AssemblyReferences.Add(core);
        }
        var helper = new Helper(module, core, from);
        var changed = 0;
        foreach (var method in types.SelectMany(t => t.Methods).Where(m => m.HasBody))
        {
            var texts = method.Parameters.Where(p => p.ParameterType.FullName == "System.String").ToList();
            if (method.Name == "CreateSession" && method.Parameters[0].ParameterType.FullName == "System.Uri")
                helper.Start(method, method.Parameters[0], helper.Place(method.Parameters[0].ParameterType));
            else if (method.Name == "CreateSession" && texts.Count > 0)
            {
                helper.Start(method, texts[0], helper.Text(0));
                if (method.Parameters.FirstOrDefault(p => p.ParameterType.FullName == "System.Int32") is { } port)
                    helper.Start(method, port, helper.Port);
            }
            else if (method.Name is "TryConnectAndLogin" or "LoginAsync" && texts.Count > 1)
                helper.Start(method, texts.FirstOrDefault(p => p.Name == "name") ?? texts[1], helper.Text(2));
            else
                continue;
            changed++;
        }
        if (changed < 2)
            throw new Exception("another version of the library");
        module.Attributes &= ~ModuleAttributes.StrongNameSigned;
        var after = new MemoryStream();
        library.Write(after);
        File.WriteAllBytes(file, after.ToArray());
        return true;
    }

    /// The small class that we add, which reads the file.
    class Helper
    {
        readonly ModuleDefinition module;
        readonly IMetadataScope core;
        readonly TypeDefinition type;
        readonly MethodDefinition line;
        readonly Dictionary<string, MethodDefinition> made = [];

        public Helper(ModuleDefinition module, IMetadataScope core, string from)
        {
            (this.module, this.core) = (module, core);
            type = new("Frapelago", "Connection", TypeAttributes.Abstract | TypeAttributes.Sealed | TypeAttributes.Class, new TypeReference("System", "Object", module, core));
            module.Types.Add(type);
            var text = module.TypeSystem.String;
            type.Fields.Add(new("From", FieldAttributes.Public | FieldAttributes.Static | FieldAttributes.Literal | FieldAttributes.HasDefault, text) { Constant = from });
            // string Line(string typed, int which): a line of the file, or what was typed if there's no such file.
            var files = new TypeReference("System.IO", "File", module, core);
            var exists = Known(files, "Exists", module.TypeSystem.Boolean, text);
            var read = Known(files, "ReadAllLines", new ArrayType(text), text);
            line = Method("Line", text, text);
            line.Parameters.Add(new(module.TypeSystem.Int32));
            var place = new VariableDefinition(text);
            line.Body.Variables.Add(place);
            line.Body.InitLocals = true;
            var write = line.Body.GetILProcessor();
            var (found, typed) = (write.Create(OpCodes.Ldloc, place), write.Create(OpCodes.Ldarg_0));
            write.Emit(OpCodes.Ldstr, from);
            write.Emit(OpCodes.Stloc, place);
            write.Emit(OpCodes.Ldloc, place);
            write.Emit(OpCodes.Call, exists);
            write.Emit(OpCodes.Brtrue, found);
            write.Emit(OpCodes.Ldstr, "Z:" + from); // where Proton shows Linux's own folders
            write.Emit(OpCodes.Stloc, place);
            write.Emit(OpCodes.Ldloc, place);
            write.Emit(OpCodes.Call, exists);
            write.Emit(OpCodes.Brfalse, typed);
            write.Append(found);
            write.Emit(OpCodes.Call, read);
            write.Emit(OpCodes.Ldarg_1);
            write.Emit(OpCodes.Ldelem_Ref);
            write.Emit(OpCodes.Ret);
            write.Append(typed);
            write.Emit(OpCodes.Ret);
        }

        MethodDefinition Method(string name, TypeReference gives, TypeReference takes)
        {
            var method = new MethodDefinition(name, MethodAttributes.Public | MethodAttributes.Static | MethodAttributes.HideBySig, gives);
            method.Parameters.Add(new(takes));
            type.Methods.Add(method);
            return method;
        }

        static MethodReference Known(TypeReference of, string name, TypeReference gives, params TypeReference[] takes)
        {
            var method = new MethodReference(name, gives, of);
            foreach (var one in takes)
                method.Parameters.Add(new(one));
            return method;
        }

        public MethodDefinition Text(int which)
        {
            if (made.TryGetValue("Text" + which, out var have))
                return have;
            var method = made["Text" + which] = Method("Text" + which, module.TypeSystem.String, module.TypeSystem.String);
            var write = method.Body.GetILProcessor();
            write.Emit(OpCodes.Ldarg_0);
            write.Emit(OpCodes.Ldc_I4, which);
            write.Emit(OpCodes.Call, line);
            write.Emit(OpCodes.Ret);
            return method;
        }

        /// What `then` leaves behind if there is a file, and otherwise what was typed.
        MethodDefinition IfThere(string name, TypeReference kind, Action<ILProcessor> then)
        {
            if (made.TryGetValue(name, out var have))
                return have;
            var method = made[name] = Method(name, kind, kind);
            var write = method.Body.GetILProcessor();
            var typed = write.Create(OpCodes.Ldarg_0);
            write.Emit(OpCodes.Ldnull);
            write.Emit(OpCodes.Ldc_I4_0);
            write.Emit(OpCodes.Call, line);
            write.Emit(OpCodes.Brfalse, typed);
            then(write);
            write.Emit(OpCodes.Ret);
            write.Append(typed);
            write.Emit(OpCodes.Ret);
            return method;
        }

        void ReadPort(ILProcessor write)
        {
            write.Emit(OpCodes.Ldnull);
            write.Emit(OpCodes.Ldc_I4_1);
            write.Emit(OpCodes.Call, line);
            write.Emit(OpCodes.Call, Known(new TypeReference("System", "Int32", module, core, true), "Parse", module.TypeSystem.Int32, module.TypeSystem.String));
        }

        public MethodDefinition Port => IfThere("Port", module.TypeSystem.Int32, ReadPort);

        /// The same kind of address as was typed, with our place in it.
        public MethodDefinition Place(TypeReference uri) => IfThere("Place", uri, write =>
        {
            var builder = new TypeReference("System", "UriBuilder", module, uri.Scope);
            MethodReference On(string name, TypeReference gives, params TypeReference[] takes)
            {
                var method = Known(builder, name, gives, takes);
                method.HasThis = true;
                return method;
            }
            write.Emit(OpCodes.Ldarg_0);
            write.Emit(OpCodes.Newobj, On(".ctor", module.TypeSystem.Void, uri));
            write.Emit(OpCodes.Dup);
            write.Emit(OpCodes.Ldnull);
            write.Emit(OpCodes.Ldc_I4_0);
            write.Emit(OpCodes.Call, line);
            write.Emit(OpCodes.Callvirt, On("set_Host", module.TypeSystem.Void, module.TypeSystem.String));
            write.Emit(OpCodes.Dup);
            ReadPort(write);
            write.Emit(OpCodes.Callvirt, On("set_Port", module.TypeSystem.Void, module.TypeSystem.Int32));
            write.Emit(OpCodes.Callvirt, On("get_Uri", uri));
        });

        /// Have a method start by giving one of its values to ours, and go on with what comes back.
        public void Start(MethodDefinition method, ParameterDefinition value, MethodDefinition ours)
        {
            var write = method.Body.GetILProcessor();
            var first = method.Body.Instructions[0];
            write.InsertBefore(first, write.Create(OpCodes.Ldarg, value));
            write.InsertBefore(first, write.Create(OpCodes.Call, ours));
            write.InsertBefore(first, write.Create(OpCodes.Starg, value));
        }
    }
}
