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
  node.append(...children.filter(Boolean));
  return node;
}

function show(className, ...nodes) { screen.className = className; screen.replaceChildren(...nodes.filter(Boolean)); }
function say(error, good) { errorBox.textContent = typeof error === "string" ? error : "Something went wrong. Please try again."; errorBox.hidden = !error; errorBox.className = good ? "fine" : ""; }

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
    data.needs = mine ? await invoke("needs", { game: mine.game }) : { files: [] };
    const chosen = [...new Set(data.players.map(p => p.game).filter(name => games.some(g => g.game === name)))];
    data.toCreate = data.state === "open" && data.players.find(p => p.name === data.you)?.host ? await invoke("needs_to_create", { games: chosen }) : [];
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

/** What the player still has to get or show us, or nothing if they can play. */
function getIt(needs, game, main) {
  if (needs.windows) return el("div", { className: "missing" }, el("p", {}, `${game} can only connect on Windows for now. You can pick another game, or play this one on a Windows computer.`));
  if (needs.folder) return el("div", { className: "missing" }, el("p", {}, needs.place || `You need your own copy of ${game}. Show us the folder it's in, and you won't be asked again.`),
    action("Find my game", "Pick the game's folder…", () => invoke("find_myself", { game }), main));
  if (needs.steam) return el("div", { className: "missing" }, el("p", {}, `You need ${game} from Steam. This page notices when it's installed.`),
    action("Get it in Steam", "Opening Steam…", async () => { await invoke("get_in_steam", { game }); await new Promise(r => setTimeout(r, 3000)); }, main),
    action("I have it, find it myself", "Pick the game's folder…", () => invoke("find_myself", { game }), "link"));
  if (needs.workshop?.length) return el("div", { className: "missing" }, el("p", {}, `${game} needs ${needs.workshop.length > 1 ? "these add-ons" : "an add-on"} from Steam's Workshop. Press Subscribe on the page that opens. This page notices when it's there.`),
    ...needs.workshop.map((id, i) => action(needs.workshop.length > 1 ? `Open add-on ${i + 1}` : "Open it in Steam", "Opening Steam…", () => invoke("open_workshop", { id }), main)));
  const elsewhere = needs.files.find(f => f.page);
  if (elsewhere) return el("div", { className: "missing" }, el("p", {}, `${game} needs ${elsewhere.title}. Only its own site can give it to you, for free, and you may have to sign in there. Open the page and download it. This page notices when it's in your Downloads folder and puts it in the right place. You only have to do this once.`),
    action("Open its page", "Opening your browser…", () => invoke("open_file_page", { game, setting: elsewhere.setting }), main),
    action("I have it, pick it myself", "Pick the file…", () => invoke("pick_file", { game, setting: elsewhere.setting }), "link"));
  if (needs.files.length) return el("div", { className: "missing" }, el("p", {}, "This game needs your own copy, as a file on this computer. You only have to show it once."),
    ...needs.files.map(file => action(`Pick ${file.title}`, "Pick the file…", () => invoke("pick_file", { game, setting: file.setting }), main)));
  return null;
}

function gathering(data, link, refresh) {
  const me = data.players.find(p => p.name === data.you);
  const mine = games.find(g => g.game === me.game), pick = g => wizard(data.code, g, () => lobby(data.code));
  const waiting = data.players.filter(p => !p.ready).map(p => p.name);
  const invite = el("input", { value: link.replace("https://", ""), readOnly: true, "aria-label": "Invite link", onfocus: e => e.target.select() });
  const copy = el("button", { type: "button" }, "Copy");
  copy.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(link); } catch { invite.select(); document.execCommand("copy"); }
    copy.textContent = "Copied"; setTimeout(() => copy.textContent = "Copy", 1500);
  });
  const start = action("Start", "Creating your game. This can take a minute…", async () => { await invoke("start", { code: data.code }); await refresh(); }, "main");
  if (data.toCreate.length) { start.disabled = true; start.textContent = "Show the game files first"; }
  if (waiting.length) { start.disabled = true; start.textContent = !me.ready ? "Pick your game first" : `Waiting for ${waiting.length === 1 ? waiting[0] : waiting.length + " players"}`; }
  show("lobby",
    el("div", { className: "top" }, el("h1", {}, me.host ? "Invite your friends" : "You're in"),
      me.host ? el("div", { className: "row" }, invite, copy) : el("p", {}, "Pick your game. It starts when everyone is ready.")),
    crew(data),
    el("h2", {}, "Your game"),
    mine ? el("div", { className: "mine" }, card(mine, () => pick(mine)), el("div", {},
      me.ready && el("p", {}, settingsLine(data.code, me.game)), el("button", { type: "button", onclick: () => picker(data.code) }, "Pick another game")))
      : el("button", { type: "button", className: "main pick", onclick: () => picker(data.code) }, "Pick your game"),
    getIt(data.needs, me.game, ""),
    data.toCreate.length > 0 && el("div", { className: "missing" },
      el("p", {}, "Some games can only be created on a computer that has the game's file. If you don't have one of these, ask the friend who picked it to host instead."),
      ...data.toCreate.map(([game, file]) => action(`Pick ${file.title}`, "Pick the file…", () => invoke("pick_file", { game, setting: file.setting })))),
    me.host && mine && start,
    el("div", { className: "actions" }, ...leave(data, me.host ? "Close this game" : "Leave")),
  );
}

