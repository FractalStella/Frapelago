//! Two players go from nothing to a running game, against a real lobby server and a real Archipelago.
//! Needs FRAPELAGO_RUNTIME (see tools/bundle.sh) and FRAPELAGO_SERVER.

use frapelago_core::{archipelago::Archipelago, games::{self, Console, GameFile, Loader, Play}, lobby::{Connection, Player, Server}, store::Store};
use serde_json::json;

#[tokio::test]
async fn apquest() {
    from_nothing_to_playing("APQuest", "").await;
}

/// Downloads the add-on and the free game too, then waits for the game itself to open.
#[tokio::test]
async fn cave_story() {
    from_nothing_to_playing("Cave Story", "game using API v").await;
}

/// Downloads BizHawk as well, and waits for it to recognise the game.
#[tokio::test]
async fn gbapquest() {
    from_nothing_to_playing("GBAPQuest", "Running handler for GBAPQuest").await;
}

async fn from_nothing_to_playing(game: &str, opened: &str) {
    let (Ok(runtime), Ok(server)) = (std::env::var("FRAPELAGO_RUNTIME"), std::env::var("FRAPELAGO_SERVER")) else {
        eprintln!("skipped: FRAPELAGO_RUNTIME and FRAPELAGO_SERVER are not set");
        return;
    };
    let data = tempfile::tempdir().unwrap();
    let ap = Archipelago::new(runtime.as_ref(), data.path());
    let store = Store::new(data.path());
    let server = Server::new(&server);
    let game = games::find(game).unwrap();

    let host = server.create("Host One").await.unwrap();
    store.add("Host One", &host).unwrap();
    let friend = server.join(&server.invite(&host.code), "Żaba").await.unwrap();
    assert_eq!(server.join(&host.code, "host one").await.unwrap_err().0, "Someone in this lobby already has that name.");
    server.choose(&friend, &game.game, &json!({}), true).await.unwrap();
    let lobby = server.choose(&host, &game.game, &json!({}), true).await.unwrap();
    assert_eq!(lobby.players.len(), 2);
    assert!(server.connect(&friend).await.is_err());

    ap.install_addon(&game).await.unwrap();
    let made = ap.create_game(&lobby.players).await.unwrap();
    server.start(&store.seat(&host.code).unwrap(), made).await.unwrap();

    let connection = server.connect(&friend).await.unwrap();
    assert_eq!((connection.name.as_str(), connection.game.as_str()), ("Żaba", game.game.as_str()));

    if std::env::var("FRAPELAGO_TEST_PLAY").is_ok() {
        // Opens the real game window and waits for the server to see it join.
        let patch = if server.show(&friend).await.unwrap().has_patch { Some(server.patch(&friend).await.unwrap()) } else { None };
        let mut child = ap.play(&game, &connection, patch, &host.code).await.unwrap().unwrap();
        let mut seen = false;
        for _ in 0..150 { // a slow computer takes a while to open BizHawk
            tokio::time::sleep(std::time::Duration::from_secs(1)).await;
            let log = std::fs::read_to_string(data.path().join("play.log")).unwrap_or_default();
            let logs = data.path().join("archipelago/logs");
            let all: String = log + &std::fs::read_dir(logs).into_iter().flatten().flatten()
                .map(|f| std::fs::read_to_string(f.path()).unwrap_or_default()).collect::<String>();
            seen = all.contains(&format!("Żaba (Team #1) playing {} has joined", game.game)) && all.contains(opened);
            // While a slow computer opens the game, its helper says that it can't reach that yet, and tries again.
            let gave_up = all.lines().any(|l| l.contains("Failed to connect") && !l.contains("retrying"));
            if seen || gave_up || child.try_wait().unwrap().is_some_and(|s| !s.success()) {
                break;
            }
        }
        if !seen {
            look();
        }
        let _ = child.kill().await;
        assert!(seen, "{}", std::fs::read_to_string(data.path().join("play.log")).unwrap_or_default());
    }
}

#[tokio::test]
async fn a_game_is_created() {
    let Ok(runtime) = std::env::var("FRAPELAGO_RUNTIME") else {
        eprintln!("skipped: FRAPELAGO_RUNTIME is not set");
        return;
    };
    let data = tempfile::tempdir().unwrap();
    let ap = Archipelago::new(runtime.as_ref(), data.path());
    let player = |name: &str, host| Player { name: name.into(), game: Some("APQuest".into()), ready: true, host, options: json!({}), here: false, won: false };
    let made = ap.create_game(&[player("Żaba", true), player("Two", false)]).await;
    let log = std::fs::read(data.path().join("create.log")).unwrap_or_default();
    assert!(made.is_ok_and(|zip| zip.starts_with(b"PK")), "{}", String::from_utf8_lossy(&log));
}

