"""Opens a game that is a web page the way the launcher does, presses what looks like its connect button, and tells whether it
connected with our name. Used by the Connect workflow, with the command that would open the game."""
import asyncio
import json
import os
import re
import sys

import websockets
from playwright.async_api import async_playwright

NAME = "Żaba"
came = []


async def archipelago(socket):
    """Just enough of an Archipelago server to see who comes."""
    version = {"major": 0, "minor": 6, "build": 8, "class": "Version"}
    came.append("socket")
    await socket.send(json.dumps([{"cmd": "RoomInfo", "version": version, "generator_version": version, "tags": ["AP"], "password": False, "permissions": {"release": 7, "collect": 7, "remaining": 7}, "hint_cost": 10,
        "location_check_points": 1, "games": ["Archipelago"], "datapackage_checksums": {}, "seed_name": "1", "time": 1.0}]))
    async for text in socket:
        for one in json.loads(text):
            if one["cmd"] == "GetDataPackage":
                await socket.send(json.dumps([{"cmd": "DataPackage", "data": {"games": {}}}]))
            if one["cmd"] == "Connect":
                came.append(one["name"])
                await socket.send(json.dumps([{"cmd": "ConnectionRefused", "errors": ["InvalidGame"]}]))


async def main():
    process = await asyncio.create_subprocess_exec(*sys.argv[1:], env={**os.environ, "BROWSER": "echo OPEN %s", "PYTHONUNBUFFERED": "1"}, stdout=asyncio.subprocess.PIPE)
    try:
        address = None
        while address is None:
            line = (await asyncio.wait_for(process.stdout.readline(), 90)).decode()
            if not line:
                return print("NO PAGE")
            address = line.split()[1] if line.startswith("OPEN ") else None
        async with websockets.serve(archipelago, "localhost", 1234), async_playwright() as p:
            browser = await p.chromium.launch(args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader"])
            page = await browser.new_page()
            wrong = []
            page.on("pageerror", lambda e: wrong.append(str(e)[:150]))
            page.on("requestfailed", lambda r: wrong.append(f"{r.url[:100]} {r.failure}"))
            page.on("response", lambda r: r.status >= 400 and wrong.append(f"{r.status} {r.url[:100]}"))
            page.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
            await page.goto(address, wait_until="domcontentloaded", timeout=60000)
            await page.wait_for_timeout(6000)
            pressed = []
            for turn in range(8):
                if NAME in came:
                    break
                buttons = await page.query_selector_all("button, input[type=submit], input[type=button], [role=button], a, summary")
                for first, button in [(first, button) for first in (True, False) for button in buttons]:
                    try:
                        text = ((await button.inner_text()) or await button.get_attribute("value") or await button.get_attribute("aria-label") or "").strip()[:40]
                        if re.search(r"solo|free ?play|standalone|single|restart|practice", text, re.I) or first and not re.search(r"connect|join|log ?in", text, re.I):
                            continue
                        if text not in pressed and re.search(r"connect|join|log ?in|start|play|submit|enter|^go\b|^ok\b|archipelago|multiworld|settings|options", text, re.I) and "disconnect" not in text.lower() and await button.is_visible() and not (await button.get_attribute("href") or "#").startswith("http"):
                            pressed.append(text)
                            await button.click(timeout=2000)
                            await page.wait_for_timeout(1500)
                            break
                    except Exception:
                        pass
                await page.wait_for_timeout(1000)
            boxes = await page.evaluate("[...document.querySelectorAll('input')].map(b => [b.type, b.id || b.name || b.placeholder, b.value].join(':')).slice(0, 14)")
            told = f"boxes {boxes}, pressed {pressed}, came {came[:4]}"
            if NAME in came:
                return print(f"PAGE CONNECTED {told}")
            words = re.sub(r"\s+", " ", await page.evaluate("document.body?.innerText || ''"))[:300]
            canvas = await page.evaluate("document.querySelectorAll('canvas').length")
            print(f"PAGE NOT {told}, canvas {canvas}, wrong {wrong[:6]}, says {words!r}")
    finally:
        process.terminate()

asyncio.run(main())
