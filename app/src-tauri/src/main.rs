#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
//! The window around `frapelago-core`. Each command here is one thing a player can do.

use std::{collections::HashMap, sync::Mutex};

use frapelago_core::{archipelago::{Archipelago, Heard, Waiting}, games::{self, Game, GameFile, Play}, playing, lobby::{self, clean_code, Connection, Lobby, Server}, steam, store::{Saved, Store}, Error, Result};
use serde_json::Value;
use tauri::{AppHandle, Emitter, Manager, State};
use tauri_plugin_deep_link::DeepLinkExt;
use tauri_plugin_dialog::DialogExt;

struct App {
    server: Server,
    store: Store,
    archipelago: Archipelago,
    /// Creating a game and starting one both touch the same files, so they take turns.
    busy: tokio::sync::Mutex<()>,
    invite: Mutex<Option<String>>,
    /// The mods whose page the player opened, by their setting. We look for them in the downloads.
    waiting: Mutex<HashMap<String, Waiting>>,
    /// How large the window was before it became the small one that stays in front of the game.
    before: Mutex<Option<(tauri::PhysicalSize<u32>, bool)>>,
}

#[tauri::command]
fn saved(app: State<App>) -> Saved {
    app.store.load()
}

#[tauri::command]
fn all_games() -> Vec<Game> {
    games::all()
}

/// The invite that opened the app, once.
#[tauri::command]
fn opened_with(app: State<App>) -> Option<String> {
    app.invite.lock().unwrap().take()
}

#[tauri::command]
fn invite_link(app: State<App>, code: String) -> String {
    app.server.invite(&code)
}

#[tauri::command]
async fn new_game(app: State<'_, App>, name: String) -> Result<String> {
    let seat = app.server.create(&name).await?;
    app.store.add(&name, &seat)?;
    Ok(seat.code)
}

#[tauri::command]
async fn join(app: State<'_, App>, invite: String, name: String) -> Result<String> {
    let code = clean_code(&invite)?;
    if app.store.seat(&code).is_ok() {
        return Ok(code); // already in: clicking the invite again just goes back there
    }
    let seat = app.server.join(&code, &name).await?;
    app.store.add(&name, &seat)?;
    Ok(seat.code)
}

#[tauri::command]
async fn lobby(app: State<'_, App>, code: String) -> Result<Lobby> {
    app.server.show(&app.store.seat(&code)?).await
}

#[tauri::command]
async fn choose(app: State<'_, App>, code: String, game: String, options: Value, ready: bool) -> Result<Lobby> {
    app.server.choose(&app.store.seat(&code)?, &games::find(&game)?.game, &options, ready).await
}

#[tauri::command]
async fn settings(app: State<'_, App>, game: String) -> Result<Value> {
    let _turn = app.busy.lock().await;
    app.archipelago.settings(&games::find(&game)?).await
}

#[tauri::command]
async fn checks(app: State<'_, App>, game: String, options: Value) -> Result<Option<u64>> {
    app.archipelago.checks(&games::find(&game)?, &options).await
}

#[tauri::command]
async fn close_settings(app: State<'_, App>) -> Result<()> {
    app.archipelago.close_settings().await;
    Ok(())
}

#[tauri::command]
async fn leave(app: State<'_, App>, code: String) -> Result<()> {
    let seat = app.store.seat(&code)?;
    if app.server.show(&seat).await.is_ok_and(|l| l.state == "open") {
        app.server.leave(&seat).await?;
    }
    app.archipelago.forget(&code);
    app.store.remove(&code)
}

/// As the host, take someone out who isn't coming back.
#[tauri::command]
async fn remove(app: State<'_, App>, code: String, name: String) -> Result<()> {
    app.server.remove(&app.store.seat(&code)?, &name).await
}

/// Whether there's a newer version of this app to get.
#[tauri::command]
async fn newer() -> bool {
    lobby::newer("https://github.com/FractalStella/Frapelago/releases/latest").await
}

#[tauri::command]
fn get_newest(app: State<App>) -> Result<()> {
    steam::open(&app.server.home())
}

