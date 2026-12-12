#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地预览服务器：对文本类资源做 gzip，模拟线上 CDN 的压缩行为。

用法：python3 serve.py [port] [root]
"""
import gzip
import http.server
import os
import socketserver
import sys

ROOT = sys.argv[2] if len(sys.argv) > 2 else os.getcwd()
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8866

COMPRESSIBLE = (".html", ".css", ".js", ".json", ".svg", ".xml", ".txt")


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def do_GET(self):
        path = self.translate_path(self.path)
        if os.path.isdir(path):
            path = os.path.join(path, "index.html")
        if not os.path.isfile(path) or not path.endswith(COMPRESSIBLE):
            return super().do_GET()
        try:
            with open(path, "rb") as fh:
                body = fh.read()
        except OSError:
            return super().do_GET()
        gz = "gzip" in self.headers.get("Accept-Encoding", "")
        out = gzip.compress(body, 6) if gz else body
        self.send_response(200)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Content-Length", str(len(out)))
        if gz:
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(out)

    def log_message(self, *a):
        pass


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    with Server(("127.0.0.1", PORT), Handler) as httpd:
        httpd.serve_forever()