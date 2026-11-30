import http.server
import json
import os
import socketserver
import subprocess
import threading

os.chdir(r"D:\Jhongo\COSAS DE GCRISK\demos-autonomek\noche-viva")


class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class S(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True


httpd = S(("127.0.0.1", 0), H)
port = httpd.server_address[1]
threading.Thread(target=httpd.serve_forever, daemon=True).start()

out = r"D:\Jhongo\COSAS DE GCRISK\demos-autonomek\noche-viva\_raw\lh-perf"
os.makedirs(out, exist_ok=True)
subprocess.run([
    "npx.cmd", "--yes", "lighthouse",
    f"http://127.0.0.1:{port}/",
    "--only-categories=performance",
    "--preset=desktop",
    "--save-assets",
    f"--output-path={out}\\r.json",
    "--output=json",
    "--quiet",
    "--chrome-flags=--headless=new --enable-webgl --ignore-gpu-blocklist --use-gl=angle --use-angle=swiftshader --no-sandbox",
])
httpd.shutdown()

tr = json.load(open(out + r"\r-0.trace.json", encoding="utf-8"))
evs = [e for e in tr["traceEvents"] if e.get("ph") == "X" and e.get("dur", 0) > 25000]
evs.sort(key=lambda e: -e["dur"])
for e in evs[:25]:
    print(f"{e['dur']/1000:7.1f}ms | {e['cat']:25s} | {e['name']:30s} | {str(e.get('args', {}))[:130]}")

