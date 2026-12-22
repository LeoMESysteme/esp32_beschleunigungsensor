"""Local preview of site/dist on http://127.0.0.1:8321, compressed as a normal web server would send it."""
import gzip
import http.server
import os
import sys
from functools import lru_cache
from pathlib import Path

DIST = Path(os.environ.get("SITE_DIST", Path(__file__).resolve().parent / "dist")).resolve()
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8321
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml",
         ".avif": "image/avif", ".webp": "image/webp", ".woff2": "font/woff2", ".pdf": "application/pdf", ".csv": "text/csv; charset=utf-8"}


@lru_cache(maxsize=400)
def packed(path, stamp):
    return gzip.compress(Path(path).read_bytes(), 6)


class Handler(http.server.SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, **TYPES}

    def __init__(self, *args, **kw):
        super().__init__(*args, directory=str(DIST), **kw)

    def log_message(self, *args):
        pass

    def do_GET(self):
        path = Path(self.translate_path(self.path))
        if path.is_dir() and self.path.endswith("/"):
            path /= "index.html"
        if path.suffix not in (".html", ".js", ".css", ".svg") or not path.is_file() or "gzip" not in self.headers.get("Accept-Encoding", ""):
            return super().do_GET()
        body = packed(str(path), path.stat().st_mtime_ns)
        self.send_response(200)
        self.send_header("Content-Type", TYPES[path.suffix])
        self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    print(f"http://127.0.0.1:{PORT}/")
    http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
