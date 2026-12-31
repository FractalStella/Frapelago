// Clicks through the installed Windows app like a player would: new game, pick APQuest, skip the settings, start, play.
// Needs the app running with --remote-debugging-port=9222 for its WebView2 (see app.yml), and playwright-core.
import { chromium } from "playwright-core";
const browser = await chromium.connectOverCDP("http://127.0.0.1:9222");
const context = browser.contexts()[0];
const page = context.pages()[0] ?? await context.waitForEvent("page", { timeout: 60_000 });  // it may still be opening
page.setDefaultTimeout(180_000);
page.on("pageerror", error => console.log("page error:", error.message));
let step = 0;
const picture = async () => page.screenshot({ path: `pictures/${++step}.png` });
const press = name => page.getByRole("button", { name }).click();
try {
  await page.getByLabel("Your name").fill("Żaba"); await page.waitForTimeout(1500); await picture();
  await press("New game"); await page.getByRole("heading", { name: "Invite your friends" }).waitFor(); await page.waitForTimeout(1500); await picture();
  await press("Pick your game"); await page.getByLabel("Search for a game").fill("apquest"); await page.waitForTimeout(500); await picture();
  await press(/^APQuest/); await page.locator(".checks b").waitFor(); await picture();
  await press("Skip, use the defaults"); await press(/^Start$/);
  await page.getByRole("heading", { name: "Ready to play" }).waitFor(); await page.waitForTimeout(1500); await picture();
  await press(/^Play$/); await page.waitForTimeout(40_000);
  if (await page.locator("#error").isVisible()) throw new Error(await page.locator("#error").textContent());
} finally { await picture(); await browser.close(); }
