const { invoke } = window.__TAURI__.core;
const screen = document.getElementById("screen");
const errorBox = document.getElementById("error"), aloud = document.getElementById("aloud");
const WINDOWS = /Windows/.test(navigator.userAgent);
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

const called = node => node.dataset.key || node.getAttribute("aria-label") || node.textContent;

/** Draw something new, and leave the keyboard where it was. If that place is gone, it goes to the top of the new page. */
function keep(place, draw) {
  const before = document.activeElement, had = place.contains(before), name = had && called(before);
  draw(); wake();
  if (!had && before !== document.body || place.contains(document.activeElement)) return;
  const same = had && [...place.querySelectorAll("button, input, select")].find(n => called(n) === name && !n.disabled), to = same || place.querySelector(".now .step") || screen.querySelector("h1");
  if (!to || !had && place !== screen && !place.classList.contains("hero")) return;
  if (to.tagName === "H1") to.tabIndex = -1;
  to.focus({ preventScroll: true });
}

function show(className, ...nodes) {
  delete screen.dataset.code; screen.className = className;
  keep(screen, () => screen.replaceChildren(...nodes.filter(Boolean)));
  const title = screen.querySelector("h1")?.textContent;
  document.title = title && title !== "Frapelago" ? `${title} · Frapelago` : "Frapelago";
}

/** For people who listen to the page: what just changed by itself. */
function tell(text) { if (aloud.textContent !== text) aloud.textContent = text; }

function say(error, good) {
  const text = typeof error === "string" ? error : "Something went wrong. Please try again.";
  errorBox.hidden = !error; errorBox.className = good ? "fine" : "";
  if (!error || errorBox.firstChild?.textContent === text) return;
  errorBox.replaceChildren(el("span", {}, text),
    /^Your Frapelago is too old|^Frapelago is out of date/.test(text) && el("button", { type: "button", onclick: () => invoke("get_newest").catch(say) }, "Get the new one"),
    el("button", { type: "button", className: "link", onclick: () => say("") }, "OK"));
}

/** A button that shows what it's doing and can't be pressed twice. */
function action(label, busy, work, className = "") {
  const button = el("button", { className, type: "button" }, label);
  button.addEventListener("click", async () => {
    if (button.ariaDisabled === "true") return;
    say(""); button.ariaDisabled = "true"; button.dataset.key = label; button.textContent = busy; // disabling it would lose the keyboard's place
    try { await work(); } catch (error) { say(error); }
    button.ariaDisabled = null; button.textContent = label;
  });
  return button;
}

async function home() {
  if (floating) float(false);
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
  invoke("newer").then(found => found && screen.className === "home" && !screen.querySelector(".newer") && screen.querySelector(".words label").before(
    el("div", { className: "newer" }, el("p", {}, "There's a newer Frapelago. It keeps your games."), el("button", { type: "button", onclick: () => invoke("get_newest").catch(say) }, "Get it")))).catch(() => {});
}

/** What people call a game. Archipelago's own name for it can be odd. */
const titled = name => games.find(g => g.game === name)?.title || name;

/** What the server says about a shared game this player can't get back into. */
const GONE = /has expired|not in this lobby/;

/** One of the player's own games. Its code comes first, and then who is in it. */
function mine(code) {
  const words = el("span", { className: "code" }, code), open = action("Open", "Opening…", () => lobby(code)), line = el("li", {}, words, open);
  invoke("lobby", { code }).then(data => {
    const me = data.players.find(p => p.name === data.you), friends = data.players.filter(p => p !== me).map(p => p.name), here = data.players.filter(p => p.here && p !== me).length;
    open.setAttribute("aria-label", `Open ${me?.game ? titled(me.game) : "your game"}`);
    words.replaceChildren(me?.game ? titled(me.game) : "No game picked yet", el("small", {}, friends.length ? `with ${friends.slice(0, 3).join(", ")}${friends.length > 3 ? ` and ${friends.length - 3} more` : ""}` : "nobody joined yet",
      here ? ` · ${here} playing now` : data.state === "open" ? " · not started" : ""));
  }).catch(error => {
    if (!GONE.test(error)) return;
    words.replaceChildren("An old game", el("small", {}, "This one has ended."));
    line.lastChild.replaceWith(el("button", { type: "button", onclick: async () => { await invoke("leave", { code }).catch(() => {}); line.remove(); } }, "Remove"));
  });
  return line;
}

