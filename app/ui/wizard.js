/* The settings wizard. It walks through a game's own settings a few at a time, and can be skipped at any point. */
const PER_PAGE = 4;

/** What this player chose earlier, kept on this PC so they can change their mind. */
function remembered(code) { try { return JSON.parse(localStorage.getItem(`settings ${code}`)) || {}; } catch { return {}; } }

function settingsLine(code, game) {
  const saved = remembered(code);
  if (saved.game !== game) return "Press your game to change its settings.";
  return `${saved.title}${saved.checks ? ` · ${saved.checks} checks` : ""}. Press your game to change its settings.`;
}

/** Some games are made on a page of their author's. It gives the player two files, and we take those in. */
async function madeElsewhere(code, game, done) {
  const { you } = await invoke("lobby", { code });
  let options = null, made = false;
  const finish = action("Done", "Saving…", async () => {
    await invoke("choose", { code, game: game.game, options, ready: true });
    localStorage.setItem(`settings ${code}`, JSON.stringify({ game: game.game, title: "Made on the game's own page" }));
    invoke("close_settings"); await done();
  }, "main");
  finish.disabled = true;
  /** A button that takes in one of the two files, and shows when it's there. */
  const take = (text, get) => {
    const line = el("p", { className: "soft", role: "status" });
    return el("div", { className: "row" }, action(text, "Pick the file…", async () => {
      const got = await get();
      if (got) line.textContent = "Got it.";
      finish.disabled = !(options && made);
    }), line);
  };
  const settings = take("Pick the settings file", async () => {
    const told = await invoke("pick_settings", { game: game.game });
    if (!told) return false;
    if (told.name !== you) throw `That file is for a player called ${told.name}. Make it once more, with ${you} as the player's name.`;
    options = told.options;
    return true;
  });
  const rom = take("Pick the game it made", async () => { const got = await invoke("pick_made", { game: game.game }); made ||= got; return got; });
  show("wizard",
    el("div", { className: "top" }, el("h1", {}, game.title)),
    el("h2", {}, "Make your game on its own page"),
    el("div", { className: "stack" }, el("ol", {}, ...game.made_on.steps.map(s => el("li", {}, s.replace("{name}", you)))),
    el("div", { className: "row" }, action("Open the page", "Opening…", () => invoke("open_page", { game: game.game, files: false }))),
    el("p", {}, "The page gives you two files. Show us both, and we do the rest."), settings, rom),
    el("div", { className: "bottom row" }, el("button", { type: "button", className: "link", onclick: () => { invoke("close_settings"); done().catch(say); } }, "Back"), finish));
  scrollTo(0, 0);
}