#[tauri::command]
async fn start(app: State<'_, App>, code: String) -> Result<()> {
    let _turn = app.busy.lock().await;
    let seat = app.store.seat(&code)?;
    let lobby = app.server.show(&seat).await?;
    if let Some(waiting) = lobby.players.iter().find(|p| !p.ready) {
        return Err(Error(format!("{} isn't ready yet.", waiting.name)));
    }
    for player in &lobby.players {
        app.archipelago.install_addon(&games::find(player.game.as_deref().unwrap_or(""))?).await?;
    }
    let made = app.archipelago.create_game(&lobby.players).await?;
    let now = app.server.show(&seat).await?;
    if serde_json::to_value(&now.players).ok() != serde_json::to_value(&lobby.players).ok() {
        return Err(Error("Someone joined or changed their game while you were starting. Press Start again when everyone is ready.".into()));
    }
    app.server.start(&seat, made).await
}


/// What the player still has to get or show us before they can play this game.
#[derive(serde::Serialize)]
struct Needs {
    steam: bool,
    /// The game isn't in Steam, so the player has to show us its folder.
    folder: bool,
    /// What that folder is, if it isn't just the game's.
    place: Option<String>,
    windows: bool,
    /// Mods from Steam's Workshop the player still has to press Subscribe for.
    workshop: Vec<u64>,
    files: Vec<GameFile>,
    /// For the mods whose page was opened: what came into the downloads folder so far.
    heard: HashMap<String, Heard>,
}

#[tauri::command]
async fn needs(handle: AppHandle, app: State<'_, App>, game: String) -> Result<Needs> {
    let game = games::find(&game)?;
    let (steam, folder, windows, workshop) = match &game.play {
        Play::Steam(about) => (app.archipelago.installed(about).is_none(), false, false, vec![]),
        Play::Recipe(recipe) => {
            let missing = app.archipelago.recipe_folder(&game, recipe).is_none();
            (missing && recipe.steam.is_some(), missing && recipe.steam.is_none() && recipe.program.is_some(), recipe.windows_only && !cfg!(windows), app.archipelago.missing_from_workshop(&game, recipe))
        }
        _ => (false, false, false, vec![]),
    };
    let place = match &game.play { Play::Recipe(recipe) => recipe.place.clone(), _ => None };
    // This is asked every other second, so when something else is going on, the next time will do.
    if let (Ok(_turn), Ok(mut waiting), Ok(downloads)) = (app.busy.try_lock(), app.waiting.try_lock(), handle.path().download_dir()) {
        for file in app.archipelago.missing(&game) {
            if waiting.get_mut(&file.setting).is_some_and(|w| app.archipelago.notice(&file, &downloads, w)) {
                waiting.remove(&file.setting);
                if let Some(window) = handle.get_webview_window("main") { // they're still looking at their browser
                    let _ = window.request_user_attention(Some(tauri::UserAttentionType::Informational));
                }
            }
        }
    }
    let files = app.archipelago.missing(&game);
    let heard = app.waiting.lock().unwrap().iter().filter(|(s, _)| files.iter().any(|f| f.setting == **s)).map(|(s, w)| (s.clone(), w.heard.clone())).collect();
    Ok(Needs { steam, folder, place, windows, workshop, files, heard })
}

/// What the host still has to show us before this shared game can be created: files, and whose game each is for.
#[tauri::command]
async fn needs_to_create(app: State<'_, App>, games: Vec<String>) -> Result<Vec<(String, GameFile)>> {
    let mut missing = vec![];
    for name in games {
        let game = games::find(&name)?;
        missing.extend(app.archipelago.missing_to_create(&game).into_iter().map(|file| (name.clone(), file)));
    }
    Ok(missing)
}

/// Let the player show us their copy of a console game. False if they changed their mind.
#[tauri::command]
async fn pick_file(handle: AppHandle, app: State<'_, App>, game: String, setting: String) -> Result<bool> {
    let game = games::find(&game)?;
    let wanted = [app.archipelago.missing(&game), app.archipelago.missing_to_create(&game)].concat().into_iter().find(|f| f.setting == setting);
    let Some(wanted) = wanted else { return Ok(true) };
    let Some(file) = ask_for_file(&handle, &wanted.title).await else { return Ok(false) };
    app.archipelago.show_file(&wanted, &file).map(|_| true)
}

async fn ask_for_file(handle: &AppHandle, title: &str) -> Option<std::path::PathBuf> {
    let (send, picked) = tokio::sync::oneshot::channel();
    handle.dialog().file().set_title(format!("Where is {title}?")).pick_file(move |file| drop(send.send(file)));
    picked.await.ok().flatten()?.into_path().ok()
}

/// Take in the settings that a game's own page made. Nothing if the player changed their mind.
#[tauri::command]
async fn pick_settings(handle: AppHandle, app: State<'_, App>, game: String) -> Result<Option<Value>> {
    let Some(file) = ask_for_file(&handle, "the settings file").await else { return Ok(None) };
    app.archipelago.read_settings(&games::find(&game)?, &file).await.map(Some)
}

