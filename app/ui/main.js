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

function show(...nodes) { screen.replaceChildren(...nodes.filter(Boolean)); }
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
  const invite = el("input", { placeholder: "Paste the invite link here", autocomplete: "off", spellcheck: false, "aria-label": "Invite link" });
  const joinButton = action("Join", "Joining…", async () => lobby(await invoke("join", { invite: invite.value, name: name.value })));
  invite.addEventListener("keydown", e => { if (e.key === "Enter") joinButton.click(); });
  show(
    el("h1", {}, "Play together"),
    el("p", { className: "soft" }, "Everyone plays their own game. The things you find help your friends in theirs."),
    el("label", {}, "Your name", name),
    action("New game", "Making your game…", async () => lobby(await invoke("new_game", { name: name.value })), "main big"),
    el("h2", {}, "Got an invite?"), el("div", { className: "row" }, invite, joinButton),
    saved.seats.length > 0 && el("h2", {}, "Your games"),
    saved.seats.length > 0 && el("ul", { className: "list" }, ...saved.seats.map(seat =>
      el("li", {}, el("span", { className: "grow" }, `Game ${seat.code}`), action("Open", "Opening…", () => lobby(seat.code))))),
  );
}

async function joinScreen(link) {
  clearInterval(timer); current = null;
  const saved = await invoke("saved");
  const code = link.replace(/\/+$/, "").split("/").pop().toUpperCase();
  if (saved.seats.some(s => s.code === code)) return lobby(code);
  const name = el("input", { value: saved.name, maxLength: 16, autocomplete: "off", spellcheck: false });
  const join = action("Join", "Joining…", async () => lobby(await invoke("join", { invite: link, name: name.value })), "main big");
  name.addEventListener("keydown", e => { if (e.key === "Enter") join.click(); });
  show(el("h1", {}, "You're invited"), el("p", { className: "soft" }, "Pick a name your friends will recognise."),
    el("label", {}, "Your name", name), join, el("button", { className: "link", onclick: home }, "Not now"));
  name.focus();
}

async function lobby(code) {
  clearInterval(timer); current = code;
  const link = await invoke("invite_link", { code });
  let drawn = "";
  const refresh = async () => {
    const data = await invoke("lobby", { code });
    if (current !== code) return;
    const now = JSON.stringify(data);
    if (now !== drawn) { drawn = now; (data.state === "open" ? gathering : started)(data, link, refresh); }
  };
  try { await refresh(); } catch (error) { await home(); throw error; }
  timer = setInterval(() => refresh().then(() => say(""), say), 2000);
}

function people(data) {
  return el("ul", { className: "list" }, ...data.players.map(p => el("li", {},
    el("span", { className: "grow" }, el("b", {}, p.name), p.name === data.you ? " (you)" : "",
      el("span", { className: "soft" }, p.game ? ` · ${p.game}` : " · picking a game")),
    data.state === "open" && (p.ready ? el("span", { className: "good" }, "✓ Ready") : el("span", { className: "soft" }, "Not ready")))));
}

function gathering(data, link, refresh) {
  const me = data.players.find(p => p.name === data.you);
  const waiting = data.players.filter(p => !p.ready).map(p => p.name);
  const invite = el("input", { value: link, readOnly: true, "aria-label": "Invite link", onfocus: e => e.target.select() });
  const copy = el("button", { type: "button" }, "Copy");
  copy.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(link); } catch { invite.select(); document.execCommand("copy"); }
    copy.textContent = "Copied"; setTimeout(() => copy.textContent = "Copy", 1500);
  });
  const start = action("Start", "Creating your game. This can take a minute…", async () => { await invoke("start", { code: data.code }); await refresh(); }, "main big");
  if (waiting.length) { start.disabled = true; start.textContent = !me.ready ? "Pick your game first" : `Waiting for ${waiting.length === 1 ? waiting[0] : waiting.length + " players"}`; }
  show(
    el("h1", {}, me.host ? "Invite your friends" : "You're in"),
    me.host ? el("p", { className: "soft" }, "Send them this link. They'll show up below.") : el("p", { className: "soft" }, "Pick your game. The host starts when everyone is ready."),
    me.host && el("div", { className: "row" }, invite, copy),
    el("h2", {}, "Your game"),
    el("div", { className: "games" }, ...games.map(g => {
      const pick = el("button", { type: "button", className: "game", "aria-pressed": String(me.game === g.game) },
        el("b", {}, g.title), el("span", { className: "soft" }, g.about),
        !g.stable && el("span", { className: "warn" }, "Still rough: it may break partway through."));
      pick.addEventListener("click", async () => {
        say("");
        try { await invoke("choose", { code: data.code, game: g.game, ready: true }); await refresh(); } catch (error) { say(error); }
      });
      return pick;
    })),
    el("h2", {}, "Players"), people(data),
    el("div", { className: "actions" }, me.host && start, leave(data, me.host ? "Close this game" : "Leave")),
  );
}

function started(data) {
  const me = data.players.find(p => p.name === data.you);
  show(
    el("h1", {}, "Ready to play"), el("p", { className: "soft" }, `You're playing ${me.game}. Your progress is saved, so come back any time.`),
    action("Play", "Opening your game…", async () => { await invoke("play", { code: data.code }); await new Promise(r => setTimeout(r, 6000)); }, "main big"),
    el("h2", {}, "Players"), people(data), el("button", { className: "link", onclick: home }, "Back"),
  );
}

function leave(data, label) {
  let sure = false;
  const button = el("button", { className: "link", type: "button" }, label);
  button.addEventListener("click", async () => {
    if (!sure) { sure = true; button.textContent = `${label}? Press again to confirm`; return; }
    try { await invoke("leave", { code: data.code }); await home(); } catch (error) { say(error); }
  });
  return el("div", {}, el("button", { className: "link", type: "button", onclick: home }, "Back"), " ", button);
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
