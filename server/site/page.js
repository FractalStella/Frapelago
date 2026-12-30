// Shows the download for this computer first. Without this script, both are there.
const os = /android|iphone|ipad|mac os/i.test(navigator.userAgent) ? "other" : /windows/i.test(navigator.userAgent) ? "windows" : /linux/i.test(navigator.userAgent) ? "linux" : "other";
for (const part of document.querySelectorAll("[data-os]")) {
  const here = part.dataset.os === os;
  if (part.matches("a") && os !== "other") part.classList.toggle("main", here && !document.querySelector(".join"));
  if (part.matches("p")) part.hidden = part.dataset.os !== os;
  if (here && part.matches("a")) part.parentElement.prepend(part);
}
