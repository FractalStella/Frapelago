//! Games that ask for the address and the name themselves, and how they get the right ones anyway.
//!
//! Mods for .NET games nearly all connect through one library, which tools/changer changes. Others start out with
//! Archipelago's usual address in the box. That becomes this computer's own, where hooks/relay.py listens and passes
//! everything on to the right place, under the right name.

use std::io::Read;
use std::path::{Path, PathBuf};

use memchr::memmem::find_iter;

use crate::archipelago::{Archipelago, DISK};
use crate::{OrSay, Result};

const USUAL: &str = "archipelago.gg";
/// This computer's own address, in as many letters as the usual one has. Windows doesn't know the one with zeros, and
/// Linux, which Proton asks too, doesn't know the one in brackets.
const HERE: &str = if cfg!(windows) { "[0:0:0:0:0::1]" } else { "127.000.000.01" };
const HERE_WITH_PORT: &str = "localhost:38281";
const PORT: &str = "38281";
/// Files that people can read may change length, so they get the plain words.
const TEXT: &[&str] = &["lua", "gd", "py", "js", "json", "ini", "cfg", "toml", "txt", "xml", "yaml", "yml", "meow", "rpy", "conf"];

/// What was done to one game's files.
#[derive(Debug, Default)]
pub struct Connected {
    /// How many connect to the right place whatever is typed.
    pub always: usize,
    /// How many start out with this computer in the box.
    pub start: usize,
}

