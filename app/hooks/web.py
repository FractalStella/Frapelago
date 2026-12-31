"""Shows a game that is a web page, in the player's browser: one of ours, or one from its own site. It goes through here so
that the page connects to the right place by itself (see connect.js). Browsers also want some pages to come from a server."""
import functools
import hashlib
import html
import http.server
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
AGENT = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36"}
# What a site says about how its pages may be shown is about its own address, and the rest is no longer true.
DROP = {"content-security-policy", "content-security-policy-report-only", "x-frame-options", "strict-transport-security", "content-encoding", "content-length",
        "transfer-encoding", "connection", "keep-alive", "alt-svc", "set-cookie", "server", "date", "clear-site-data"}


def with_script(page: bytes, script: str) -> bytes:
    text = page.decode("utf-8", "surrogateescape")
    text = re.sub(r"<meta[^>]+http-equiv=[\"']?content-security-policy[^>]*>", "", text, flags=re.I)
    tag = f"<script>{script}</script>"
    start = re.search(r"<head(\s[^>]*)?>", text, re.I) or re.search(r"<html(\s[^>]*)?>", text, re.I) or re.match(r"\s*<!doctype[^>]*>", text, re.I)
    at = start.end() if start else 0
    return (text[:at] + tag + text[at:]).encode("utf-8", "surrogateescape")


class Quiet(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript", ".mjs": "text/javascript", ".wasm": "application/wasm"}
    script = ""

    def log_message(self, *_):
        pass

    def answer(self, status, headers, body):
        self.send_response(status)
        for name, value in headers:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)


class Ours(Quiet):
    """A page in a folder of ours."""

    def do_GET(self):
        path = self.translate_path(self.path)
        if os.path.isdir(path):
            path = os.path.join(path, "index.html")
        if not path.endswith((".html", ".htm")) or not os.path.isfile(path):
            return super().do_GET()
        with open(path, "rb") as file:
            self.answer(200, [("Content-Type", "text/html"), ("Cache-Control", "no-cache")], with_script(file.read(), self.script))


class Theirs(Quiet):
    """A page on its own site."""
    site = ""

    def do_GET(self):
        length = int(self.headers.get("Content-Length") or 0)
        sent = {**AGENT, "Referer": self.site + "/"}
        for name in ("Accept", "Accept-Language", "Content-Type", "Range"):
            if self.headers.get(name):
                sent[name] = self.headers[name]
        request = urllib.request.Request(self.site + self.path, self.rfile.read(length) if length else None, sent, method=self.command)
        try:
            reply = urllib.request.urlopen(request, timeout=60)
        except urllib.error.HTTPError as error:
            reply = error
        except OSError:
            return self.answer(502, [("Content-Type", "text/plain")], b"This game's site can't be reached. Check your internet connection and try again.")
        with reply:
            body = reply.read()
        # The page has to know that it moved, or it looks for its own files in the wrong place.
        if self.command == "GET" and reply.geturl() != request.full_url and reply.geturl().startswith(self.site + "/"):
            return self.answer(302, [("Location", reply.geturl()[len(self.site):])], b"")
        headers = [(name, value) for name, value in reply.headers.items() if name.lower() not in DROP]
        if reply.headers.get_content_type() == "text/html":
            body = with_script(body, self.script)
        self.answer(reply.status, headers, body)

    do_POST = do_HEAD = do_GET


def inside_itch(page: str) -> str:
    """itch.io shows a game in a frame, from another address."""
    if not urllib.parse.urlsplit(page).hostname.endswith(".itch.io"):
        return page
    with urllib.request.urlopen(urllib.request.Request(page, headers=AGENT), timeout=60) as reply:
        text = html.unescape(reply.read().decode("utf-8", "replace"))
    found = re.search(r"<iframe[^>]+src=\"((?:https:)?//[^\"]*itch\.zone/[^\"]+)\"", text)
    return urllib.parse.urljoin(page, found[1]) if found else page


def serve(page: str, host: str, port: str, name: str, code: str):
    """A server with the page on it, and the address to open."""
    theirs = page.startswith("https://")
    if theirs:
        parts = urllib.parse.urlsplit(inside_itch(page))
        kind = type("Handler", (Theirs,), {"site": f"{parts.scheme}://{parts.netloc}"})
        path = urllib.parse.urlunsplit(("", "", parts.path or "/", parts.query, parts.fragment))
    else:
        folder, file = os.path.split(page)
        kind, path = type("Handler", (Ours,), {}), "/" + urllib.parse.quote(file)
    to = json.dumps({"host": host, "port": port, "name": name, "site": parts.netloc if theirs else ""}).replace("<", "\\u003c")
    with open(os.path.join(HERE, "frapelago_connect.js"), encoding="utf-8") as file:
        kind.script = f"(to => {{\n{file.read()}\n}})({to});"
    handler = kind if theirs else functools.partial(kind, directory=folder)
    # Browsers keep what a page saves by its address, so each shared game always gets the same one, and one of its own.
    own = 42000 + int(hashlib.sha256(f"{page} {code}".encode()).hexdigest(), 16) % 6000
    for at in [*range(own, own + 5), 0]:
        try:
            server = http.server.ThreadingHTTPServer(("127.0.0.1", at), handler)
            break
        except OSError:
            continue
    return server, f"http://localhost:{server.server_port}{path}"


if __name__ == "__main__":
    server, address = serve(*sys.argv[1:6])
    if "FRAPELAGO_CHECK" not in os.environ:
        webbrowser.open(address)
        server.serve_forever()
