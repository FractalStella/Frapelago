"""Shows a game that is a web page of ours. Browsers only let some pages work when they come from a server."""
import functools
import http.server
import os
import sys
import webbrowser


class Quiet(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript", ".mjs": "text/javascript", ".wasm": "application/wasm"}

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    folder, page = os.path.split(sys.argv[1])
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=folder))
    if "FRAPELAGO_CHECK" not in os.environ:
        webbrowser.open(f"http://localhost:{server.server_port}/{page}")
        server.serve_forever()
