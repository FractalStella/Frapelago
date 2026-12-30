/* Picking a game out of the whole list. */
const SHOWN = 60;

/** How much of the setup we can do, best first. */
function effort({ play, broken }) {
  if (broken) return { order: 9, text: "Can't be played right now. Its author has to fix it first." };
  if (play.guided) return { order: 3, text: "You set this one up with a guide." };
  if (play.console && !play.console.rom) return { order: 2, text: "Needs your own copy as a file. The rest is done for you." };
  if (play.steam) return { order: 1, text: "Needs the game from Steam. The rest is done for you." };
  return { order: 0, text: "Free, and set up for you." };
}

function card(game, chosen) {
  const button = el("button", { type: "button", className: "game" }, game.title,
    el("small", {}, game.about), el("small", { className: effort(game).order < 3 ? "good" : "" }, effort(game).text),
    !game.stable && !game.broken && el("small", { className: "warn" }, "Still rough: it may break partway through."),
    game.adult && el("small", { className: "warn" }, "18+ or unrated"));
  button.disabled = Boolean(game.broken);
  button.addEventListener("click", async () => {
    say(""); button.disabled = true; button.firstChild.textContent = "Getting the settings…";
    try { await chosen(); } catch (error) { say(error); }
    button.disabled = false; button.firstChild.textContent = game.title;
  });
  return button;
}

/** Letters and numbers only, so "pokemon" finds "Pokémon". */
const simple = text => text.normalize("NFKD").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();

function picker(code) {
  clearInterval(timer); current = null;
  let most = SHOWN;
  const search = el("input", { type: "search", placeholder: "Search for a game", autocomplete: "off", spellcheck: false, "aria-label": "Search for a game" });
  const easy = el("input", { type: "checkbox" }), adult = el("input", { type: "checkbox", checked: localStorage.getItem("adult") === "yes" });
  const list = el("div", { className: "games" }), more = el("button", { type: "button" }, "Show more"), found = el("p", { className: "soft", role: "status" });
  const ordered = [...games].sort((a, b) => effort(a).order - effort(b).order || b.stable - a.stable || a.title.localeCompare(b.title));

  function draw() {
    const words = simple(search.value).split(" ");
    const fits = ordered.filter(g => (adult.checked || !g.adult) && (!easy.checked || effort(g).order < 3) && words.every(w => simple(`${g.title} ${g.game}`).includes(w)));
    list.replaceChildren(...fits.slice(0, most).map(g => card(g, () => wizard(code, g, () => lobby(code)))));
    more.hidden = fits.length <= most;
    found.textContent = fits.length ? `${fits.length} ${fits.length === 1 ? "game" : "games"}` : "No game with that name. Try fewer letters.";
  }
  search.addEventListener("input", () => { most = SHOWN; draw(); });
  easy.addEventListener("change", draw);
  adult.addEventListener("change", () => { localStorage.setItem("adult", adult.checked ? "yes" : "no"); draw(); });
  more.addEventListener("click", () => { most += SHOWN; draw(); });
  show("picker",
    el("div", { className: "top" }, el("h1", {}, "Pick your game"), search),
    el("div", { className: "row filters" }, el("label", {}, easy, "Only games set up for me"), el("label", {}, adult, "Show 18+ and unrated games"), found),
    list, more, el("div", { className: "actions" }, el("button", { type: "button", className: "link", onclick: () => lobby(code) }, "Back")));
  draw(); search.focus(); scrollTo(0, 0);
}
