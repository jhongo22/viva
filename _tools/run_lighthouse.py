#!/usr/bin/env python3
"""Run Lighthouse Desktop and Mobile audits against local noche-viva server."""

import gzip
import http.server
import io
import json
import mimetypes
import os
import socketserver
import subprocess
import threading

ROOT = r"D:\Jhongo\COSAS DE GCRISK\demos-autonomek\noche-viva"
RAW = os.path.join(ROOT, "_raw")
os.makedirs(RAW, exist_ok=True)

mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("image/webp", ".webp")

COMPRESSIBLE = (".html", ".js", ".css", ".svg", ".json", ".webmanifest", ".xml", ".txt")


class CachedQuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def end_headers(self):
        path = self.path.split("?")[0]
        if path.endswith((".woff2", ".png", ".ico", ".svg", ".webp", ".jpg", ".js", ".css")):
            self.send_header("Cache-Control", "public, max-age=31536000, immutable")
        else:
            self.send_header("Cache-Control", "public, max-age=3600")
        super().end_headers()

    def send_head(self):
        path = self.translate_path(self.path)
        if os.path.isdir(path):
            index = os.path.join(path, "index.html")
            if os.path.exists(index):
                path = index
        if not os.path.isfile(path):
            return super().send_head()
        ext = os.path.splitext(path)[1].lower()
        ae = self.headers.get("Accept-Encoding", "")
        if ext in COMPRESSIBLE and "gzip" in ae:
            with open(path, "rb") as f:
                raw = f.read()
            gz = gzip.compress(raw, compresslevel=6)
            self.send_response(200)
            self.send_header("Content-type", self.guess_type(path))
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
            self.send_header("Content-Length", str(len(gz)))
            self.end_headers()
            return io.BytesIO(gz)
        return super().send_head()


class ThreadingTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    os.chdir(ROOT)
    httpd = ThreadingTCPServer(("127.0.0.1", 0), CachedQuietHandler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    url = f"http://127.0.0.1:{port}/"
    chrome_flags = "--headless=new --enable-webgl --ignore-gpu-blocklist --use-gl=angle --use-angle=swiftshader --no-sandbox"

    try:
        for label, out_name, extra in [
            ("DESKTOP", "lh-desktop.json", ["--preset=desktop"]),
            ("MOBILE", "lh-mobile.json", []),
        ]:
            out_path = os.path.join(RAW, out_name)
            cmd = [
                "npx.cmd", "--yes", "lighthouse", url,
                "--output=json", f"--output-path={out_path}",
                "--quiet", f"--chrome-flags={chrome_flags}",
            ] + extra
            res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if res.returncode != 0:
                print(f"=== {label} ERROR rc={res.returncode} ===")
                print(res.stderr[-1200:])
                continue

            with open(out_path, encoding="utf-8") as f:
                d = json.load(f)

            print(f"\n=== {label} ===")
            for k, v in d["categories"].items():
                print(f"  {k}: {round((v['score'] or 0) * 100)}")
            for k, v in d["audits"].items():
                s = v.get("score")
                if s is not None and s < 0.99:
                    det = ""
                    items = (v.get("details") or {}).get("items") or []
                    if items:
                        det = f" ({len(items)} items)"
                    print(f"  [{k}] score={s:.2f} | {v['title']} | {v.get('displayValue', '')}{det}")
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    main()
