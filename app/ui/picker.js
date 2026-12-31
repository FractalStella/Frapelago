/* Picking a game out of the whole list. */
const SHOWN = 60;

/** How much of the setup we can do, best first. */
function effort({ play, broken, made_on, own }) {
  const { recipe } = play, windows = !WINDOWS && recipe?.windows_only;
  if (windows) return { order: 8, text: "Only works on Windows." };
  if (broken) return { order: 9, text: "Can't be played right now. Its author has to fix it first." };
  if (play.guided) return { order: 3, text: "You set this one up with a guide." };
  if (made_on) return { order: 2, text: "You make this one on a web page, with your own copy. The rest is done for you." };
  if (play.console && !play.console.rom) return { order: 2, text: "Needs your own copy as a file. The rest is done for you." };
  const rest = (recipe?.once || "").length > 160 ? "A few steps to do yourself." : "The rest is done for you.";
  if (recipe?.files?.some(f => !f.page)) return { order: 2, text: `Needs your own copy as a file${recipe.files.some(f => /^your /.test(f.title)) ? ", and one from the console itself" : ""}. ${rest}` };
  if (play.steam || recipe?.steam) return { order: 1, text: `Needs the game from Steam. ${rest}` };
  if (own) return { order: 2, text: `Needs ${own}. ${rest}` };
  if (recipe?.program) return { order: 2, text: `Needs the game on your computer. ${rest}` };
  if (rest !== "The rest is done for you.") return { order: 1, text: `Free. ${rest}` };
  return { order: 0, text: "Free, and set up for you." };
}

function card(game, chosen) {
  const button = el("button", { type: "button", className: "game" }, game.title,
    el("small", {}, game.about), el("small", { className: effort(game).order < 3 ? "good" : "" }, effort(game).text),
    !game.stable && !game.broken && el("small", { className: "warn" }, "Still rough: it may break partway through."),
    game.adult && el("small", { className: "warn" }, "18+ or unrated"));
  button.disabled = Boolean(game.broken) || effort(game).order === 8;
  button.addEventListener("click", async () => {
    say(""); button.disabled = true; button.firstChild.textContent = "Getting the settings…";
    try { await chosen(); } catch (error) { say(error); }
    button.disabled = Boolean(game.broken); button.firstChild.textContent = game.title;
  });
  return button;
}

/** Letters and numbers only, so "pokemon" finds "Pokémon". */
const simple = text => text.normalize("NFKD").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();

/** What people also call them. Any game can be found by its first letters too, like "gta" and "botw". */
const ALSO = { "grand theft auto": "gta", "the legend of zelda ocarina": "oot", "the legend of zelda majora": "mm", "a link to the past": "alttp lttp", "final fantasy": "ff", "dark souls": "ds", "counter strike": "cs", "pokemon": "pkmn", "kingdom hearts": "kh", "super mario world": "smw",
  "super mario 64": "sm64", "mega man": "megaman rockman", "metal gear": "mgs", "resident evil": "re biohazard", "minecraft": "mc", "league of legends": "lol", "world of warcraft": "wow", "teamfight": "tft", "old school runescape": "osrs", "hollow knight": "hk", "binding of isaac": "tboi", "donkey kong country": "dkc", "symphony of the night": "sotn" };
const ROMAN = { i: 1, ii: 2, iii: 3, iv: 4, v: 5, vi: 6, vii: 7, viii: 8, ix: 9, x: 10, xii: 12, xiii: 13 };
function names({ title, game }) {
  const plain = simple(`${title} ${game}`), words = simple(title).split(" ");
  const numbers = plain.split(" ").map(w => ROMAN[w] || "").join(" "), also = Object.entries(ALSO).filter(([name]) => plain.includes(name)).map(([, short]) => short);
  const number = words.map(w => ROMAN[w] || (/^\d+$/.test(w) ? w : "")).find(Boolean) || "";
  return [plain, plain.replaceAll(" ", ""), numbers, words.map(w => ROMAN[w] || w[0]).join(""), ...also, ...also.flatMap(a => a.split(" ").map(s => s + number))].join(" ");
}

function picker(code) {
  clearInterval(timer); current = null;
  let most = SHOWN;
  for (const g of games) g.names ??= names(g);
  const search = el("input", { type: "search", placeholder: "Search for a game", autocomplete: "off", spellcheck: false, "aria-label": "Search for a game" });
  const easy = el("input", { type: "checkbox" });
  const list = el("div", { className: "games" }), more = el("button", { type: "button" }, "Show more"), found = el("p", { className: "soft", role: "status" });
  const ordered = [...games].sort((a, b) => effort(a).order - effort(b).order || b.stable - a.stable || a.title.localeCompare(b.title));

  function draw() {
    const words = simple(search.value).split(" ");
    const fits = ordered.filter(g => (!easy.checked || effort(g).order < 3) && words.every(w => g.names.includes(w)));
    list.replaceChildren(...fits.slice(0, most).map(g => card(g, () => wizard(code, g, () => lobby(code)))));
    more.hidden = fits.length <= most;
    found.textContent = fits.length ? `${fits.length} ${fits.length === 1 ? "game" : "games"}` : "No game with that name here. Try a shorter piece of it.";
  }
  search.addEventListener("input", () => { most = SHOWN; draw(); });
  easy.addEventListener("change", draw);
  more.addEventListener("click", () => { most += SHOWN; draw(); });
  show("picker",
    el("div", { className: "top" }, el("h1", {}, "Pick your game"), search, el("button", { type: "button", className: "link", onclick: () => lobby(code) }, "Back")),
    el("div", { className: "row filters" }, el("label", {}, easy, "Only games set up for me"), found),
    list, more);
  draw(); search.focus(); scrollTo(0, 0);
}
