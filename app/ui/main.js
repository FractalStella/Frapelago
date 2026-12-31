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

function show(className, ...nodes) { delete screen.dataset.code; screen.className = className; screen.replaceChildren(...nodes.filter(Boolean)); }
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
      mine(seat.code)))),
  star(bigStar(COLORS.slice(0, 6))));
}

/** What people call a game. Archipelago's own name for it can be odd. */
const titled = name => games.find(g => g.game === name)?.title || name;

/** One of the player's own games. Its code comes first, and then who is in it. */
function mine(code) {
  const words = el("span", { className: "code" }, code), line = el("li", {}, words, action("Open", "Opening…", () => lobby(code)));
  invoke("lobby", { code }).then(data => {
    const me = data.players.find(p => p.name === data.you), friends = data.players.filter(p => p !== me).map(p => p.name), here = data.players.filter(p => p.here && p !== me).length;
    words.replaceChildren(me?.game ? titled(me.game) : "No game picked yet", el("small", {}, friends.length ? `with ${friends.slice(0, 3).join(", ")}${friends.length > 3 ? ` and ${friends.length - 3} more` : ""}` : "nobody joined yet",
      here ? ` · ${here} playing now` : data.state === "open" ? " · not started" : ""));
  }).catch(error => {
    if (!/expired/.test(error)) return;
    words.append(el("small", {}, "This one has ended."));
    line.lastChild.replaceWith(el("button", { type: "button", onclick: async () => { await invoke("leave", { code }).catch(() => {}); line.remove(); } }, "Remove"));
  });
  return line;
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
    if (data.state !== "open") return started(data);
    const now = JSON.stringify(data);
    if (now !== drawn) { drawn = now; gathering(data, link, refresh); }
  };
  try { await refresh(); } catch (error) { await home(); throw error; }
  timer = setInterval(() => refresh().then(() => say(""), say), 2000);
}

/** Everyone in the lobby has a star. It's an outline until they're ready. */
function crew(data) {
  return el("ul", { className: data.players.length > 5 ? "crew many" : "crew" }, ...data.players.map((p, i) => el("li", {},
    star({ id: `${data.code} ${p.name}`, core: p.ready ? COLORS[i % 8] : "#a8c8b0", depth: p.ready ? 3 : 0, wire: !p.ready, turn: i * .5 }, p.ready ? "" : "wait"),
    el("div", { className: p.ready ? "tag" : "tag wait" }, p.name, p.name === data.you ? " (you)" : "",
      el("small", {}, p.game ? titled(p.game) : "picking a game…", p.ready && " ", p.ready && el("span", { className: "good" }, "✓ Ready"))))));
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
    mine && ready(data, me.game),
    data.toCreate.length > 0 && el("div", { className: "missing" },
      el("p", {}, "Some games can only be created on a computer that has the game's file. If you don't have one of these, ask the friend who picked it to host instead."),
      ...data.toCreate.map(([game, file]) => action(`Pick ${file.title}`, "Pick the file…", () => invoke("pick_file", { game, setting: file.setting })))),
    me.host && mine && start,
    el("div", { className: "actions" }, ...leave(data, me.host ? "Close this game" : "Leave")),
  );
}

/** In the lobby: what this player can already get while they wait. */
function ready(data, game) {
  const view = trip(data.code, game), box = el("div", { className: "before" });
  const draw = () => {
    const steps = getting(data.needs, game, view);
    box.replaceChildren(...(steps.length ? [el("h2", {}, steps.every(s => s.done) ? "You have all you need" : "While you wait, get what your game needs"), path(steps, view, draw)] : []));
  };
  draw();
  return box;
}