/// Take in the game that a game's own page made. It makes a new one each time, so an earlier one won't do.
#[tauri::command]
async fn pick_made(handle: AppHandle, app: State<'_, App>, game: String) -> Result<bool> {
    let Play::Console(console) = games::find(&game)?.play else { return Ok(false) };
    let Some(file) = ask_for_file(&handle, &console.files[0].title).await else { return Ok(false) };
    app.archipelago.show_file(&console.files[0], &file).map(|_| true)
}

/// Open a page about a game, from our own list.
#[tauri::command]
fn open_page(game: String, files: bool) -> Result<()> {
    let game = games::find(&game)?;
    let page = match game.play {
        _ if game.made_on.is_some() => game.made_on.map(|m| m.page),
        Play::Guided(guided) => if files { guided.files } else { guided.guide },
        Play::Steam(about) => about.guide,
        Play::Recipe(recipe) => recipe.guide,
        _ => None,
    };
    match page {
        Some(page) if page.starts_with("https://") => steam::open(&page),
        _ => Err(Error("This game has no page to open.".into())),
    }
}

/// Open the page where the player gets a mod that only its own site may hand out.
#[tauri::command]
fn open_file_page(app: State<'_, App>, game: String, setting: String) -> Result<()> {
    let file = app.archipelago.missing(&games::find(&game)?).into_iter().find(|f| f.setting == setting);
    match file.and_then(|f| f.page).filter(|p| p.starts_with("https://")) {
        Some(page) => {
            steam::open(&page)?;
            app.waiting.lock().unwrap().entry(setting).or_insert_with(Waiting::new);
            Ok(())
        }
        None => Err(Error("This has no page to open.".into())),
    }
}

/// Open a site that our own words about a game name.
#[tauri::command]
fn open_link(game: String, link: String) -> Result<()> {
    match games::find(&game)?.play {
        Play::Recipe(recipe) if link.contains('.') && recipe.once.as_ref().is_some_and(|o| o.contains(&link)) => steam::open(&format!("https://{link}")),
        _ => Err(Error("This has no page to open.".into())),
    }
}

/// The window where Steam keeps a game's betas and cloud saves.
#[tauri::command]
fn steam_properties(game: String) -> Result<()> {
    steam::ask(&format!("gameproperties/{}", steam_app(&games::find(&game)?)?))
}

fn steam_app(game: &Game) -> Result<u32> {
    match &game.play {
        Play::Steam(about) => Some(about.app),
        Play::Recipe(recipe) => recipe.steam,
        _ => None,
    }.ok_or(Error("That game doesn't come from Steam.".into()))
}

/// A small window that stays in front of the game, for what the player has to type in it. Or back to how it was.
#[tauri::command]
fn float(window: tauri::WebviewWindow, app: State<App>, on: bool) -> Result<()> {
    let mut before = app.before.lock().unwrap();
    let (size, least) = if on {
        if before.is_none() {
            *before = Some((window.inner_size().unwrap_or(tauri::PhysicalSize::new(960, 680)), window.is_maximized().unwrap_or(false)));
        }
        let _ = window.unmaximize();
        (tauri::Size::Logical(tauri::LogicalSize::new(420.0, 380.0)), tauri::LogicalSize::new(320.0, 200.0))
    } else {
        let (size, large) = before.take().unwrap_or((tauri::PhysicalSize::new(960, 680), false));
        if large {
            let _ = window.maximize();
        }
        (tauri::Size::Physical(size), tauri::LogicalSize::new(640.0, 520.0))
    };
    window.set_min_size(Some(least)).and_then(|_| window.set_always_on_top(on)).map_err(|_| Error("The window can't do that here.".into()))?;
    if !window.is_maximized().unwrap_or(false) {
        let _ = window.set_size(size);
    }
    Ok(())
}

#[tauri::command]
fn open_workshop(id: u64) -> Result<()> {
    steam::ask(&format!("url/CommunityFilePage/{id}"))
}

#[tauri::command]
async fn connection(app: State<'_, App>, code: String) -> Result<Connection> {
    app.server.connect(&app.store.seat(&code)?).await
}

