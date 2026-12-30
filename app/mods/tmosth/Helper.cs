// Connects The Murder of Sonic's Archipelago mod by itself, so nobody has to type an address into the title screen.
// The launcher leaves the address in frapelago.txt, in the game's folder: address, port and player name on a line each.
using System;
using System.IO;
using System.Linq;
using System.Reflection;
using MelonLoader;
using MelonLoader.Utils;

[assembly: MelonInfo(typeof(Frapelago.Helper), "Frapelago", "1.0.0", "Frapelago")]
[assembly: MelonGame("Sonic Social", "The Murder of Sonic The Hedgehog")]

namespace Frapelago
{
    public class Helper : MelonMod
    {
        int ready;
        static string InGame(string file) { return Path.Combine(MelonEnvironment.GameRootDirectory, file); }

        // The mod is on, so the next time the game opens it should be its normal self again. Windows doesn't let go of
        // a file in use, but it can be renamed. A mod loader the player installed stays on.
        public override void OnInitializeMelon()
        {
            try
            {
                if (!File.Exists(InGame("frapelago-mod.txt"))) return;
                var onSwitch = InGame(File.ReadAllText(InGame("frapelago-mod.txt")));
                if (!File.Exists(onSwitch)) return;
                File.Delete(InGame("frapelago-off.dll"));
                File.Move(onSwitch, InGame("frapelago-off.dll"));
            }
            catch (Exception error) { MelonLogger.Warning("Frapelago will switch the mod off later: " + error.Message); }
        }

        public override void OnUpdate()
        {
            if (ready < 0) return;
            try
            {
                var mod = AppDomain.CurrentDomain.GetAssemblies().Select(a => a.GetType("tmosthap.ModMain")).FirstOrDefault(t => t != null);
                // The mod reads its saves when the title screen opens. A second later the screen is finished.
                if (mod == null || mod.Assembly.GetType("tmosthap.APTitle").GetField("file").GetValue(null) == null || ++ready < 60) return;
                ready = -1;
                if (File.Exists(InGame("frapelago.txt"))) Connection.Open(mod, File.ReadAllLines(InGame("frapelago.txt")));
            }
            catch (Exception error)
            {
                ready = -1; // the title screen still has the mod's own connect button
                MelonLogger.Error("Frapelago could not connect: " + error);
            }
        }
    }

    public static class Connection
    {
        public static void Open(Type mod, string[] to)
        {
            var info = mod.Assembly.GetType("tmosthap.APConnectionInfo");
            var connect = Activator.CreateInstance(info);
            info.GetField("ip").SetValue(connect, to[0]);
            info.GetField("port").SetValue(connect, int.Parse(to[1]));
            info.GetField("slot").SetValue(connect, to[2]);
            info.GetField("info").SetValue(connect, "Frapelago");
            mod.GetMethod("ConnectToArchipelago").Invoke(null, new[] { connect, true });
        }
    }
}