/** Where this player is on the way, for each shared game they opened since the launcher did. */
const trips = {};
function trip(code, game) {
  const key = `${code} ${game}`;
  return trips[key] ??= { id: key, ticked: {} };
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

/** What to type in, as rows to copy. */
function rows({ address, name }, line) {
  const at = address.lastIndexOf(":"), values = { address, name, host: address.slice(0, at), port: address.slice(at + 1) };
  return line ? [["Type", line.replace(/\{(\w+)\}/g, (_, key) => values[key])]] : [["Address", address], ["Name", name]];
}

/** The whole line to type, when the author's words spell one out: "type /connect, the address and your name". */
function spelled(text) {
  const [, command, parts] = text.match(/[Tt]ype (\S+?(?: connect)?),? (?:followed by |with )?((?:(?:, |,? ?and )?(?:the address|your name|the number after the colon|the port))+)/) || [];
  if (!command) return;
  const split = /the number|the port/.test(parts), words = { "the address": split ? "{host}" : "{address}", "your name": "{name}" };
  return [command, ...parts.match(/the address|your name|the number|the port/g).map(part => words[part] || "{port}")].join(" ");
}

/** What we hear from the player's game while it isn't connected. */
function hearing(data, me, view, asks) {
  const no = data.refused;
  if (no?.why === "name") return signal(`Your game knocked with the name “${no.name}”. It has to be exactly “${me.name}”.`, "wrong");
  if (no?.why === "game") return signal(`Something knocked with your name, but it isn't ${titled(me.game)}. Close it and open ${titled(me.game)} here.`, "wrong");
  if (no?.why === "version") return signal("Your game knocked, but its mod is too old or too new for this shared game. Close the game and press Play again to update it.", "wrong");
  if (no) return signal("Your game knocked, but it didn't get in. If it asks for a password, leave that empty.", "wrong");
  if (view.was) return signal("Your game went quiet. Your progress is safe. Press Play to go back in.");
  return signal(view.played ? asks ? "Listening for your game. This star lights up when it connects." : "Listening for your game. It connects by itself, which can take a minute." : "We'll listen for your game once it's open.");
}

/** Every step from here to playing together, whatever kind of game it is. */
function wayIn(data, me, view, redraw) {
  const { play, ask = {} } = games.find(g => g.game === me.game), { recipe, steam, guided } = play;
  const about = recipe || steam || guided || {}, steps = getting(data.needs, me.game, view), before = kept.read(me.game);
  if (data.needs.windows) return steps;
  const asks = guided && !guided.client || steam && !steam.helper || recipe?.type_in;
  const page = (label, files) => action(label, "Opening…", () => invoke("open_page", { game: me.game, files }));
  const todo = (key, title, ...body) => steps.push({ key, title, body, done: before[key] || view.ticked[key], before: before[key] && !view.ticked[key],
    tick: () => { view.ticked[key] = true; kept.add(me.game, key); } });
  const list = recipe?.once ? tasks(recipe.once) : [], types = /(?<!next to )the address|your name/, asked = asks || list.some(t => types.test(t.text));
  const each = (t, i) => todo(`task ${i} ${t.text.length}`, named(t.text), ...told(t.text, me.game), view.where && !t.first && types.test(t.text) && toCopy(rows(view.where, spelled(t.text)), view, redraw));
  list.forEach((t, i) => t.first && each(t, i));

  if (guided && (guided.guide || guided.files)) todo("guide", "Set the game up", el("p", {}, "Its author's guide explains how. Skip anything about yaml files, creating a game or installing Archipelago. That's done."),
    el("div", { className: "row" }, guided.guide && page("Open the guide", false), guided.files && page("Get its files", true)));
  if (guided && data.has_patch) steps.push({ key: "patch", title: "Get your game file", done: view.ticked.patch, body: [el("p", {}, "This one is yours alone. The guide says what to do with it."),
    action("Save my file", "Saving…", async () => { const name = await invoke("save_patch", { code: data.code }); view.ticked.patch = true; say(`Saved in your downloads as ${name}`, true); redraw(); }, "main")] });

  const opens = action(view.was ? "Play again" : "Play", "Opening your game…", async () => {
    await invoke("play", { code: data.code });
    view.played = Date.now(); view.was = false;
    if (asked) view.where = await invoke("connection", { code: data.code });
    redraw();
  }, "main");
  const first = el("p", {}, guided?.client ? "This opens its helper, which passes things between your game and your friends. Keep it open, then start the game." : "Everything it needs is put in for you, and only on while you play from here. The first time can take a few minutes.");
  if (guided && !guided.client) todo("open", "Start the game", el("p", {}, "Open it the way its guide says."));
  else steps.push({ key: "play", title: guided ? "Open its helper" : "Open the game", done: Boolean(view.played), body: [first, opens] });
  list.forEach((t, i) => t.first || each(t, i));

  const quiet = view.played && Date.now() - view.played > 150_000;
  const listening = [hearing(data, me, view, asks), quiet && el("div", { className: "quiet" }, el("p", {}, "Still quiet? These help most:"),
    el("ul", {}, el("li", {}, "Close the game all the way, then press Play here again."), asks && el("li", {}, "Look for spaces or capitals that don't match in what you typed."),
      el("li", {}, "Start a new save if you opened an old one. Most games need that.")),
    el("div", { className: "row" }, about.guide && page("Open the author's guide", false), el("button", { type: "button", onclick: () => { view.played = 0; view.open = null; redraw(); } }, "Open the game again")))];
  steps.push({ key: "link", title: "Connect to your friends", done: false, body: [
    asks && el("p", {}, howTo(ask, recipe, recipe?.filled || steam?.boxes)),
    asks && (view.where ? toCopy(rows(view.where, ask.line), view, redraw) : action("Show where to connect", "Waking up the game…", async () => { view.where = await invoke("connection", { code: data.code }); redraw(); })),
    asks && view.where && el("button", { type: "button", className: "link", onclick: () => float(true) }, "Keep this in front of my game"),
    ...listening, !quiet && about.guide && el("p", { className: "soft" }, "Stuck? ", el("button", { type: "button", className: "site", onclick: () => invoke("open_page", { game: me.game, files: false }).catch(say) }, "The author's guide"), " shows where to look. Skip its steps about installing.")] });
  return steps;
}

/** The window as a small note that stays in front of the game, or back to normal. */
let floating = false;
async function float(on) {
  try { await invoke("float", { on }); floating = on; document.body.classList.toggle("floating", on); current && onPlay?.(); } catch (error) { say(error); }
}

let onPlay = null;
function started(data) {
  const me = data.players.find(p => p.name === data.you), mine = data.players.indexOf(me), view = trip(data.code, me.game);
  const color = i => COLORS[i % 8], { play } = games.find(g => g.game === me.game) || { play: {} };
  if (me.here && !view.linked) { view.linked = true; view.glad = true; if (floating) float(false); }
  if (!me.here && view.linked) { view.linked = false; view.was = true; view.played = 0; }
  if (!screen.classList.contains("ready") || screen.dataset.code !== data.code) {
    show("ready", ...["hero", "way", "news", "foot"].map(name => el("div", { className: name })));
    screen.dataset.code = data.code; view.drawn = {};
  }
  /** Only draws a part again when what it shows changed, so nothing jumps while the player is busy with it. */
  const part = (name, seen, draw) => {
    const now = JSON.stringify(seen);
    if (view.drawn[name] === now) return;
    view.drawn[name] = now; screen.querySelector(`.${name}`).replaceChildren(...draw().filter(Boolean));
  };
  part("hero", [data.players, me.here], () => {
    const names = data.players.map((p, i) => {
      const tag = el("div", { className: `tag${p.here ? " here" : ""}` }, p.name, p.name === me.name ? " (you)" : "", el("small", {}, titled(p.game), el("br"), p.won ? "★ Finished!" : p.here ? "● Playing now" : "○ Not here yet"));
      if (p.here || p.won) tag.style.color = NAMES[i % 8];
      return [i, tag];
    });
    const side = odd => el("div", { className: "side" }, ...names.filter(([i]) => i % 2 === odd).map(([, tag]) => tag));
    // Each point of the star is a player. It's dark until their game is connected.
    const lit = data.players.map((p, i) => p.here || p.won ? color(i) : "#2b3352");
    const all = data.players.length > 1 && data.players.every(p => p.here || p.won);
    return [el("div", { className: `together${view.glad ? " glad" : ""}` }, side(0), star({ ...bigStar(lit), core: me.here ? WHITE : "#8b90b8", glow: me.here ? color(mine) : "#33406e" }), side(1)),
      el("h1", {}, me.won ? "You did it" : all ? "Everyone is here" : me.here ? "You're connected" : "Ready to play"),
      el("p", {}, me.won ? "You finished your game. Your friends can still find things in theirs." : me.here ? "Have fun! What you find now goes to your friends too." : `You're playing ${titled(me.game)}. Your progress is saved, so come back any time.`)];
  });
  view.glad = false;
  const way = () => {
    if (me.here && !view.look) return [el("button", { type: "button", className: "link", onclick: () => { view.look = true; onPlay(); } }, "Show the steps again")];
    const steps = wayIn(data, me, view, onPlay);
    if (me.here) for (const s of steps) s.done = true;
    if (floating) return [el("h2", {}, titled(me.game)), ...steps.at(-1).body.filter(n => n && !n.classList?.contains("link")), el("button", { type: "button", className: "link", onclick: () => float(false) }, "Make it big again")];
    return [path(steps, view, onPlay, color(mine))];
  };
  const changes = () => [data.needs, data.refused, data.has_patch, me.here, view.was, view.played && Date.now() - view.played > 150_000];
  onPlay = () => { view.drawn.way = ""; part("way", changes(), way); };
  part("way", changes(), way);
  part("news", [data.finds], () => data.found?.length ? [el("h2", {}, "Just found"), el("ul", {}, ...data.found.slice(-4).reverse().map((f, i) => {
    const who = name => { const at = data.players.findIndex(p => p.name === name), tag = el("b", {}, name === me.name ? "you" : name); tag.style.color = NAMES[Math.max(0, at) % 8]; return tag; };
    return el("li", { className: i === 0 && view.finds !== undefined && data.finds > view.finds ? "new" : "" }, who(f.who), " found ", el("em", {}, f.item), ...(f.who === f.to ? [] : [" for ", who(f.to)]));
  }))] : []);
  view.finds = data.finds;
  part("foot", 1, () => [el("div", { className: "actions" }, el("button", { type: "button", className: "link", onclick: home }, "Back"))]);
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
