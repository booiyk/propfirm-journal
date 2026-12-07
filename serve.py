#!/usr/bin/env python3
"""Serve Propfolio on a stable localhost origin. No dependencies or uploads."""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
import webbrowser

ROOT = Path(__file__).resolve().parent
ALLOWED = {"/", "/index.html", "/core.js", "/storage.js", "/demo.js", "/view.js", "/app.js", "/style.css", "/icon.svg"}


class Handler(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def handle(self):
        try:
            super().handle()
        except (ConnectionResetError, BrokenPipeError):
            # Penutupan tab boleh membatalkan koneksi keep-alive yang masih menunggu.
            pass

    def do_GET(self):
        if self.path.split("?", 1)[0] not in ALLOWED:
            self.send_error(404)
            return
        super().do_GET()

    def do_HEAD(self):
        if self.path.split("?", 1)[0] not in ALLOWED:
            self.send_error(404)
            return
        super().do_HEAD()

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    url = f"http://127.0.0.1:{args.port}"
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), partial(Handler, directory=str(ROOT)))
    except OSError as error:
        print(f"Server tidak dijalankan: {error}. Jika journal sudah terbuka, gunakan {url}.", file=sys.stderr)
        return 1
    print(f"Propfolio siap: {url}\nData tersimpan di browser pada alamat ini. Ctrl+C untuk berhenti.", flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