/** The address and name to type in, for games that ask. They show up after a press, because that wakes the game up. */
function whereTo(data, line) {
  const copy = (label, value) => {
    const button = el("button", { type: "button", onclick: async () => { await navigator.clipboard.writeText(value); button.textContent = "Copied"; setTimeout(() => button.textContent = "Copy", 1500); } }, "Copy");
    return el("div", { className: "row" }, el("span", {}, label), el("input", { value, readOnly: true, "aria-label": label }), button);
  };
  const where = el("div", { className: "where" });
  const show = action("Show where to connect", "Waking up the game…", async () => {
    const { address, name } = await invoke("connection", { code: data.code });
    const at = address.lastIndexOf(":"), values = { address, name, host: address.slice(0, at), port: address.slice(at + 1) };
    if (line) return where.replaceChildren(copy("Type", line.replace(/\{(\w+)\}/g, (_, key) => values[key])));
    where.replaceChildren(copy("Address", address), copy("Name", name), el("p", { className: "soft" }, "If it asks for a password, leave that empty."));
  });
  where.append(show);
  return where;
}

/** Where the game asks where to connect, and how much of that is done already. */
function howTo({ at, line, leads, itself }, recipe, filled) {
  const where = at || (recipe?.once ? "" : "Look in its main menu. Some games ask when you start a new save.");
  const what = line ? "Type this line there and press Enter."
    : itself ? "There's nothing to type. If it still asks, it's this."
    : filled ? "It's filled in for you already, so you only press its button to connect. If something is missing there, it's this."
    : leads ? "Then press its button to connect. Leave what's in the boxes, it gets to the right place by itself. If a box is empty, put this in."
    : "Type in this address and this name.";
  return `${where} ${what}`.trim();
}

/** A game that we set up, but that asks the player where to connect. */
function modded(data, me) {
  const { play: { steam, recipe }, ask } = games.find(g => g.game === me.game), { guide } = steam || recipe;
  const where = whereTo(data, ask?.line);
  const once = recipe?.once;
  return el("ol", { className: "steps-list" },
    once && el("li", {}, el("h2", {}, "Do this once"), el("p", {}, once)),
    el("li", {}, el("h2", {}, "Open the game"), el("p", {}, "Everything it needs is put in for you, and only on while you play from here. The first time can take a few minutes."),
      action("Play", "Opening your game…", async () => { await invoke("play", { code: data.code }); await new Promise(r => setTimeout(r, 6000)); }, "main")),
    (!recipe || recipe.type_in) && el("li", {}, el("h2", {}, "Connect"), el("p", {}, howTo(ask || {}, recipe, recipe?.filled || steam?.boxes)), where),
    guide && el("li", {}, el("h2", {}, "Stuck?"), el("p", {}, "The author's guide shows where to look. Skip its steps about installing."),
      action("Open the guide", "Opening…", () => invoke("open_page", { game: me.game, files: false }))));
}

/** Steps for a game the player sets up themselves. Everything we can do is a button. */
function guided(data, me) {
  const { guide, files, client } = games.find(g => g.game === me.game).play.guided;
  const page = (label, files) => action(label, "Opening…", () => invoke("open_page", { game: me.game, files }));
  const where = whereTo(data);
  return el("ol", { className: "steps-list" },
    (guide || files) && el("li", {}, el("h2", {}, "Set up the game once"), el("p", {}, "Its author's guide explains how. Skip anything about yaml files, creating a game or installing Archipelago. That's done."),
      el("div", { className: "row" }, guide && page("Open the guide", false), files && page("Get its files", true))),
    data.has_patch && el("li", {}, el("h2", {}, "Get your game file"), el("p", {}, "This one is yours alone. The guide says what to do with it."),
      action("Save my file", "Saving…", async () => { const name = await invoke("save_patch", { code: data.code }); say(`Saved in your downloads as ${name}`, true); })),
    client && el("li", {}, el("h2", {}, "Open its helper"), el("p", {}, "It passes things between your game and your friends. Keep it open while you play."),
      action("Open the helper", "Opening…", async () => { await invoke("play", { code: data.code }); await new Promise(r => setTimeout(r, 6000)); }, "main")),
    el("li", {}, el("h2", {}, client ? "Start the game" : "Start the game and connect"), el("p", {}, client ? "If the game or its helper asks where to connect, it's this." : "The game asks where to connect. It's this."), where));
}

function started(data) {
  const me = data.players.find(p => p.name === data.you), play = games.find(g => g.game === me.game)?.play || {};
  const name = (p, i) => {
    const tag = el("div", { className: "tag" }, p.name, el("small", {}, p.game));
    tag.style.color = NAMES[i % 8];
    return [i, tag];
  };
  const names = data.players.map(name), side = odd => el("div", { className: "side" }, ...names.filter(([i]) => i % 2 === odd).map(([, tag]) => tag));
  show("ready",
    el("div", { className: "together" }, side(0), star({ ...bigStar(data.players.map((_, i) => COLORS[i % 8])), glow: COLORS[0] }), side(1)),
    el("h1", {}, "Ready to play"), el("p", {}, `You're playing ${me.game}. Your progress is saved, so come back any time.`),
    getIt(data.needs, me.game, "main") || play.guided && guided(data, me) || (play.steam && !play.steam.helper || play.recipe?.type_in || play.recipe?.once) && modded(data, me) || action("Play", "Opening your game…", async () => { await invoke("play", { code: data.code }); await new Promise(r => setTimeout(r, 6000)); }, "main"),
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