/// The real mod loader, mod and add-on, put in a pretend Steam game. On Windows too.
#[tokio::test]
async fn a_steam_game_gets_its_mod() {
    let Ok(runtime) = std::env::var("FRAPELAGO_RUNTIME") else {
        eprintln!("skipped: FRAPELAGO_RUNTIME is not set");
        return;
    };
    let data = tempfile::tempdir().unwrap();
    let ap = Archipelago::new(runtime.as_ref(), data.path());
    let game = games::find("The Murder of Sonic the Hedgehog").unwrap();
    let Play::Steam(about) = &game.play else { panic!() };
    let apps = data.path().join("Steam/steamapps");
    let folder = apps.join("common/Sonic");
    std::fs::create_dir_all(folder.join("Sonic_Data")).unwrap();
    std::fs::create_dir_all(apps.join(format!("compatdata/{}/pfx", about.app))).unwrap();
    std::fs::write(apps.join(format!("compatdata/{}/pfx/user.reg", about.app)), "WINE REGISTRY Version 2\n").unwrap();
    std::fs::write(apps.join(format!("appmanifest_{}.acf", about.app)), "\"StateFlags\" \"4\"\n\"installdir\" \"Sonic\"").unwrap();
    std::env::set_var("FRAPELAGO_STEAM", data.path().join("Steam"));
    let connection = Connection { address: "localhost:1234".into(), name: "Żaba".into(), game: game.game.clone() };
    assert!(ap.mod_steam_game(&game, about, &connection).await.unwrap_err().0.contains("still installing"));

    let mut exe = vec![0; 0x100];
    exe[0x3c] = 0x80;
    exe[0x84..0x86].copy_from_slice(&0x8664u16.to_le_bytes());
    std::fs::write(folder.join("Sonic.exe"), exe).unwrap();
    assert_eq!(ap.mod_steam_game(&game, about, &connection).await.unwrap(), "Sonic.exe");
    let switch = folder.join(std::fs::read_to_string(folder.join("frapelago-mod.txt")).unwrap());
    assert!(switch.is_file());
    for file in ["MelonLoader/net35/MelonLoader.dll", "Mods/APTMOSTH.Mono.dll", "Mods/Frapelago.dll", "UserLibs/Archipelago.MultiClient.Net.dll"] {
        assert!(folder.join(file).is_file(), "{file}");
    }
    assert_eq!(std::fs::read_to_string(folder.join("frapelago.txt")).unwrap(), "localhost\n1234\nŻaba\n");
    ap.tidy();
    assert!(!switch.exists());

    ap.install_addon(&game).await.unwrap();
    let player = Player { name: "Żaba".into(), game: Some(game.game.clone()), ready: true, host: true, options: json!({}), here: false, won: false };
    let made = ap.create_game(&[player]).await;
    let log = std::fs::read(data.path().join("create.log")).unwrap_or_default();
    assert!(made.is_ok(), "{}", String::from_utf8_lossy(&log));
}

