// Shows what this device can use first. Without this script, everything is there.
const os = /android|iphone|ipad|mac os/i.test(navigator.userAgent) ? "other" : /windows/i.test(navigator.userAgent) ? "windows" : /linux/i.test(navigator.userAgent) ? "linux" : "other";
const join = document.querySelector(".join");
for (const part of document.querySelectorAll("[data-os]")) {
  const here = part.dataset.os === os;
  if (part.matches("a") && os !== "other") part.classList.toggle("main", here);
  if (part.matches("p") || os === "other") part.hidden = !here;
  if (here && part.matches("a")) part.parentElement.prepend(part);
}
if (join && os === "other") {
  // It can't run here, so help them take the invite to a computer.
  for (const part of document.querySelectorAll("[data-step]")) part.hidden = true;
  const copy = Object.assign(document.createElement("button"), { className: "button main", textContent: "Copy this link" });
  copy.addEventListener("click", async () => {
    try {
      if (navigator.share) await navigator.share({ url: location.href }); else await navigator.clipboard.writeText(location.href);
      copy.textContent = navigator.share ? "Shared" : "Copied";
    } catch { /* they changed their mind */ }
  });
  document.querySelector(".words").append(copy);
} else if (join && document.querySelector("a[data-os]")) {
  // Getting it comes first. Joining becomes the big one once they did, also when they come back later.
  const got = () => { localStorage.setItem("got", "yes"); join.classList.add("main"); for (const a of document.querySelectorAll("a[data-os]")) a.classList.remove("main"); };
  join.classList.remove("main");
  if (localStorage.getItem("got")) got();
  for (const a of document.querySelectorAll("a[data-os]")) a.addEventListener("click", () => setTimeout(got, 500));
}