/// Where a mod starts out connecting to becomes this computer. None if this file doesn't say.
fn start_here(bytes: &[u8], text: bool) -> Option<Vec<u8>> {
    let mut found = false;
    let mut after = bytes.to_vec();
    if text {
        let plain = std::str::from_utf8(bytes).ok()?;
        let address = regex::Regex::new(r#"(["'=:\s])archipelago\.gg(?::\d{0,5})?(["'\s,;]|$)"#).unwrap();
        return address.is_match(plain).then(|| address.replace_all(plain, |all: &regex::Captures| {
            format!("{}{}{}", &all[1], if all[0].contains("gg:") { HERE_WITH_PORT } else { "localhost" }, &all[2])
        }).into_owned().into_bytes());
    }
    for wide in [1, 2] {
        let spell = |text: &str| -> Vec<u8> { text.bytes().flat_map(|b| [b, 0].into_iter().take(wide)).collect() };
        let letter = |at: usize| (0..wide).all(|i| i == 0 || bytes.get(at + i) == Some(&0)).then(|| bytes.get(at).copied()).flatten().unwrap_or(0);
        for at in find_iter(bytes, &spell(USUAL)) {
            // Part of a web page's address, or of a sentence.
            let before = if at >= wide { letter(at - wide) } else { 0 };
            if matches!(before, b'/' | b'.' | b'@' | b' ' | b'-') || before.is_ascii_alphanumeric() {
                continue;
            }
            let end = at + USUAL.len() * wide;
            let digits = (0..6).take_while(|i| letter(end + (i + 1) * wide).is_ascii_digit()).count();
            let new = match (letter(end), digits) {
                (b':', 5) => format!("{HERE}:{PORT}"),
                (b':', 0) => HERE_WITH_PORT.into(),
                (b':', _) | (b'/', _) | (b'.', _) | (b' ', _) | (b')', _) => continue,
                _ => HERE.into(),
            };
            let new = spell(&new);
            after[at..at + new.len()].copy_from_slice(&new);
            found = true;
        }
    }
    found.then_some(after)
}

/// Whether a file already starts out with this computer.
fn starts_here(bytes: &[u8]) -> bool {
    let wide: Vec<u8> = HERE_WITH_PORT.bytes().flat_map(|b| [b, 0]).collect();
    find_iter(bytes, HERE_WITH_PORT).next().is_some() || find_iter(bytes, &wide).next().is_some()
}

/// Set these in a settings file that is already there, and leave the rest of it alone.
pub(crate) fn merged(before: &str, new: &str, json: bool) -> String {
    if json {
        fn into(old: &mut serde_json::Value, new: serde_json::Value) {
            match (old, new) {
                (serde_json::Value::Object(old), serde_json::Value::Object(new)) => new.into_iter().for_each(|(name, value)| into(old.entry(name).or_insert(serde_json::Value::Null), value)),
                (old, new) => *old = new,
            }
        }
        let (Ok(mut old), Ok(new)) = (serde_json::from_str::<serde_json::Value>(before), serde_json::from_str(new)) else { return new.into() };
        if !old.is_object() {
            return serde_json::Value::to_string(&new);
        }
        into(&mut old, new);
        return if before.trim().contains('\n') { format!("{old:#}") } else { old.to_string() }; // some only read one line
    }
    if !new.contains('=') { // a name on one line and its value on the next
        let pairs = |text: &str| text.lines().map(String::from).collect::<Vec<_>>().chunks(2).map(|p| (p[0].clone(), p.get(1).cloned().unwrap_or_default())).collect::<std::collections::BTreeMap<_, _>>();
        let mut all = pairs(before);
        all.extend(pairs(new));
        return all.into_iter().map(|(name, value)| format!("{name}\n{value}\n")).collect();
    }
    let mut lines: Vec<String> = before.lines().map(String::from).collect();
    let head = |line: &str| line.trim().starts_with('[').then(|| line.trim().to_lowercase());
    let (mut section, mut title) = (String::new(), String::new());
    for line in new.lines().filter(|l| !l.trim().is_empty()) {
        if let Some(name) = head(line) {
            section = name;
            title = line.trim().into();
            continue;
        }
        let key = |line: &str| line.split_once('=').map(|(k, _)| k.trim().to_lowercase());
        let start = if section.is_empty() { Some(0) } else { lines.iter().position(|l| head(l).as_deref() == Some(&*section)).map(|at| at + 1) };
        let start = start.unwrap_or_else(|| { lines.push(title.clone()); lines.len() });
        let end = lines[start..].iter().position(|l| head(l).is_some()).map_or(lines.len(), |n| start + n);
        match lines[start..end].iter().position(|l| key(l).is_some() && key(l) == key(line)) {
            Some(at) => lines[start + at] = line.into(),
            None => lines.insert(start, line.into()),
        }
    }
    lines.join("\n") + "\n"
}

/// Where a game made with Unity keeps what it remembers. It says so in a small file, on two lines.
pub(crate) fn unity(folder: &Path, user: &Path) -> Option<PathBuf> {
    let about = std::fs::read_dir(folder).ok()?.flatten().find_map(|e| std::fs::read_to_string(e.path().join("app.info")).ok())?;
    let mut lines = about.lines().map(str::trim).filter(|l| !l.is_empty());
    let (company, game) = (lines.next()?, lines.next()?);
    let safe = |name: &str| !name.contains(['/', '\\', ':']) && name != "..";
    (safe(company) && safe(game)).then(|| user.join("AppData/LocalLow").join(company).join(game))
}

/// Where a game made with Godot keeps what it remembers. It's named inside the game.
pub(crate) fn godot(folder: &Path, roaming: &Path, home: &Path) -> Option<PathBuf> {
    let mut there: Vec<PathBuf> = std::fs::read_dir(folder).ok()?.flatten().map(|e| e.path()).filter(|p| p.is_file()).collect();
    let is = |path: &Path, kind: &str| path.extension().is_some_and(|e| e.eq_ignore_ascii_case(kind));
    let windows = cfg!(windows) || there.iter().any(|p| is(p, "exe"));
    there.sort_by_key(|p| (!is(p, "pck"), std::cmp::Reverse(std::fs::metadata(p).map_or(0, |m| m.len()))));
    for file in there {
        // The name, how long the value is, what kind it is, and the value.
        let Some(found) = settings(&file, &["application/config/name", "application/config/use_custom_user_dir", "application/config/custom_user_dir_name"]) else { continue };
        let safe = |name: &[u8]| String::from_utf8_lossy(name).trim().replace([':', '*', '?', '"', '<', '>', '|', '/', '\\'], "-");
        let Some(name) = &found[0] else { continue };
        let data = if windows { roaming.to_path_buf() } else { home.join(".local/share") };
        return Some(if found[1].as_deref() == Some(&[1]) {
            data.join(safe(found[2].as_ref().filter(|n| !n.is_empty()).unwrap_or(name)))
        } else {
            data.join(if windows { "Godot" } else { "godot" }).join("app_userdata").join(safe(name))
        });
    }
    None
}

/// Settings of a game made with Godot, out of its files. Those can be large, so this looks at a part at a time.
fn settings(file: &Path, names: &[&str]) -> Option<Vec<Option<Vec<u8>>>> {
    const PART: usize = 16 << 20;
    const MORE: usize = 4096;
    let mut file = std::fs::File::open(file).ok()?;
    let mut found = vec![None; names.len()];
    let mut bytes = vec![];
    loop {
        let had = bytes.len().saturating_sub(MORE);
        bytes.drain(..had);
        let before = bytes.len();
        (&mut file).take(PART as u64).read_to_end(&mut bytes).ok()?;
        for (name, found) in names.iter().zip(&mut found).filter(|(_, f)| f.is_none()) {
            *found = find_iter(&bytes, name).find_map(|at| {
                let number = |at: usize| Some(u32::from_le_bytes(bytes.get(at..at + 4)?.try_into().ok()?) as usize);
                let at = at + name.len();
                match number(at + 4)? & 0xffff {
                    1 => Some(vec![number(at + 8)? as u8]),
                    4 => Some(bytes.get(at + 12..at + 12 + number(at + 8).filter(|n| *n < 300)?)?.to_vec()),
                    _ => None,
                }
            });
        }
        if bytes.len() == before {
            return found[0].is_some().then_some(found);
        }
    }
}

/// Change one file inside a zip, which is how some games keep their mods.
pub(crate) fn in_zip(bytes: &[u8], inside: &str, change: impl Fn(&str) -> String) -> Result<Vec<u8>> {
    let mut old = zip::ZipArchive::new(std::io::Cursor::new(bytes)).or_say(DISK)?;
    let mut new = zip::ZipWriter::new(std::io::Cursor::new(vec![]));
    for i in 0..old.len() {
        let mut file = old.by_index(i).or_say(DISK)?;
        if !file.name().replace('\\', "/").ends_with(inside) {
            new.raw_copy_file(file).or_say(DISK)?;
            continue;
        }
        let mut data = vec![];
        std::io::copy(&mut file, &mut data).or_say(DISK)?;
        new.start_file(file.name(), zip::write::SimpleFileOptions::default()).or_say(DISK)?;
        std::io::Write::write_all(&mut new, change(&String::from_utf8_lossy(&data)).as_bytes()).or_say(DISK)?;
    }
    Ok(new.finish().or_say(DISK)?.into_inner())
}

impl Archipelago {
    /// Have a game's mods connect to what `from` says. If that doesn't work, the player can still type it in.
    pub(crate) async fn connect_mods(&self, from: &Path, files: Vec<PathBuf>) -> Connected {
        let is = |path: &PathBuf, kinds: &[&str]| path.extension().is_some_and(|e| kinds.iter().any(|k| e.eq_ignore_ascii_case(k)));
        let told = |path: &Path, what: &str| if cfg!(test) { println!("STARTS HERE {what}: {}", path.display()) };
        let mut done = Connected::default();
        let mut library = vec![];
        for path in files {
            if !std::fs::metadata(&path).is_ok_and(|m| m.len() < 300 << 20) {
                continue;
            }
            let Ok(bytes) = std::fs::read(&path) else { continue };
            if is(&path, &["dll", "exe"]) && find_iter(&bytes, "ArchipelagoSessionFactory").next().is_some() {
                library.push(path);
            } else if starts_here(&bytes) {
                done.start += 1;
                told(&path, "had it");
            } else if let Some(after) = start_here(&bytes, is(&path, TEXT)) {
                done.start += usize::from(std::fs::write(&path, after).is_ok());
                told(&path, "changed");
            }
        }
        if let (false, Ok(changer)) = (library.is_empty(), self.changer().await) {
            let mut command = tokio::process::Command::new(&changer[0]);
            command.args(&changer[1..]).arg("connect").arg(from).args(&library);
            #[cfg(windows)]
            command.creation_flags(0x0800_0000); // no black window
            if let Ok(told) = command.output().await {
                eprint!("{}", String::from_utf8_lossy(&told.stderr));
                done.always = String::from_utf8_lossy(&told.stdout).lines().count();
            }
        }
        done
    }

    /// Listen on this computer, and pass everything on to what `from` says for as long as that file is there.
    pub(crate) fn relay(&self, from: &Path) -> Result<()> {
        self.hook("relay")?.arg(from).stdin(std::process::Stdio::null()).stdout(std::process::Stdio::null()).stderr(std::process::Stdio::null()).kill_on_drop(false).spawn().or_say(DISK).map(|_| ())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_usual_address_becomes_this_computer() {
        let wide = |t: &str| t.bytes().flat_map(|b| [b, 0]).collect::<Vec<_>>();
        let here = |t: &str| start_here(t.as_bytes(), false).map(|b| String::from_utf8(b).unwrap());
        assert_eq!(here("\x00archipelago.gg:38281\x00").unwrap(), format!("\x00{HERE}:38281\x00"));
        assert_eq!(here("\x00archipelago.gg:12345\x00").unwrap(), format!("\x00{HERE}:38281\x00"));
        assert_eq!(here("\x00archipelago.gg:\x00").unwrap(), "\x00localhost:38281\x00");
        assert_eq!(here("\x00archipelago.gg\x00").unwrap(), format!("\x00{HERE}\x00"));
        assert_eq!(here("https://archipelago.gg/room"), None);
        assert_eq!(here("go to archipelago.gg for more"), None);
        assert_eq!(start_here(&wide("\x00archipelago.gg:38281\x00"), false).unwrap(), wide(&format!("\x00{HERE}:38281\x00")));
        assert_eq!(start_here(b"APHost = \"archipelago.gg:12345\"", true).unwrap(), b"APHost = \"localhost:38281\"");
        assert_eq!(start_here(b"see https://archipelago.gg/faq", true), None);
    }

    #[test]
    fn settings_are_added_to_what_is_there() {
        assert_eq!(merged("a = 1\n[x]\nb=2\n[y]\nb=3\n", "[y]\nb=4\nc=5\n[Z]\nd=6", false), "a = 1\n[x]\nb=2\n[y]\nc=5\nb=4\n[Z]\nd=6\n");
        assert_eq!(serde_json::from_str::<serde_json::Value>(&merged(r#"{"a":{"b":1,"c":2}}"#, r#"{"a":{"b":3}}"#, true)).unwrap(), serde_json::json!({"a":{"b":3,"c":2}}));
        assert_eq!(merged("", "{\"a\":1}", true), "{\"a\":1}");
    }

    #[test]
    fn a_godot_game_says_where_it_keeps_things() {
        let place = tempfile::tempdir().unwrap();
        let mut pack = b"GDPCxxxxECFG".to_vec();
        let text = |t: &str| [4u32.to_le_bytes().to_vec(), (t.len() as u32).to_le_bytes().to_vec(), t.as_bytes().to_vec()].concat();
        for (name, value) in [("application/config/name", text("My: Game")), ("application/run/main_scene", text("x"))] {
            pack.extend((name.len() as u32).to_le_bytes());
            pack.extend(name.bytes());
            pack.extend((value.len() as u32).to_le_bytes());
            pack.extend(value);
        }
        std::fs::write(place.path().join("game.pck"), &pack).unwrap();
        std::fs::write(place.path().join("game.exe"), "").unwrap();
        assert_eq!(godot(place.path(), Path::new("/r"), Path::new("/h")).unwrap(), Path::new("/r/Godot/app_userdata/My- Game"));
    }

    /// The usual address on this computer leads to the right place, under the right name, however it's spelled.
    #[tokio::test]
    async fn what_a_mod_starts_with_leads_to_the_right_place() {
        let Ok(runtime) = std::env::var("FRAPELAGO_RUNTIME") else { return eprintln!("skipped: FRAPELAGO_RUNTIME is not set") };
        const TRY: &str = r#"
import asyncio, json, os, sys, websockets
where, seen = sys.argv[1], []
async def server(game, *_):
    await game.send('[{"cmd": "RoomInfo"}]')
    async for text in game:
        seen.append(json.loads(text)[0]["name"])
        await game.send('[{"cmd": "Connected"}]')
async def main():
    async with websockets.serve(server, "127.0.0.1", 38399):
        for address in ("localhost", sys.argv[2], "127.0.0.1"):
            for _ in range(40):
                try:
                    async with websockets.connect(f"ws://{address}:38281") as game:
                        assert "RoomInfo" in await game.recv()
                        await game.send('[{"cmd": "Connect", "name": "Player1"}]')
                        assert "Connected" in await game.recv()
                    break
                except OSError as error:
                    last = error
                    await asyncio.sleep(0.5)
            else:
                sys.exit(f"{address}: {last}")
    print(seen)
    sys.exit(0 if seen == ["Mika"] * 3 else 1)
asyncio.run(main())
"#;
        let place = tempfile::tempdir().unwrap();
        let ap = Archipelago::new(runtime.as_ref(), &place.path().join("data"));
        ap.prepare().await.unwrap();
        let from = place.path().join("to.txt");
        std::fs::write(&from, "127.0.0.1\n38399\nMika\n").unwrap();
        ap.relay(&from).unwrap();
        let script = place.path().join("try.py");
        std::fs::write(&script, TRY).unwrap();
        let mut command = ap.hook("relay").unwrap();
        let program = command.as_std().get_program().to_owned();
        command = tokio::process::Command::new(program);
        let done = command.arg(&script).arg(&from).arg(HERE).env_remove("HTTP_PROXY").env_remove("http_proxy").output().await.unwrap();
        std::fs::remove_file(&from).unwrap(); // which also ends it
        assert!(done.status.success(), "{} {}", String::from_utf8_lossy(&done.stdout), String::from_utf8_lossy(&done.stderr));
    }
}