/** The white star whose points take the given colours, in turn. */
function bigStar(colors) {
  return { depth: 4, points: [0, 1, 2, 3, 4, 5].map(i => colors[i % colors.length]) };
}

async function joinScreen(link) {
  if (floating) float(false);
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
  for (const view of Object.values(trips)) { view.where = null; view.copied = {}; } // a game that slept may be somewhere else now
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
    if (now !== drawn && !creating) { drawn = now; gathering(data, link, refresh); }
  };
  try { await refresh(); } catch (error) { await home(); throw error; }
  let lost = ""; // only what we said ourselves goes away by itself
  const mine = setInterval(() => refresh().then(() => { if (lost && errorBox.textContent.startsWith(lost)) say(""); lost = ""; }, async error => {
    if (current !== code || timer !== mine) return;
    if (GONE.test(error)) { await home(); return say("You're no longer in that game. Ask your friend for a new invite."); }
    if (lost !== String(error)) { lost = String(error); say(error); }
  }), 2000);
  timer = mine;
}

/** The shared game is being made right now, and the window is a small note right now. */
let creating = false, floating = false;

/** Everyone in the lobby has a star. It's an outline until they're ready. When all are, a line joins them up. */
function crew(data, removable, refresh) {
  const all = data.players.length > 1 && data.players.every(p => p.ready);
  return el("ul", { className: `crew${data.players.length > 5 ? " many" : ""}${all ? " all" : ""}` }, ...data.players.map((p, i) => el("li", {},
    star({ id: `${data.code} ${p.name}`, core: p.ready ? COLORS[i % 8] : "#a8c8b0", depth: p.ready ? 3 : 0, wire: !p.ready, turn: i * .5 }, p.ready ? "" : "wait"),
    el("div", { className: p.ready ? "tag" : "tag wait" }, p.name, p.name === data.you ? " (you)" : "",
      el("small", {}, p.game ? titled(p.game) : "picking a game…", p.ready && " ", p.ready && el("span", { className: "good" }, "✓ Ready"))),
    removable && p.name !== data.you && !p.ready && twice(`Remove ${p.name}`, `${data.code} ${p.name}`, async () => { await invoke("remove", { code: data.code, name: p.name }); await refresh(); }))));
}

/** A button for what can't be undone. It asks once more, also when the page is drawn again in between. */
const asked = {};
function twice(label, key, work) {
  const button = el("button", { className: "link", type: "button" });
  button.dataset.key = `${key} ${label}`;
  const write = () => { button.textContent = Date.now() - asked[button.dataset.key] < 8000 ? `${label}? Press again` : label; };
  button.addEventListener("click", async () => {
    const sure = Date.now() - asked[button.dataset.key] < 8000;
    asked[button.dataset.key] = sure ? 0 : Date.now(); write(); setTimeout(write, 8100);
    if (sure) try { await work(); } catch (error) { say(error); }
  });
  write();
  return button;
}

