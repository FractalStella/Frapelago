/* The way to playing together, as a line of stars. Each star is one thing to do. It lights up when that's done, by itself
   wherever we can tell, and then the light travels on to the next one. */

/** What this player already did, kept on this PC. Setting a game up only happens once. */
const kept = {
  read(key) { try { return JSON.parse(localStorage.getItem(`path ${key}`)) || {}; } catch { return {}; } },
  add(key, what) { localStorage.setItem(`path ${key}`, JSON.stringify({ ...kept.read(key), [what]: true })); },
};

/** What a listening star tells: small rings going out, and what we hear. `mood` is "", "near" or "wrong". */
function signal(text, mood = "") {
  if (mood) tell(text);
  return el("p", { className: `signal ${mood}` }, el("i", { "aria-hidden": "true" }), el("span", {}, text));
}

/** Draws the steps. Only the one to do now is open; the others open with a press.
    A step is { key, title, done, body: [nodes], tick } where `tick` is for things only the player can know. */
function path(steps, view, redraw, color = "#e8c93c") {
  const now = steps.findIndex(s => !s.done);
  view.lit ??= new Set(steps.filter(s => s.done).map(s => s.key));
  if (view.now !== steps[now]?.key) {
    if (view.now !== undefined) setTimeout(() => document.querySelector(".path .now")?.scrollIntoView({ block: "nearest", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }), 60);
    view.now = steps[now]?.key; view.open = view.now;
  }
  return el("ol", { className: "path" }, ...steps.map((step, i) => {
    const state = step.done ? "done" : i === now ? "now" : "later", open = view.open === step.key;
    const fresh = step.done && !view.lit.has(step.key);
    if (step.done) view.lit.add(step.key); else view.lit.delete(step.key);
    const shape = step.done ? { core: color, depth: 2 } : { core: i === now ? "#c8d4ff" : "#56628e", depth: 0, wire: true };
    const head = el("button", { type: "button", className: "step", "aria-expanded": String(open), onclick: () => { view.open = open ? null : step.key; redraw(); } },
      step.title, " ", el("small", {}, step.done ? step.before ? "Done before" : "Done" : i === now ? "Now" : ""));
    head.dataset.key = `step ${step.key}`;
    return el("li", { className: `${state}${fresh ? " fresh" : ""}`, ...(i === now ? { "aria-current": "step" } : {}) },
      star({ ...shape, id: `${view.id} ${step.key}`, turn: i * .7 }),
      el("div", { className: "told" }, head, open && el("div", { className: "body" }, ...step.body.filter(Boolean),
        step.tick && !step.done && el("button", { type: "button", className: "tick", onclick: () => { step.tick(); redraw(); } }, "Done, next"))));
  }));
}

const TOGETHER = /^(It|That |The address is|If|The mod|They|That|You need|By |With |Next time|A black|What you|Its |Under |Say |Press Yes|Wait|Without one|When|Fill it in|Sign in there|After|There|Each|Both|The two|The helper|The game (opens|is)|Then the game|Then press Play again|Play in|Large|This map|Allow|F\d+ )/;
/** Not something to do, but good to know before the game opens. */
const NOTE = /^(This (needs|changes|is for|one runs|one is|is a|uses)|You (need|play)|It (needs|takes)|Taking everything|YARG needs|Your saved|(The first time, )?((the|this) (game (takes|asks)|map has|mod was)|it (asks|takes)|(Steam|Windows|RPCS3) asks)|The arrow keys|Options and then|Leave the two|The window next to the game downloads)/i;
const FIRST = /^(In Steam,|Before|First |Install |This (needs|uses|one|is)|You (need|play)|It needs|Get version|Show Frapelago|Start the (game once|ones)|Make a new application|If yours is|Your saved|Remove the save|Play the (25th|game once)|Play a level|Make a new (free )?character|On osu|YARG|If you never|The Steam version)/;

/** A window opening is no step by itself, but what to do in it is. */
const OPENS = /^[^.]{0,60}\b(opens( first| once more)?|opens with everything filled in)\.$/;

/** An author's words about setting a game up, as one step for each thing to do. */
function tasks(once) {
  const found = [];
  for (const said of once.replace(/([.!?])\s+(?=[A-Z])/g, "$1\n").split("\n")) {
    if (/^(Then )?press Play( here)?\.$/i.test(said)) continue; // there's a star for that already
    const last = found.at(-1);
    if (last && (TOGETHER.test(said) || OPENS.test(last.text))) { last.text += ` ${said}`; continue; }
    const before = found.findLast(t => !t.note);
    found.push({ text: said, note: NOTE.test(said), first: (!before || before.first) && FIRST.test(said) });
  }
  return found;
}

/** A step's own name: its first few words that say what to do. */
function named(text) {
  const beta = text.match(/ choose (\S+?)\.?$/);
  if (/^In Steam/.test(text)) return /Betas/.test(text) && beta ? `In Steam, choose ${beta[1]}` : /Cloud/.test(text) ? "In Steam, turn off its cloud saves" : "Change one thing in Steam";
  const [first, second] = text.split(/\.\s+(?=[A-Z])/);
  const start = (second && OPENS.test(`${first}.`) ? second : first).replace(/^Then,? /, "")
    .replace(/^(In|On|At|Under|Before|Without|With|If|The first time|The very first time|When)\b[^,]{0,70}, (then )?/, "").split(/, |; /)[0].replace(/\.$/, "");
  const where = text.match(/^(?:In|On|Under) [^,]{0,40}(?=, )/)?.[0]; // "Press Play" says little without it
  const words = start.split(" ").length < 3 && where && !/that opens/.test(where) ? [...start.split(" "), ...`${where[0].toLowerCase()}${where.slice(1)}`.split(" ")] : start.split(" "), short = words.length > 9 ? words.slice(0, 8).join(" ") + "…" : words.join(" ");
  return /^If /.test(text) ? `If needed: ${short[0].toLowerCase()}${short.slice(1)}` : short[0].toUpperCase() + short.slice(1);
}