/// Put the player's own game file in their downloads, for games they set up themselves.
#[tauri::command]
async fn save_patch(handle: AppHandle, app: State<'_, App>, code: String) -> Result<String> {
    let seat = app.store.seat(&code)?;
    let game = games::find(&app.server.connect(&seat).await?.game)?;
    let folder = handle.path().download_dir().map_err(|_| Error("Couldn't find your downloads folder.".into()))?;
    let file = app.archipelago.save_patch(&game, app.server.patch(&seat).await?, &folder, &code)?;
    let _ = steam::open(&folder.to_string_lossy());
    Ok(file.file_name().unwrap_or_default().to_string_lossy().into())
}

#[tauri::command]
fn get_in_steam(game: String) -> Result<()> {
    steam::ask(&format!("install/{}", steam_app(&games::find(&game)?)?))
}

/// Let the player show us where a game is. False if they changed their mind.
#[tauri::command]
async fn find_myself(handle: AppHandle, app: State<'_, App>, game: String) -> Result<bool> {
    let game = games::find(&game)?;
    let (send, picked) = tokio::sync::oneshot::channel();
    handle.dialog().file().set_title("Where is the game?").pick_folder(move |folder| drop(send.send(folder)));
    let Some(folder) = picked.await.ok().flatten().and_then(|f| f.into_path().ok()) else { return Ok(false) };
    match &game.play {
        Play::Steam(about) => app.archipelago.show_folder(about, &folder),
        Play::Recipe(recipe) => app.archipelago.show_recipe_folder(&game, recipe, &folder),
        _ => Err(Error("That game doesn't have a folder to show.".into())),
    }.map(|_| true)
}

#[tauri::command]
async fn play(app: State<'_, App>, code: String) -> Result<()> {
    let turn = app.busy.lock().await;
    let seat = app.store.seat(&code)?;
    let connection = app.server.connect(&seat).await?;
    let game = games::find(&connection.game)?;
    let patch = if app.server.show(&seat).await?.has_patch { Some(app.server.patch(&seat).await?) } else { None };
    let opened = app.archipelago.play(&game, &connection, patch, &code).await?;
    drop(turn);
    // Without this, a game that can't open looks like a button that does nothing.
    let Some(mut program) = opened else { return Ok(()) };
    match tokio::time::timeout(std::time::Duration::from_secs(8), program.wait()).await {
        Ok(Ok(ended)) if !ended.success() => Err(Error(match &game.play {
            Play::Guided(_) if cfg!(windows) => "This game's helper closed right away. It may need the game set up first, so check the steps in the guide.",
            Play::Guided(_) => "This game's helper closed right away. It may need the game set up first, and some helpers only work on Windows.",
            _ => "The game closed right away. Press Play to try again.",
        }.into())),
        _ => Ok(()),
    }
}

fn open_invite(handle: &AppHandle, link: String) {
    *handle.state::<App>().invite.lock().unwrap() = Some(link);
    if let Some(window) = handle.get_webview_window("main") {
        let _ = window.show().and_then(|_| window.unminimize());
        let _ = window.set_focus();
    }
    let _ = handle.emit("invite", ());
}

/// A web page in a window of its own, with a script its author wrote for players to add to it. Browsers only take those
/// after installing an extension. What the page keeps, such as where to connect, stays apart for each shared game.
fn show_page(words: &[String]) {
    let [address, script, folder, to, kept @ ..] = words else { return };
    let address: tauri::Url = address.parse().expect("not a web page");
    let script = std::fs::read_to_string(script).expect("the page's script is missing");
    let about = script.split("==/UserScript==").next().unwrap_or_default();
    let kept: Vec<(&str, &str)> = kept.iter().filter_map(|k| k.split_once('=')).collect();
    let run = if about.contains("@top-level-await") { format!("(async () => {{\n{script}\n}})()") } else { script.clone() };
    let when = if about.contains("document-start") { "run()" } else { "document.readyState === 'complete' ? run() : addEventListener('load', run)" };
    let script = format!("if (location.hostname === {} && !window.frapelago) {{ window.frapelago = true; (to => {{\n{}\n}})({to}); const kept = {}; for (const [key, value] of kept) if (key[0] !== '#') localStorage.setItem(key, value); SHIMS const run = () => {{\n{run}\n}}; {when}; }}",
        serde_json::json!(address.host_str()), games::CONNECT_PAGE, serde_json::json!(kept));
    // What browsers' extensions add for such scripts, and typing in where to connect once there's a place for it.
    const SHIMS: &str = "Object.assign(window, { unsafeWindow: window, GM_info: { script: {} }, GM_addStyle: css => document.head.append(Object.assign(document.createElement('style'), { textContent: css })), \
        GM_setValue: (key, value) => localStorage.setItem('GM_' + key, JSON.stringify(value)), GM_getValue: (key, other) => JSON.parse(localStorage.getItem('GM_' + key) ?? 'null') ?? other }); \
        for (const [key, value] of kept.filter(k => k[0][0] === '#')) { const look = setInterval(() => { const box = document.querySelector(key); if (box) { clearInterval(look); box.value = value; \
        for (const what of ['input', 'change']) box.dispatchEvent(new Event(what, { bubbles: true })); } }, 500); }";
    let script = script.replace("SHIMS", SHIMS);
    let folder = std::path::PathBuf::from(folder);
    let mut context = tauri::generate_context!();
    context.config_mut().app.windows.clear();
    context.config_mut().app.with_global_tauri = false;
    tauri::Builder::default()
        .setup(move |app| {
            tauri::WebviewWindowBuilder::new(app, "page", tauri::WebviewUrl::External(address)).title("Frapelago").inner_size(1200.0, 800.0)
                .data_directory(folder).initialization_script(script).build()?;
            Ok(())
        })
        .run(context)
        .expect("the window could not be opened");
}