async function wizard(code, game, done) {
  const seen = await invoke("lobby", { code }), me = seen.players.find(p => p.name === seen.you);
  if (me?.game !== game.game) await invoke("choose", { code, game: game.game, options: {}, ready: false }); // looking again changes nothing
  let settings;
  try { settings = await invoke("settings", { game: game.game }); } catch (error) {
    // Never leave someone stuck because of a setting they may not care about.
    if (!game.made_on && !(me?.game === game.game && me.ready)) await invoke("choose", { code, game: game.game, options: {}, ready: true });
    await done(); throw error;
  }
  clearInterval(timer); current = null;
  if (game.made_on) return madeElsewhere(code, game, done);
  const before = remembered(code), known = before.game === game.game ? before : {};
  let options = { ...known.options }, base = known.title || "Default settings", changed = false, checks = null, asked = 0;
  const start = settings.presets.length > 0;
  const pages = settings.pages.flatMap(({ title, questions }) =>
    Array.from({ length: Math.ceil(questions.length / PER_PAGE) }, (_, i) => ({ title, questions: questions.slice(i * PER_PAGE, (i + 1) * PER_PAGE) })));
  const steps = pages.length + (start ? 1 : 0);
  const counter = el("div", { className: "checks", role: "status" });

  async function count() {
    const mine = ++asked;
    counter.classList.add("busy");
    const found = await invoke("checks", { game: game.game, options }).catch(() => null);
    if (mine !== asked) return;
    checks = found; counter.classList.remove("busy");
    counter.replaceChildren(...(found === null ? [] : [el("b", {}, String(found)), " things to find"]));
  }
  let soon;
  function set(name, value) { options[name] = value; changed = true; clearTimeout(soon); soon = setTimeout(count, 350); }

  async function finish(chosen, title) {
    clearTimeout(soon); options = chosen; await count();
    await invoke("choose", { code, game: game.game, options, ready: true });
    localStorage.setItem(`settings ${code}`, JSON.stringify({ game: game.game, options, title, checks }));
    invoke("close_settings"); await done();
  }

  function page(step) {
    const last = step === steps - 1, name = changed ? "Your own settings" : base;
    const next = last ? action("Done", "Saving…", () => finish(options, name), "main") : el("button", { type: "button", className: "main", onclick: () => page(step + 1) }, "Next");
    const skip = action(step === 0 ? "Skip, just play" : "Skip the rest", "Saving…", () => step === 0 ? finish({}, "Default settings") : finish(options, changed ? "Your own settings" : base));
    const back = el("button", { type: "button", className: "link", onclick: () => step ? page(step - 1) : (invoke("close_settings"), done().catch(say)) }, "Back");
    const bar = el("div", { className: "steps", role: "img", "aria-label": `Step ${step + 1} of ${steps}` }, ...Array.from({ length: steps }, (_, i) => el("i", { className: i <= step ? "on" : "" })));
    const shown = start && step === 0 ? null : pages[step - (start ? 1 : 0)];
    show("wizard",
      el("div", { className: "top" }, el("h1", {}, game.title), counter), bar,
      el("h2", {}, shown ? shown.title : "How do you want to play?"),
      shown ? el("div", { className: "questions" }, ...shown.questions.map(ask)) : templates(step),
      el("div", { className: "bottom row" }, back, skip, next));
    scrollTo(0, 0);
  }

  function templates(step) {
    const card = (title, about, chosen) => {
      const pick = el("button", { type: "button", className: "game", "aria-pressed": String(!changed && base === title) }, title, el("small", {}, about));
      pick.addEventListener("click", () => { options = { ...chosen }; base = title; changed = false; count(); page(step); });
      return pick;
    };
    return el("div", { className: "games" }, card("Default settings", "What the makers of this game suggest.", {}),
      ...settings.presets.map(p => card(p.title, "A template made for this game.", p.options)));
  }

  function ask(q) {
    const now = q.name in options ? options[q.name] : q.default;
    const id = `about-${q.name}`;
    return el("section", { role: "group", "aria-label": q.title, "aria-describedby": id }, el("h3", {}, q.title), about(q.about, id),
      q.kind === "range" ? range(q, now) : pickOne(q, now, q.kind === "toggle" ? [{ value: true, title: "Yes" }, { value: false, title: "No" }] : q.choices));
  }

  function about(text, id) {
    const box = el("p", { id, className: "about" }, text);
    if (text.length <= 220) return box;
    const cut = text.slice(0, 200).replace(/\s+\S*$/, "") + "…";
    const more = el("button", { type: "button", className: "link" }, "More");
    more.addEventListener("click", () => { box.replaceChildren(text); box.tabIndex = -1; box.focus(); });
    box.replaceChildren(cut, " ", more);
    return box;
  }

  function pickOne(q, now, choices) {
    if (now === "random" && !choices.some(c => c.value === now)) choices = [...choices, { value: now, title: "Random" }];
    if (choices.length > 6) {
      const list = el("select", { "aria-label": q.title }, ...choices.map(c => el("option", { value: c.value, selected: c.value === now }, c.title)));
      list.addEventListener("change", () => set(q.name, list.value));
      return list;
    }
    const row = el("div", { className: "chips" }, ...choices.map(c => {
      const chip = el("button", { type: "button", className: "chip", "aria-pressed": String(c.value === now) }, c.title);
      chip.addEventListener("click", () => { for (const other of row.children) other.setAttribute("aria-pressed", String(other === chip)); set(q.name, c.value); });
      return chip;
    }));
    return row;
  }

  function range(q, now) {
    const name = value => (q.named.find(n => n.value === value) || { title: value === "random" ? "Random" : String(value) }).title;
    const outside = typeof now === "number" && (now < q.min || now > q.max) || typeof now !== "number";
    const slider = el("input", { type: "range", min: q.min, max: q.max, value: outside ? q.min : now, "aria-label": q.title });
    const shown = el("output", {}, name(now));
    const put = value => { shown.textContent = name(value); slider.setAttribute("aria-valuetext", name(value)); set(q.name, value); };
    slider.setAttribute("aria-valuetext", name(now));
    slider.addEventListener("input", () => put(Number(slider.value)));
    return el("div", {}, el("div", { className: "row" }, slider, shown),
      q.named.length > 0 && el("div", { className: "chips" }, ...q.named.map(n => el("button", { type: "button", className: "chip", onclick: () => { slider.value = n.value; put(n.value); } }, n.title))));
  }

  page(0); count();
}