/** The words of a step. Web addresses in them can be pressed, and what's changed in Steam opens there. */
function told(text, game) {
  const site = /\b(?:[a-z0-9-]+\.)+(?:com|dev|sh|io|gg|net|org|ms)(?:\/[\w./-]*[\w/])?/g, nodes = [];
  let at = 0;
  for (const found of text.matchAll(site)) {
    nodes.push(text.slice(at, found.index), el("button", { type: "button", className: "site", onclick: () => invoke("open_link", { game, link: found[0] }).catch(say) }, found[0]));
    at = found.index + found[0].length;
  }
  return [el("p", {}, ...nodes, text.slice(at)), /^In Steam, (right-click|give)/.test(text) && action("Open its properties in Steam", "Opening Steam…", () => invoke("steam_properties", { game }))];
}

/** Something to copy into the game. The next one lights up once this one is copied. */
function toCopy(rows, view, redraw) {
  view.copied ??= {};
  const next = rows.find(([label]) => !view.copied[label])?.[0];
  return el("div", { className: "where" }, ...rows.map(([label, value]) => {
    const box = el(value.length > 34 ? "textarea" : "input", { value, readOnly: true, "aria-label": label, onfocus: e => e.target.select(), ...(value.length > 34 ? { rows: 2 } : {}) });
    return el("div", { className: `row${label === next ? " next" : ""}` }, el("span", {}, label), box,
      el("button", { type: "button", "aria-label": `Copy ${label === "Type" ? "the line" : label.toLowerCase()}`, onclick: async () => {
        try { await navigator.clipboard.writeText(value); } catch { box.select(); document.execCommand("copy"); }
        view.copied[label] = true; view.last = label; tell(`${label} copied.`); redraw();
      } }, view.copied[label] ? "Copied" : "Copy"));
  }), el("p", { className: "soft" }, view.last ? `${view.last} copied. Click its box in the game, empty it, and press Ctrl and V together.` : (rows.length > 1 ? "Copy one, then paste" : "Copy it, then paste") + " it in the game with Ctrl and V. If it asks for a password, leave that empty."));
}

/** What the player still has to get or show us before their game can open. */
function getting(needs, game, view) {
  const called = titled(game);
  view.wanted ??= {};
  const steps = [], missing = new Set();
  const want = (key, title, ...body) => { missing.add(key); view.wanted[key] = title; steps.push({ key, title, body }); };
  if (needs.windows) return [{ key: "windows", title: "This one needs Windows", body: [el("p", {}, `${called} can only connect on Windows for now. Open Frapelago on a Windows computer to play it.`)] }];
  const find = (label, className) => action(label, "Pick the game's folder…", () => invoke("find_myself", { game }), className);
  if (needs.folder) want("folder", "Show us your game", el("p", {}, needs.place || `You need your own copy of ${called}. Show us the folder it's in, and you won't be asked again.`), find("Find my game", "main"));
  if (needs.steam) want("steam", `Get ${called}`, el("p", {}, `You need ${called} from Steam.`),
    action("Get it in Steam", "Opening Steam…", async () => { await invoke("get_in_steam", { game }); await new Promise(r => setTimeout(r, 3000)); }, "main"),
    signal("Watching Steam. This star lights up when the game is installed."), find("I have it, find it myself", "link"));
  (needs.workshop || []).forEach((id, i, all) => want(`workshop ${id}`, all.length > 1 ? `Get add-on ${i + 1} of ${all.length}` : "Get its add-on",
    el("p", {}, "It's in Steam's Workshop. Press Subscribe on the page that opens."), action("Open it in Steam", "Opening Steam…", () => invoke("open_workshop", { id }), "main"),
    signal("Watching Steam. This star lights up when the add-on is there.")));
  for (const file of needs.files) {
    const pick = (label, className) => action(label, "Pick the file…", () => invoke("pick_file", { game, setting: file.setting }), className);
    if (!file.page) { want(file.setting, `Show us ${file.title}`, el("p", {}, /^your /.test(file.title) ? `This is a file copied from ${file.title.replace(/'s? .*/, "").replace(/^your/, "your own")}, and ${called} can't run without it. We can't give it to you. If you don't know what it is, ask someone who has played its games on a computer, or pick another game.` : `This game needs your own copy of ${file.title}, as a file on this computer. You only have to show it once.`), pick("Pick the file", "main")); continue; }
    const heard = needs.heard?.[file.setting], name = heard?.name;
    want(file.setting, `Get ${file.title}`,
      el("p", {}, `Only its own site can give it to you, for free. Open the page, sign in if it asks, and press its download button.`),
      action(heard ? "Open its page again" : "Open its page", "Opening your browser…", () => invoke("open_file_page", { game, setting: file.setting }), heard ? "" : "main"),
      heard && (heard.state === "coming" ? signal(`Something is coming in: ${name}`, "near")
        : heard.state === "wrong" ? signal(`${name} came in, but that isn't it. Look for ${file.title} on the page.`, "wrong")
        : signal("Watching your Downloads folder. We take it from there, and put it in the right place.")),
      pick("I have it, pick it myself", "link"));
  }
  const had = Object.entries(view.wanted).filter(([key]) => !missing.has(key)).map(([key, title]) => ({ key, title, done: true, body: [el("p", {}, "It's there.")] }));
  return [...had, ...steps];
}
