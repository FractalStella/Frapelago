const { invoke } = window.__TAURI__.core;
const screen = document.getElementById("screen");
const errorBox = document.getElementById("error");
let games = [], timer, current = null;

/** Make an element. Text only ever goes in as text, because names come from other people. */
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key in node) node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.filter(c => c !== null && c !== false));
  return node;
}

function show(className, ...nodes) { screen.className = className; screen.replaceChildren(...nodes.filter(Boolean)); }
function say(error) { errorBox.textContent = typeof error === "string" ? error : "Something went wrong. Please try again."; errorBox.hidden = !error; }

/** A button that shows what it's doing and can't be pressed twice. */
function action(label, busy, work, className = "") {
  const button = el("button", { className, type: "button" }, label);
  button.addEventListener("click", async () => {
    say(""); button.disabled = true; button.textContent = busy;
    try { await work(); } catch (error) { say(error); }
    button.disabled = false; button.textContent = label;
  });
  return button;
}

async function home() {
  clearInterval(timer); current = null;
  const saved = await invoke("saved");
  const name = el("input", { value: saved.name, maxLength: 16, autocomplete: "off", spellcheck: false });
  const invite = el("input", { placeholder: "Paste the link here", autocomplete: "off", spellcheck: false, "aria-label": "Invite link" });
  const joinButton = action("Join", "Joining…", async () => lobby(await invoke("join", { invite: invite.value, name: name.value })));
  invite.addEventListener("keydown", e => { if (e.key === "Enter") joinButton.click(); });
  show("home", el("div", { className: "words" },
    el("h1", { className: "logo" }, "Frapelago"),
    el("p", {}, "Everyone plays their own game. The things you find help your friends in theirs."),
    el("label", {}, "Your name", name),
    action("New game", "Making your game…", async () => lobby(await invoke("new_game", { name: name.value })), "main"),
    el("h2", {}, "Got an invite?"), el("div", { className: "row" }, invite, joinButton),
    saved.seats.length > 0 && el("h2", {}, "Your games"),
    saved.seats.length > 0 && el("ul", { className: "list" }, ...saved.seats.map(seat =>
      el("li", {}, el("span", { className: "code" }, seat.code), action("Open", "Opening…", () => lobby(seat.code)))))),
  star(bigStar(COLORS.slice(0, 6))));
}

/** The white star whose points take the given colours, in turn. */
function bigStar(colors) {
  return { depth: 4, points: [0, 1, 2, 3, 4, 5].map(i => colors[i % colors.length]) };
}

async function joinScreen(link) {
  clearInterval(timer); current = null;
  const saved = await invoke("saved");
  const code = link.replace(/\/+$/, "").split("/").pop().toUpperCase();
  if (saved.seats.some(s => s.code === code)) return lobby(code);
  const name = el("input", { value: saved.name, maxLength: 16, autocomplete: "off", spellcheck: false });
  const join = action("Join", "Joining…", async () => lobby(await invoke("join", { invite: link, name: name.value })), "main");
  name.addEventListener("keydown", e => { if (e.key === "Enter") join.click(); });
  show("home", el("div", { className: "words" }, el("h1", {}, "You're invited"), el("p", {}, "Pick a name your friends will recognise."),
    el("label", {}, "Your name", name), join, el("div", {}, el("button", { className: "link", onclick: home }, "Not now"))),
  star(bigStar(COLORS.slice(0, 6))));
  name.focus();
}

async function lobby(code) {
  clearInterval(timer); current = code;
  const link = await invoke("invite_link", { code });
  let drawn = "";
  const refresh = async () => {
    const data = await invoke("lobby", { code });
    const mine = games.find(g => g.game === data.players.find(p => p.name === data.you)?.game);
    data.missing = Boolean(mine?.play.steam) && !await invoke("installed", { game: mine.game });
    if (current !== code) return;
    const now = JSON.stringify(data);
    if (now !== drawn) { drawn = now; (data.state === "open" ? gathering : started)(data, link, refresh); }
  };
  try { await refresh(); } catch (error) { await home(); throw error; }
  timer = setInterval(() => refresh().then(() => say(""), say), 2000);
}

/** Everyone in the lobby has a star. It's an outline until they're ready. */
function crew(data) {
  return el("ul", { className: data.players.length > 5 ? "crew many" : "crew" }, ...data.players.map((p, i) => el("li", {},
    star({ id: `${data.code} ${p.name}`, core: p.ready ? COLORS[i % 8] : "#a8c8b0", depth: p.ready ? 3 : 0, wire: !p.ready, turn: i * .5 }, p.ready ? "" : "wait"),
    el("div", { className: p.ready ? "tag" : "tag wait" }, p.name, p.name === data.you ? " (you)" : "",
      el("small", {}, p.game || "picking a game…", p.ready && " ", p.ready && el("span", { className: "good" }, "✓ Ready"))))));
}

