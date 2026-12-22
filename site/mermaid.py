"""Draw the Mermaid diagrams of the docs once, so the website needs no Mermaid at run time.

Run this after a ```mermaid block changed; build.py names the page when a drawing is missing:

    python site/mermaid.py [--all]

Every block is stored as site/mermaid/<hash of its text>.svg. Colours are written as CSS variables of the site theme, so
one drawing serves light and dark. Mermaid itself comes from the copy inside Visual Studio Code (MIT licence) and runs in
a headless Edge; nothing is installed or downloaded. Set MERMAID_DIR or EDGE when they are elsewhere.
"""
import argparse
import hashlib
import http.server
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "mermaid"
FENCE = re.compile(r"^([ \t]*)```mermaid[ \t]*\n(.*?)^[ \t]*```[ \t]*$", re.S | re.M)
EDGE = Path(os.environ.get("EDGE", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"))

# Stand-in colours that Mermaid accepts and computes with, and the theme variable each one becomes.
COLOURS = {"#fafb01": "var(--paper)", "#e1e201": "var(--fill)", "#101101": "var(--ink)", "#505101": "var(--soft)",
           "#909101": "var(--line)"}


def key(text):
    return hashlib.sha1("\n".join(line.rstrip() for line in text.strip().splitlines()).encode()).hexdigest()[:12]


def blocks(text):
    """Every Mermaid block of a page without its indentation."""
    for indent, body in FENCE.findall(text):
        yield "\n".join(line[len(indent):] if line.startswith(indent) else line for line in body.splitlines()).strip() + "\n"


def mermaid_dir():
    if os.environ.get("MERMAID_DIR"):
        return Path(os.environ["MERMAID_DIR"])
    code = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Microsoft VS Code"
    found = sorted(code.glob("*/resources/app/extensions/mermaid-markdown-features/webview-out"), key=lambda p: p.stat().st_mtime)
    if not found:
        sys.exit("Mermaid not found in Visual Studio Code. Set MERMAID_DIR.")
    return found[-1]


PAGE = """<!doctype html><meta charset="utf-8"><style>
@font-face { font-family: Inter; src: url(/font.woff2); font-weight: 400 700 }
body { font: 15px Inter }</style><body><script type="module">
const jobs = JOBS, names = CHUNKS;
const post = (o) => fetch("/result", { method: "POST", body: JSON.stringify(o) });
try {
  await document.fonts.load("15px Inter");
  let mermaid;
  for (const name of names) {
    const m = await import("/m/" + name);
    mermaid = Object.values(m).find((v) => v && typeof v.initialize === "function" && typeof v.render === "function");
    if (mermaid) break;
  }
  mermaid.initialize({ startOnLoad: false, theme: "base", htmlLabels: false, securityLevel: "strict",
    fontFamily: "Inter, sans-serif", fontSize: 15,
    flowchart: { htmlLabels: false, curve: "linear", nodeSpacing: 36, rankSpacing: 44, padding: 12, useMaxWidth: false },
    sequence: { useMaxWidth: false, mirrorActors: false }, state: { useMaxWidth: false },
    themeVariables: { fontFamily: "Inter, sans-serif", fontSize: "15px", background: "#fafb01", mainBkg: "#fafb01",
      primaryColor: "#fafb01", primaryTextColor: "#101101", primaryBorderColor: "#101101", secondaryColor: "#e1e201",
      secondaryTextColor: "#101101", secondaryBorderColor: "#909101", tertiaryColor: "#e1e201", tertiaryTextColor: "#101101",
      tertiaryBorderColor: "#909101", lineColor: "#505101", textColor: "#101101", nodeBorder: "#101101", clusterBkg: "#e1e201",
      clusterBorder: "#909101", titleColor: "#101101", edgeLabelBackground: "#fafb01", actorBkg: "#fafb01", actorBorder: "#101101",
      actorTextColor: "#101101", actorLineColor: "#909101", signalColor: "#101101", signalTextColor: "#101101",
      labelBoxBkgColor: "#e1e201", labelBoxBorderColor: "#909101", labelTextColor: "#101101", loopTextColor: "#101101",
      noteBkgColor: "#e1e201", noteTextColor: "#101101", noteBorderColor: "#909101", activationBkgColor: "#e1e201",
      activationBorderColor: "#505101", sequenceNumberColor: "#fafb01" } });
  for (const [id, text] of jobs) {
    try { await post({ id, svg: (await mermaid.render("m" + id, text)).svg }); }
    catch (e) { await post({ id, error: String(e) }); }
  }
  await post({ done: true });
} catch (e) { await post({ done: true, error: String(e && e.stack || e) }); }
</script>"""


def themed(svg):
    for stand_in, variable in COLOURS.items():
        r, g, b = (int(stand_in[i:i + 2], 16) for i in (1, 3, 5))
        svg = re.sub(rf"{stand_in}|rgb\({r}, ?{g}, ?{b}\)", variable, svg, flags=re.I)
    svg = re.sub(r"<!--.*?-->", "", svg, flags=re.S)
    # The site sets @import, keyframes and the font itself.
    return re.sub(r"@import[^;]+;", "", svg)


def render(jobs):
    folder, results, done = mermaid_dir(), {}, threading.Event()
    chunks = sorted((p.name for p in folder.glob("chunk-*.js") if "mermaid" in p.read_text("utf8", "ignore")),
                    key=lambda n: (folder / n).stat().st_size)
    page = PAGE.replace("JOBS", json.dumps(list(jobs.items()))).replace("CHUNKS", json.dumps(chunks))

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, body, kind):
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/":
                self.reply(page.encode(), "text/html; charset=utf-8")
            elif self.path == "/font.woff2":
                self.reply((HERE / "theme/fonts/inter-latin.woff2").read_bytes(), "font/woff2")
            elif self.path.startswith("/m/") and (folder / Path(self.path).name).is_file():
                self.reply((folder / Path(self.path).name).read_bytes(), "text/javascript")
            else:
                self.send_error(404)

        def do_POST(self):
            found = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self.reply(b"", "text/plain")
            if found.get("error"):
                print("  error:", found.get("id", "page"), found["error"][:300])
            elif "svg" in found:
                results[found["id"]] = found["svg"]
            if found.get("done"):
                done.set()

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        edge = subprocess.Popen([str(EDGE), "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={profile}",
                                 f"http://127.0.0.1:{server.server_port}/"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        finished = done.wait(60)
        edge.terminate()
        edge.wait(10)
    server.shutdown()
    if not finished:
        print("  Edge did not finish within 60 s")
    return results


def main():
    args = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    args.add_argument("--all", action="store_true", help="draw every diagram again")
    args = args.parse_args()
    sys.path.insert(0, str(HERE))
    from build import page_sources
    wanted = {key(b): b for p in page_sources() for b in blocks((ROOT / p).read_text("utf8"))}
    OUT.mkdir(exist_ok=True)
    jobs = {k: b for k, b in wanted.items() if args.all or not (OUT / f"{k}.svg").exists()}
    drawn = render(jobs) if jobs else {}
    for k, svg in drawn.items():
        (OUT / f"{k}.svg").write_text(themed(svg) + "\n", "utf8", newline="\n")
    for old in OUT.glob("*.svg"):
        if old.stem not in wanted:
            old.unlink()
    print(f"{len(wanted)} diagrams, {len(drawn)} drawn now, {len(jobs) - len(drawn)} failed")
    sys.exit(len(jobs) != len(drawn))


if __name__ == "__main__":
    main()