/// One real game for each mod loader: everything downloads, and lands where the loader looks.
#[tokio::test]
async fn every_mod_loader_installs() {
    let Ok(runtime) = std::env::var("FRAPELAGO_RUNTIME") else {
        eprintln!("skipped: FRAPELAGO_RUNTIME is not set");
        return;
    };
    let data = tempfile::tempdir().unwrap();
    let ap = Archipelago::new(runtime.as_ref(), data.path());
    let mut tried: Vec<Loader> = vec![];
    for game in games::all() {
        let Play::Steam(about) = &game.play else { continue };
        // Dyson Sphere Program and R.E.P.O. come from Thunderstore, with mods that need other mods. Mini Metro's mod
        // brings the parts of .NET that the game lacks.
        let needs_more = about.mods[0].repo.contains("DSPArchipelago") || about.mods[0].repo.contains("REPO") || game.title == "Mini Metro";
        if tried.contains(&about.loader) && !needs_more || about.helper.is_some() {
            continue;
        }
        if !tried.contains(&about.loader) {
            tried.push(about.loader);
        }
        let apps = data.path().join(&game.id).join("steamapps");
        let folder = apps.join("common/Game");
        std::fs::create_dir_all(folder.join("Game_Data")).unwrap();
        std::fs::create_dir_all(apps.join(format!("compatdata/{}/pfx", about.app))).unwrap();
        std::fs::write(apps.join(format!("compatdata/{}/pfx/user.reg", about.app)), "WINE REGISTRY Version 2\n").unwrap();
        let mut exe = vec![0; 0x100];
        exe[0x3c] = 0x80;
        exe[0x84..0x86].copy_from_slice(&0x8664u16.to_le_bytes());
        std::fs::write(folder.join("Game.exe"), exe).unwrap();
        ap.show_folder(about, &folder).unwrap();
        let connection = Connection { address: "localhost:1234".into(), name: "Żaba".into(), game: game.game.clone() };
        let done = ap.mod_steam_game(&game, about, &connection).await;
        assert!(done.is_ok(), "{}: {}", game.title, done.unwrap_err().0);
        let switch = folder.join(std::fs::read_to_string(folder.join("frapelago-mod.txt")).unwrap());
        assert!(switch.is_file(), "{}", game.title);
        let files = std::fs::read_to_string(folder.join("frapelago-files.txt")).unwrap();
        println!("{:?} {}: {files}", about.loader, game.title);
        let home = if about.loader.is_bepinex() { "BepInEx" } else { "Mods" };
        assert!(files.lines().any(|f| f.starts_with(home) && f.ends_with(".dll")), "{}: {files}", game.title);
        if game.title == "Conbunn Cardboard" {
            // Its folder has to stay as it is, and MelonLoader only opens one with a manifest in it.
            assert!(files.contains("Data") && files.contains("manifest.json"), "{files}");
        }
        if game.title == "Mini Metro" {
            let settings = std::fs::read_to_string(folder.join("doorstop_config.ini")).unwrap();
            assert!(files.contains("unstripped_corlib") && settings.contains("= unstripped_corlib"), "{files}{settings}");
        }
        assert!(cfg!(windows) || !files.contains('\\'), "{}: {files}", game.title);
        ap.tidy();
        assert!(!switch.exists(), "{}", game.title);
    }
    assert_eq!(tried.len(), 4, "{tried:?}");
}

/// The settings wizard works on Windows too, and keeps working after an answer it can't give.
#[tokio::test]
async fn settings_and_checks() {
    let Ok(runtime) = std::env::var("FRAPELAGO_RUNTIME") else {
        eprintln!("skipped: FRAPELAGO_RUNTIME is not set");
        return;
    };
    let data = tempfile::tempdir().unwrap();
    let ap = Archipelago::new(runtime.as_ref(), data.path());
    let game = games::find("APQuest").unwrap();
    let settings = ap.settings(&game).await;
    let log = std::fs::read(data.path().join("wizard.log")).unwrap_or_default();
    let settings = settings.unwrap_or_else(|error| panic!("{error}: {}", String::from_utf8_lossy(&log)));
    assert_eq!(settings["pages"][0]["questions"][0]["name"], "hard_mode");
    assert_eq!(settings["presets"][1]["title"], "The True Way To Play");
    assert_eq!(ap.checks(&game, &json!({})).await.unwrap(), Some(6));
    assert_eq!(ap.checks(&game, &json!({ "trap_chance": "nonsense" })).await.unwrap(), None);
    assert_eq!(ap.checks(&game, &settings["presets"][1]["options"]).await.unwrap(), Some(7));
}