/** Names as people say them: "Ann", "Ann and Sam", "Ann, Sam and Bo". */
const listed = names => names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names.at(-1)}` : names[0];

function gathering(data, link, refresh) {
  const me = data.players.find(p => p.name === data.you), host = data.players.find(p => p.host)?.name;
  const mine = games.find(g => g.game === me.game), pick = g => wizard(data.code, g, () => lobby(data.code));
  const waiting = data.players.filter(p => !p.ready).map(p => p.name), all = !waiting.length;
  const invite = el("input", { value: link.replace("https://", ""), readOnly: true, "aria-label": "Invite link", onfocus: e => e.target.select() });
  const copy = el("button", { type: "button" }, "Copy");
  copy.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(link); } catch { invite.select(); document.execCommand("copy"); }
    copy.textContent = "Copied"; setTimeout(() => copy.textContent = "Copy", 1500);
  });
  const start = action("Start", "Creating your game. This can take a few minutes…", async () => {
    screen.querySelector(".crew")?.classList.add("merging"); creating = true;
    try { await invoke("start", { code: data.code }); creating = false; await refresh(); } finally { creating = false; screen.querySelector(".crew")?.classList.remove("merging"); }
  }, "main");
  if (data.toCreate.length) { start.disabled = true; start.textContent = "Show the game files first"; }
  if (waiting.length) { start.disabled = true; start.textContent = !me.ready ? "Finish your settings first" : `Waiting for ${waiting.length < 3 ? listed(waiting) : waiting.length + " players"}`; }
  const title = me.host ? all && data.players.length > 1 ? "Everyone is ready" : "Invite your friends" : "You're in";
  const next = me.ready ? `All set! ${host} starts the game when everyone is ready.` : me.game ? "Finish your settings, then you're ready." : "Pick your game. It starts when everyone is ready.";
  show("lobby",
    el("div", { className: "top" }, el("h1", {}, title),
      me.host ? el("div", { className: "row" }, invite, copy) : el("p", {}, next)),
    crew(data, me.host, refresh),
    el("h2", {}, "Your game"),
    mine ? el("div", { className: "mine" }, card(mine, () => pick(mine)), el("div", {},
      me.ready ? el("p", {}, settingsLine(data.code, me.game)) : action("Finish your settings", "Getting the settings…", () => pick(mine), "main"), el("button", { type: "button", onclick: () => picker(data.code) }, "Pick another game")))
      : el("button", { type: "button", className: "main pick", onclick: () => picker(data.code) }, "Pick your game"),
    mine && ready(data, me.game),
    data.toCreate.length > 0 && el("div", { className: "missing" }, el("h2", {}, "Files to start with"),
      el("p", {}, "These games can only be made on a computer that has their file, and you're the one who starts. Someone else has it? They can press New game and invite everyone instead."),
      ...data.toCreate.map(([game, file]) => { const whose = data.players.filter(p => p.game === game).map(p => p.name === me.name ? "you" : p.name);
        return el("div", {}, el("p", {}, `${titled(game)}, for ${listed(whose)}`), action(`Pick ${file.title}`, "Pick the file…", () => invoke("pick_file", { game, setting: file.setting }))); })),
    me.host && mine && start,
    el("div", { className: "actions" }, el("button", { className: "link", type: "button", onclick: home }, "Back"),
      twice(me.host ? "Close this game" : "Leave", data.code, async () => { await invoke("leave", { code: data.code }); await home(); })),
  );
  tell(all && data.players.length > 1 ? "Everyone is ready." : `${data.players.length} here. ${me.ready ? `Waiting for ${listed(waiting) || "friends to join"}.` : next}`);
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
  const [, command, parts] = text.match(/[Tt]ype (\S+?(?: connect)?),? (?:followed by |with )?((?:(?:, |,? ?and )?(?:the address in quotation marks|the address|your name|the number after the colon|the port))+)/) || [];
  if (!command) return;
  const split = /the number|the port/.test(parts), words = { "the address in quotation marks": '"{address}"', "the address": split ? "{host}" : "{address}", "your name": "{name}" };
  return [command, ...parts.match(/the address in quotation marks|the address|your name|the number|the port/g).map(part => words[part] || "{port}")].join(" ");
}

/** What we hear from the player's game while it isn't connected. */
function hearing(data, me, view, asks, byHand) {
  const no = data.refused;
  if (no?.why === "name") return signal(`Your game used the name “${no.name}”. Change it to “${me.name}” there${no.name.toLowerCase() === me.name.toLowerCase() ? ", with the same capitals," : ""} and connect again.`, "wrong");
  if (no?.why === "game") return signal(`Something tried to connect with your name, but it isn't ${titled(me.game)}. Close it and open ${titled(me.game)} here.`, "wrong");
  if (no?.why === "version") return signal("Your game tried to connect, but its mod is too old or too new for this shared game. Close the game and press Play again to update it.", "wrong");
  if (no) return signal("Your game tried to connect, but it didn't get in. If it asks for a password, leave that empty.", "wrong");
  if (view.was) return signal(byHand ? "Your game went quiet. Your progress is safe. Open it again and connect with the address here." : "Your game went quiet. Your progress is safe. Press Play to go back in.");
  return signal(view.played ? asks ? "Listening for your game. This star lights up when it connects." : "Listening for your game. It connects by itself, which can take a minute." : "We'll listen for your game once it's open.");
}