fn main() {
    let words: Vec<String> = std::env::args().skip(1).collect();
    if words.first().is_some_and(|w| w == "--page") {
        return show_page(&words[1..]);
    }
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|handle, _, _| {
            if let Some(window) = handle.get_webview_window("main") {
                let _ = window.show().and_then(|_| window.unminimize());
                let _ = window.set_focus();
            }
        }))
        .plugin(tauri_plugin_deep_link::init())
        .plugin(tauri_plugin_dialog::init())
        .setup(|app| {
            let data = app.path().app_data_dir()?;
            std::fs::create_dir_all(&data)?;
            let runtime = match std::env::var_os("FRAPELAGO_RUNTIME") {
                Some(path) => path.into(),
                None => app.path().resource_dir()?,
            };
            let server = std::env::var("FRAPELAGO_SERVER").ok()
                .or(option_env!("FRAPELAGO_SERVER").filter(|s| !s.is_empty()).map(Into::into))
                .unwrap_or_else(|| "http://localhost:8788".into());
            app.manage(App {
                server: Server::new(&server),
                store: Store::new(&data),
                archipelago: Archipelago::new(&runtime, &data),
                busy: Default::default(),
                waiting: Default::default(),
                before: Default::default(),
                invite: Default::default(),
            });
            let handle = app.handle().clone();
            tauri::async_runtime::spawn(async move {
                // A game may still be open from before, so try again until everything is back as it was.
                loop {
                    let app = handle.state::<App>();
                    let turn = app.busy.lock().await;
                    if app.archipelago.tidy() {
                        break;
                    }
                    drop(turn);
                    tokio::time::sleep(std::time::Duration::from_secs(20)).await;
                }
            });
            #[cfg(target_os = "linux")]
            let _ = app.deep_link().register_all(); // an AppImage isn't installed, so it registers itself
            if let Ok(Some(links)) = app.deep_link().get_current() {
                if let Some(link) = links.first() {
                    open_invite(app.handle(), link.to_string());
                }
            }
            let handle = app.handle().clone();
            app.deep_link().on_open_url(move |event| {
                if let Some(link) = event.urls().first() {
                    open_invite(&handle, link.to_string());
                }
            });
            Ok(())
        })
        .on_window_event(|window, event| {
            // While a game is open its mod is on. Stay out of sight until it closes, and then put everything back.
            if let (tauri::WindowEvent::CloseRequested { api, .. }, true) = (event, playing::any()) {
                api.prevent_close();
                let _ = window.hide();
                let window = window.clone();
                tauri::async_runtime::spawn(async move {
                    while playing::any() {
                        tokio::time::sleep(std::time::Duration::from_secs(3)).await;
                    }
                    if !window.is_visible().unwrap_or(false) {
                        window.app_handle().exit(0);
                    }
                });
            }
        })
        .invoke_handler(tauri::generate_handler![
            saved, all_games, opened_with, invite_link, new_game, join, lobby, choose, settings, checks, close_settings, leave, remove, newer, get_newest, start, needs, needs_to_create, pick_file, pick_settings, pick_made, open_page, open_workshop, open_link, steam_properties, float, open_file_page, connection, save_patch, get_in_steam, find_myself, play
        ])
        .run(tauri::generate_context!())
        .expect("the window could not be opened");
}