/// A Super Nintendo game that does nothing at all still has to open in BizHawk and be found by Archipelago, through SNI.
#[tokio::test]
async fn snes_games_connect() {
    let (Ok(runtime), Ok(_)) = (std::env::var("FRAPELAGO_RUNTIME"), std::env::var("FRAPELAGO_TEST_PLAY")) else {
        eprintln!("skipped: FRAPELAGO_RUNTIME and FRAPELAGO_TEST_PLAY are not set");
        return;
    };
    let mut rom = vec![0u8; 0x8000];
    rom[..2].copy_from_slice(&[0x80, 0xfe]); // jump to itself, forever
    rom[0x7fc0..0x7fd5].copy_from_slice(b"FRAPELAGO TEST       ");
    rom[0x7fd5..0x7fdc].copy_from_slice(&[0x20, 0, 5, 0, 1, 0, 0]);
    rom[0x7fdc..0x7fe0].copy_from_slice(&[0xff, 0xff, 0, 0]);
    rom[0x7ffc..0x7ffe].copy_from_slice(&[0x00, 0x80]);
    let data = tempfile::tempdir().unwrap();
    std::fs::write(data.path().join("test.sfc"), rom).unwrap();
    let ap = Archipelago::new(runtime.as_ref(), data.path());
    let mut game = games::find("APQuest").unwrap();
    let wanted = GameFile { setting: "test.rom".into(), title: "Test".into(), md5s: vec![], page: None, has: None };
    game.play = Play::Console(Console { rom: None, files: vec![wanted.clone()], snes: true, own: None, dolphin: None, page: None, make: None, cores: Default::default() });
    assert_eq!(ap.missing(&game).len(), 1);
    ap.show_file(&wanted, &data.path().join("test.sfc")).unwrap();
    assert!(ap.missing(&game).is_empty());
    let connection = Connection { address: "localhost:1".into(), name: "Żaba".into(), game: game.game.clone() };
    let mut child = ap.play(&game, &connection, None, "TEST").await.unwrap().unwrap();
    let mut log = String::new();
    for _ in 0..120 {
        tokio::time::sleep(std::time::Duration::from_secs(1)).await;
        log = std::fs::read_to_string(data.path().join("play.log")).unwrap_or_default();
        if log.contains("Attached to") || child.try_wait().unwrap().is_some() {
            break;
        }
    }
    let seen = log.contains("Attached to");
    if !seen {
        look();
    }
    let _ = child.kill().await;
    assert!(seen, "{log}");
}

/// A GameCube game that only says it's Mario Kart: Double Dash still has to open in Dolphin and be found by the add-on.
#[tokio::test]
async fn gamecube_games_connect() {
    let (Ok(runtime), Ok(_)) = (std::env::var("FRAPELAGO_RUNTIME"), std::env::var("FRAPELAGO_TEST_PLAY")) else {
        eprintln!("skipped: FRAPELAGO_RUNTIME and FRAPELAGO_TEST_PLAY are not set");
        return;
    };
    // Writes "GM4E01" where every game has its name, and then jumps to the same place forever.
    let code: [u32; 7] = [0x3c60_8000, 0x3c80_474d, 0x6084_3445, 0x9083_0000, 0x3c80_3031, 0x9083_0004, 0x4800_0000];
    let mut program = vec![0u8; 0x100];
    let mut put = |at: usize, value: u32| program[at..at + 4].copy_from_slice(&value.to_be_bytes());
    put(0x00, 0x100); // where the code is in the file, where it goes, its size, and where to start
    put(0x48, 0x8000_3100);
    put(0x90, 0x20);
    put(0xe0, 0x8000_3100);
    program.extend(code.iter().flat_map(|c| c.to_be_bytes()));
    program.resize(0x120, 0);
    let data = tempfile::tempdir().unwrap();
    std::fs::write(data.path().join("test.dol"), program).unwrap();
    let ap = Archipelago::new(runtime.as_ref(), data.path());
    ap.prepare().await.unwrap();
    let mut game = games::find("Mario Kart Double Dash").unwrap();
    let Play::Console(Console { files, dolphin: Some(dolphin), .. }) = &mut game.play else { panic!("{:?}", game.play) };
    dolphin.settings = vec!["Dolphin.Core.GFXBackend=Null".into(), "Dolphin.Core.DSPHLE=True".into(), "Dolphin.DSP.Backend=No Audio Output".into()]; // this computer has neither
    ap.show_file(&files[0], &data.path().join("test.dol")).unwrap();
    let connection = Connection { address: "localhost:1".into(), name: "Żaba".into(), game: game.game.clone() };
    let mut child = ap.play(&game, &connection, None, "TEST").await.unwrap().unwrap();
    let mut log = String::new();
    for _ in 0..90 {
        tokio::time::sleep(std::time::Duration::from_secs(1)).await;
        log = std::fs::read_to_string(data.path().join("play.log")).unwrap_or_default();
        if log.contains("Patch Applied") || child.try_wait().unwrap().is_some() {
            break;
        }
    }
    let seen = log.contains("Patch Applied");
    if !seen {
        look();
    }
    let _ = child.kill().await;
    assert!(seen, "{log}");
}

/// Show what is on the screen, to find out from a log why a game didn't connect.
fn look() {
    let look = "xwininfo -root -tree | grep '\"'; import -window root -resize 700x -colors 32 /tmp/shot.png; echo SHOT; base64 -w0 /tmp/shot.png; echo";
    let _ = if cfg!(windows) {
        std::process::Command::new("powershell").args(["-ExecutionPolicy", "Bypass", "-File", "../tools/screen.ps1"]).status()
    } else {
        std::process::Command::new("sh").args(["-c", look]).status()
    };
}