/** Every step from here to playing together, whatever kind of game it is. */
function wayIn(data, me, view, redraw) {
  const { play, ask = {} } = games.find(g => g.game === me.game), { recipe, steam, guided } = play;
  const about = recipe || steam || guided || {}, steps = getting(data.needs, me.game, view), before = kept.read(me.game);
  if (data.needs.windows) return steps;
  const asks = guided && !guided.client || steam && !steam.helper || recipe?.type_in;
  const page = (label, files) => action(label, "Opening…", () => invoke("open_page", { game: me.game, files }));
  // Setting a game up happens once. What's done inside a shared game has to happen again in the next one.
  const mine = `${data.code} ${me.game}`, now = kept.read(mine);
  const todo = (key, title, once, ...body) => steps.push({ key, title, body, done: before[key] || now[key], before: before[key] && !view.ticked[key],
    tick: () => { view.ticked[key] = true; kept.add(once ? me.game : mine, key); } });
  const list = recipe?.once ? tasks(recipe.once) : [], notes = list.filter(t => t.note).map(t => t.text), types = /(?<!next to )the address|your name/;
  for (let i = list.length; i--;) if (list[i].note) list.splice(i, 1);
  // When the last thing to do is connecting, it belongs to the last star.
  const tail = list.length && !list.at(-1).first && (types.test(list.at(-1).text) || /\bconnect\b/i.test(list.at(-1).text)) ? list.pop().text : "";
  const asked = asks || types.test(tail) || list.some(t => types.test(t.text)), line = ask.line || spelled(tail);
  const each = (t, i) => todo(`task ${i} ${t.text.length}`, named(t.text), t.first || /\bturn on\b|Workshop/i.test(t.text), ...told(t.text, me.game), view.where && !t.first && types.test(t.text) && toCopy(rows(view.where, spelled(t.text)), view, redraw));
  list.forEach((t, i) => t.first && each(t, i));

  if (guided && (guided.guide || guided.files)) todo("guide", "Set the game up", true, el("p", {}, "Its author's guide explains how. Skip anything about yaml files, creating a game or installing Archipelago. That's done."),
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
  if (guided && !guided.client) todo("open", "Start the game", false, el("p", {}, "Open it the way its guide says."));
  else steps.push({ key: "play", title: guided ? "Open its helper" : "Open the game", done: Boolean(view.played), body: [first, ...notes.map(note => el("p", { className: "note" }, note)), opens] });
  list.forEach((t, i) => t.first || each(t, i));

  const quiet = view.played && Date.now() - view.played > 150_000;
  const listening = [hearing(data, me, view, asks, guided && !guided.client), quiet && el("div", { className: "quiet" }, el("p", {}, "Still quiet? These help most:"),
    el("ul", {}, el("li", {}, "Close the game all the way, then press Play here again."), asks && el("li", {}, "Look for spaces or capitals that don't match in what you typed."),
      el("li", {}, "Start a new save if you opened an old one. Most games need that.")),
    el("div", { className: "row" }, about.guide && page("Open the author's guide", false), el("button", { type: "button", onclick: () => { view.played = 0; view.open = null; if (floating) float(false); redraw(); } }, "Open the game again")))];
  steps.push({ key: "link", title: "Connect to your friends", done: false, body: [
    tail && told(tail, me.game)[0],
    asks && !(tail && line) && el("p", {}, howTo(tail ? { ...ask, at: " " } : ask, recipe, recipe?.filled || steam?.boxes)),
    asked && (view.where ? toCopy(rows(view.where, line), view, redraw) : action("Show where to connect", "Waking up the game…", async () => { view.where = await invoke("connection", { code: data.code }); redraw(); })),
    asked && view.where && el("button", { type: "button", className: "link", onclick: () => float(true) }, "Keep this in front of my game"),
    ...listening, !quiet && about.guide && el("p", { className: "soft stuck" }, "Stuck? ", el("button", { type: "button", className: "site", onclick: () => invoke("open_page", { game: me.game, files: false }).catch(say) }, "The author's guide"), " shows where to look. Skip its steps about installing.")] });
  return steps;
}

/** The window as a small note that stays in front of the game, or back to normal. */
async function float(on) {
  try { await invoke("float", { on }); floating = on; document.body.classList.toggle("floating", on); current && onPlay?.(); } catch (error) { say(error); }
}

let onPlay = null;
function started(data) {
  const me = data.players.find(p => p.name === data.you), mine = data.players.indexOf(me), view = trip(data.code, me.game), many = data.players.length > 6;
  const color = i => COLORS[i % 8];
  if (me.here && !view.linked) { view.linked = true; view.glad = true; view.look = false; if (floating) float(false); }
  if (!me.here && view.linked) { view.linked = false; view.was = true; view.played = 0; view.look = false; view.where = null; view.copied = {}; }
  if (!screen.classList.contains("ready") || screen.dataset.code !== data.code) {
    show("ready", ...["hero", "way", "folk", "news", "foot"].map(name => el("div", { className: name })));
    screen.dataset.code = data.code; view.drawn = {};
  }
  /** Only draws a part again when what it shows changed, so nothing jumps while the player is busy with it. */
  const part = (name, seen, draw) => {
    const now = JSON.stringify(seen), place = screen.querySelector(`.${name}`);
    if (view.drawn[name] === now) return;
    view.drawn[name] = now; keep(place, () => place.replaceChildren(...draw().filter(Boolean)));
  };
  // Who came, left or finished since we last looked. The first look tells us nothing new.
  const before = view.folk, events = [];
  view.folk = Object.fromEntries(data.players.map(p => [p.name, { here: p.here, won: p.won }]));
  if (before) for (const p of data.players) {
    if (p.won && !before[p.name]?.won) events.push([p, p === me ? "You finished your game!" : `${p.name} finished their game!`, "won"]);
    else if (p.here && !before[p.name]?.here) events.push([p, p === me ? "You're connected." : `${p.name} just arrived.`, "came"]);
    else if (!p.here && before[p.name]?.here && p !== me) events.push([p, `${p.name} stepped away.`, "left"]);
  }
  view.news ??= [];
  for (const [p, text] of events) if (p !== me) view.news.push({ name: p.name, text });
  if (events.length) tell(events.map(e => e[1]).join(" "));

  const tags = odd => el("ul", { className: "side" }, ...data.players.map((p, i) => {
    if (odd !== undefined && i % 2 !== odd) return null;
    const tag = el("li", { className: `tag${p.here ? " here" : ""}` }, p.name, p === me ? " (you)" : "", el("small", {}, titled(p.game), el("br"), p.won ? "★ Finished!" : p.here ? "● Playing now" : "○ Not here yet"));
    if (p.here || p.won) tag.style.color = NAMES[i % 8];
    tag.dataset.player = p.name;
    if (events.some(e => e[0] === p && e[2] !== "left")) tag.classList.add("fresh");
    return tag;
  }));
  const first = !view.drawn.hero;
  part("hero", [data.players, me.here], () => {
    // Each point of the star is a player. It's dark until their game is connected.
    const lit = data.players.map((p, i) => p.here || p.won ? color(i) : "#2b3352");
    const all = data.players.length > 1 && data.players.every(p => p.here || p.won);
    const event = events.findLast(e => e[2] === "won") || events.findLast(e => e[2] === "came"), burst = view.glad ? me : event?.[0];
    const big = star({ ...bigStar(lit), core: me.here ? WHITE : "#8b90b8", glow: me.here ? color(mine) : "#33406e" });
    if (burst) { big.style.setProperty("--burst", color(data.players.indexOf(burst))); big.classList.add("glad", ...(event?.[2] === "won" ? ["nova"] : [])); }
    return [el("div", { className: `together${many ? " many" : ""}` }, !many && tags(0), big, !many && tags(1)),
      el("h1", {}, me.won ? "You did it" : all ? "Everyone is here" : me.here ? "You're connected" : "Ready to play"),
      el("p", {}, me.won ? "You finished your game. Your friends can still find things in theirs." : me.here ? "Have fun! What you find now goes to your friends too." : `You're playing ${titled(me.game)}. Your progress is saved, so come back any time.`)];
  });
  if (many) part("folk", [data.players], () => [el("h2", {}, "Who's here"), tags()]);
  view.glad = false;
  const way = () => {
    if ((me.here || me.won) && !view.look) return [el("button", { type: "button", className: "link", onclick: () => { view.look = true; onPlay(); } }, me.here ? "Show the steps again" : "Play again")];
    const steps = wayIn(data, me, view, onPlay);
    if (me.here) for (const s of steps) s.done = true;
    if (floating) return [el("h2", {}, titled(me.game)), ...steps.at(-1).body.filter(n => n && !n.classList?.contains("link") && !n.classList?.contains("stuck")), el("button", { type: "button", className: "link", onclick: () => float(false) }, "Make it big again")];
    return [path(steps, view, onPlay, color(mine))];
  };
  const changes = () => [data.needs, data.refused, data.has_patch, me.here, me.won, view.was, view.played && Date.now() - view.played > 150_000];
  onPlay = () => { view.drawn.way = ""; part("way", changes(), way); };
  part("way", changes(), way);

  const fresh = view.finds === undefined ? 0 : Math.max(0, Math.min(data.finds - view.finds, data.found?.length || 0));
  if (fresh) for (const f of data.found.slice(-fresh)) view.news.push(f);
  else if (view.finds === undefined) view.news.push(...data.found || []);
  view.finds = data.finds; view.news = view.news.slice(-5);
  part("news", view.news, () => view.news.length ? [el("h2", {}, "What just happened"), el("ul", {}, ...view.news.slice().reverse().map((f, i) => {
    const who = name => { const at = data.players.findIndex(p => p.name === name), tag = el("b", {}, name === me.name ? "you" : name); tag.style.color = NAMES[Math.max(0, at) % 8]; return tag; };
    const line = el("li", { className: !first && i < Math.max(fresh, events.length) ? "new" : "" });
    if (f.text) line.append(who(f.name), f.text.slice(f.name.length)); else line.append(who(f.who), " found ", el("em", {}, f.item), ...(f.who === f.to ? [] : [" for ", who(f.to)]));
    return line;
  }))] : []);
  if (fresh) data.found.slice(-fresh).forEach((f, i) => setTimeout(comet, i * 350, f, color(data.players.findIndex(p => p.name === f.who))));
  part("foot", 1, () => [el("div", { className: "actions" }, el("button", { type: "button", className: "link", onclick: home }, "Back"))]);
}

/** Something found flies from who found it to whose it is. */
function comet({ who, to, item }, color) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches || floating) return;
  const [from, end] = [who, to].map(name => [...screen.querySelectorAll("[data-player]")].find(n => n.dataset.player === name)?.getBoundingClientRect());
  if (!from || !end || who === to) return;
  const node = el("div", { className: "comet", "aria-hidden": "true" }, item);
  node.style.setProperty("--tail", color);
  const place = box => [box.left + box.width / 2, box.top + 12], [x, y] = place(from), [a, b] = place(end), high = Math.max(20, Math.min(y, b) - 70);
  document.body.append(node); wake();
  node.animate([{ transform: `translate(${x}px, ${y}px) scale(.4)`, opacity: 0 }, { transform: `translate(${(x + a) / 2}px, ${high}px) scale(1)`, opacity: 1, offset: .5 }, { transform: `translate(${a}px, ${b}px) scale(.4)`, opacity: 0 }],
    { duration: 1700, easing: "ease-in-out" }).onfinish = () => node.remove();
}

/** Escape goes back, wherever there is a way back. */
addEventListener("keydown", e => {
  if (e.key !== "Escape" || e.target.type === "search" && e.target.value) return;
  [...screen.querySelectorAll("button.link")].find(b => ["Back", "Not now", "Make it big again"].includes(b.textContent))?.click();
});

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