/** Shown while a game that comes from Steam isn't on this computer yet. */
function getIt(game, main) {
  return el("div", { className: "missing" }, el("p", {}, `You need ${game} from Steam. This page notices when it's installed.`),
    action("Get it in Steam", "Opening Steam…", async () => { await invoke("get_in_steam", { game }); await new Promise(r => setTimeout(r, 3000)); }, main),
    action("I have it, find it myself", "Pick the game's folder…", () => invoke("find_myself", { game }), "link"));
}

function gathering(data, link, refresh) {
  const me = data.players.find(p => p.name === data.you);
  const waiting = data.players.filter(p => !p.ready).map(p => p.name);
  const invite = el("input", { value: link.replace("https://", ""), readOnly: true, "aria-label": "Invite link", onfocus: e => e.target.select() });
  const copy = el("button", { type: "button" }, "Copy");
  copy.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(link); } catch { invite.select(); document.execCommand("copy"); }
    copy.textContent = "Copied"; setTimeout(() => copy.textContent = "Copy", 1500);
  });
  const start = action("Start", "Creating your game. This can take a minute…", async () => { await invoke("start", { code: data.code }); await refresh(); }, "main");
  if (waiting.length) { start.disabled = true; start.textContent = !me.ready ? "Pick your game first" : `Waiting for ${waiting.length === 1 ? waiting[0] : waiting.length + " players"}`; }
  show("lobby",
    el("div", { className: "top" }, el("h1", {}, me.host ? "Invite your friends" : "You're in"),
      me.host ? el("div", { className: "row" }, invite, copy) : el("p", {}, "Pick your game. It starts when everyone is ready.")),
    crew(data),
    el("h2", {}, "Your game"),
    el("div", { className: "games" }, ...games.map(g => {
      const pick = el("button", { type: "button", className: "game", "aria-pressed": String(me.game === g.game) },
        g.title, el("small", {}, g.about),
        !g.stable && el("small", { className: "warn" }, "Still rough: it may break partway through."));
      pick.addEventListener("click", async () => {
        say("");
        const label = pick.firstChild; label.textContent = "Getting the settings…"; pick.disabled = true;
        try { await wizard(data.code, g, () => lobby(data.code)); } catch (error) { say(error); }
        label.textContent = g.title; pick.disabled = false;
      });
      return pick;
    })),
    me.ready && me.game && el("p", { className: "yours" }, settingsLine(data.code, me.game)),
    data.missing && getIt(me.game, ""),
    me.host && start,
    el("div", { className: "actions" }, ...leave(data, me.host ? "Close this game" : "Leave")),
  );
}

function started(data) {
  const me = data.players.find(p => p.name === data.you);
  const name = (p, i) => {
    const tag = el("div", { className: "tag" }, p.name, el("small", {}, p.game));
    tag.style.color = NAMES[i % 8];
    return [i, tag];
  };
  const names = data.players.map(name), side = odd => el("div", { className: "side" }, ...names.filter(([i]) => i % 2 === odd).map(([, tag]) => tag));
  show("ready",
    el("div", { className: "together" }, side(0), star({ ...bigStar(data.players.map((_, i) => COLORS[i % 8])), glow: COLORS[0] }), side(1)),
    el("h1", {}, "Ready to play"), el("p", {}, `You're playing ${me.game}. Your progress is saved, so come back any time.`),
    data.missing ? getIt(me.game, "main") : action("Play", "Opening your game…", async () => { await invoke("play", { code: data.code }); await new Promise(r => setTimeout(r, 6000)); }, "main"),
    el("div", { className: "actions" }, el("button", { className: "link", onclick: home }, "Back")),
  );
}

function leave(data, label) {
  let sure = false;
  const button = el("button", { className: "link", type: "button" }, label);
  button.addEventListener("click", async () => {
    if (!sure) { sure = true; button.textContent = `${label}? Press again to confirm`; return; }
    try { await invoke("leave", { code: data.code }); await home(); } catch (error) { say(error); }
  });
  return [el("button", { className: "link", type: "button", onclick: home }, "Back"), button];
}

async function openInvite() {
  const link = await invoke("opened_with");
  if (link) await joinScreen(link);
  return Boolean(link);
}

(async () => {
  games = await invoke("all_games");
  await window.__TAURI__.event.listen("invite", () => openInvite().catch(say));
  if (!await openInvite()) await home();
})().catch(say);
