// Has a game that is a web page connect to our address with our name, whatever is typed in it. `to` is put before this.
// Some games bring a browser from 2018, so nothing here is newer than that.
(() => {
  const place = `${location.protocol === "https:" ? "wss" : "ws"}://${to.host}:${to.port}`;
  const own = new Set([location.host, to.site]);
  const Real = window.WebSocket;
  const theirs = url => { try { return own.has(new URL(url, location.href.replace(/^http/, "ws")).host); } catch (error) { return false; } };
  const Ours = class WebSocket extends Real {
    constructor(url, ...more) { super(theirs(url) ? url : place, ...more); }
    send(data) {
      if (typeof data === "string" && data.includes('"Connect"')) {
        try {
          const told = JSON.parse(data);
          for (const one of [].concat(told)) if (one.cmd === "Connect") one.name = to.name;
          data = JSON.stringify(told);
        } catch (error) { /* not for Archipelago */ }
      }
      super.send(data);
    }
  };
  window.WebSocket = Ours;

  // The boxes say the same, so nobody wonders, and so that a page that wants them filled in is happy.
  const typed = new WeakSet(); // the player's own words stay
  addEventListener("input", event => { if (event.isTrusted) typed.add(event.target); }, true);
  const words = box => [box.id, box.name, box.placeholder, box.getAttribute("aria-label"), ...[...(box.labels || [])].map(l => l.textContent)].filter(Boolean).map(w => w.trim().replace(/([a-z])([A-Z])/g, "$1 $2").toLowerCase());
  const is = (box, pattern) => words(box).some(w => pattern.test(w));
  const PORT = /(^|[^a-z])port([^a-z]|$)/, HOST = /(^|[^a-z])(host ?(name)?|server|address|url|ip|room)([^a-z]|$)|host ?port|archipelago\.gg/, NAME = /slot|player ?name|user ?name|^(your )?name\b/, OTHER = /image|picture|background|password/;
  const fill = (box, value) => {
    if (box.value === value || typed.has(box) || box === document.activeElement) return;
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(box, value);
    for (const kind of ["input", "change"]) box.dispatchEvent(new Event(kind, { bubbles: true }));
  };
  const look = () => {
    // Some hide the address the way others hide a password.
    const boxes = [...document.querySelectorAll("input")].filter(b => ["text", "url", "number", "search", "password", ""].includes(b.type) && !b.readOnly && !is(b, OTHER));
    const hosts = boxes.filter(b => is(b, HOST)), ports = boxes.filter(b => is(b, PORT) && !hosts.includes(b)), names = boxes.filter(b => is(b, NAME) && !hosts.includes(b) && !ports.includes(b));
    if (!hosts.length || !names.length) return; // some other question
    for (const box of hosts) fill(box, ports.length ? to.host : `${to.host}:${to.port}`);
    for (const box of ports) fill(box, `${to.port}`);
    for (const box of names) fill(box, to.name);
  };
  let soon;
  const later = () => { clearTimeout(soon); soon = setTimeout(look, 300); };
  new MutationObserver(later).observe(document, { childList: true, subtree: true });
  addEventListener("load", later);
  setInterval(look, 1000); // some empty their boxes again when they show them
})();
