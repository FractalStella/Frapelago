"""Asks GitHub on the tests' behalf, signed in, because it answers strangers only 60 questions an hour. Needs GH_TOKEN."""
import http.server
import os
import urllib.error
import urllib.request

answers = {}


class Relay(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in answers:
            request = urllib.request.Request("https://api.github.com" + self.path, headers={"Authorization": f"Bearer {os.environ['GH_TOKEN']}", "User-Agent": "Frapelago"})
            try:
                with urllib.request.urlopen(request, timeout=60) as reply:
                    answers[self.path] = (reply.status, reply.read())
            except urllib.error.HTTPError as error:
                answers[self.path] = (error.code, error.read())
        status, body = answers[self.path]
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


http.server.ThreadingHTTPServer(("127.0.0.1", 8789), Relay).serve_forever()
