"""Run the web pages against a real node in a browser without its port chooser.

    python scripts/serial_bridge.py --data COM14 --shell COM15

`navigator.serial.requestPort()` needs a person who picks the port, so an automated check cannot
pass it. This server delivers the pages of tools/ unchanged except for one script before all
others: it replaces `navigator.serial` by the two named ports of this PC. Everything above that
interface, i.e. the whole page, runs as usual. The port chooser and the Web Serial of the browser
are NOT tested this way.

The test names the port of the next chooser in the page:

    __bridge.choose("shell", "data")   // one entry per requestPort(), an empty list cancels

It listens on 127.0.0.1 only, opens only the two named ports, and refuses requests from other
pages. Loading a page closes both ports, so a reload starts clean: use one page at a time. Stop the
bridge with Ctrl+C.
"""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
import threading
import time
from urllib.parse import unquote, urlsplit

import serial

TOOLS = Path(__file__).resolve().parents[1] / "tools"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".json": "application/json", ".svg": "image/svg+xml", ".css": "text/css"}
MAX_WRITE = 65536
READ_WAIT_S = 0.2
MAX_WAITING = 16 << 20  # about 80 s at full rate

SHIM = r"""<script>
(() => {
  const queue = [], log = [];
  const call = async (name, action, body) => {
    const reply = await fetch(`/bridge/${name}/${action}`,
      { method: "POST", headers: { "X-Serial-Bridge": "1" }, body });
    if (!reply.ok) throw new DOMException(await reply.text(), "NetworkError");
    return reply;
  };
  class Port extends EventTarget {
    constructor(name) { super(); this.name = name; this.isOpen = false; this.stream = null; }
    async open() {
      if (this.isOpen) throw new DOMException("The port is already open.", "InvalidStateError");
      await call(this.name, "open");
      this.isOpen = true;
      log.push(`${this.name} open`);
      const port = this;
      this.sink = new WritableStream({ write: (bytes) => call(port.name, "write", bytes) });
    }
    get writable() { return this.isOpen ? this.sink : null; }
    get readable() {
      if (!this.isOpen) return null;
      if (!this.stream) {
        const port = this;
        let cancelled = false;
        this.stream = new ReadableStream({
          async pull(controller) {
            try {
              for (;;) {
                const bytes = await (await call(port.name, "read")).arrayBuffer();
                if (cancelled) return;
                if (bytes.byteLength) { controller.enqueue(new Uint8Array(bytes)); return; }
              }
            } catch (e) {
              if (cancelled) return;
              port.lost();
              controller.error(e);
            }
          },
          cancel() { cancelled = true; port.stream = null; },
        });
      }
      return this.stream;
    }
    lost() {
      if (!this.isOpen) return;
      this.isOpen = false; this.stream = null;
      log.push(`${this.name} lost`);
      this.dispatchEvent(new Event("disconnect"));
      serial.lose(this);
    }
    async setSignals(signals) { await call(this.name, "signals", JSON.stringify(signals)); }
    async close() {
      if (this.isOpen && (this.stream?.locked || this.sink.locked)) {
        throw new TypeError("Cannot close a port with a locked stream.");
      }
      this.isOpen = false; this.stream = null;
      log.push(`${this.name} close`);
      await call(this.name, "close");
    }
    getInfo() { return { usbVendorId: 0x303a }; }
  }
  const ports = { data: new Port("data"), shell: new Port("shell") };
  class Serial extends EventTarget {
    async requestPort() {
      const name = queue.shift();
      if (!name) throw new DOMException("No port selected by the user.", "NotFoundError");
      return ports[name];
    }
    async getPorts() { return []; }
    lose(port) {
      const event = new Event("disconnect");
      Object.defineProperty(event, "target", { value: port });
      this.dispatchEvent(event);
    }
  }
  const serial = new Serial();
  Object.defineProperty(navigator, "serial", { value: serial, configurable: true });
  window.__bridge = { choose: (...names) => { queue.splice(0, queue.length, ...names); }, log };
})();
</script>
"""


class Wire:
    """One serial port of the PC. A thread reads it all the time.

    Windows keeps only 16 KB for a USB port, 80 ms at full rate, and drops what does not fit. A page
    that draws or waits longer than that must not lose data here.
    """

    def __init__(self, device, factory=serial.Serial):
        self.device, self.factory = device, factory
        self.port, self.inbox, self.reader = None, bytearray(), None
        self.lock = threading.Lock()  # opening and closing
        self.sending = threading.Lock()  # writing, and closing the handle
        self.arrived = threading.Condition()  # guards inbox and port

    def open(self):
        with self.lock:
            if self.port:
                raise OSError("The port is already open.")
            self.wait_for_reader()
            port = self.factory()
            port.port, port.baudrate, port.timeout = self.device, 115200, 0.02
            port.write_timeout = 2
            port.dtr = port.rts = False
            port.open()
            # DTR only after opening: pyserial empties its receive buffer while it opens.
            port.dtr = port.rts = True
            with self.arrived:
                self.inbox.clear()
                self.port = port
            self.reader = threading.Thread(target=self.collect, args=(port,), daemon=True)
            self.reader.start()

    def close(self):
        with self.lock:
            self.forget(self.port)
            self.wait_for_reader()

    def wait_for_reader(self):
        if self.reader:
            self.reader.join(5)
            self.reader = None

    def forget(self, port):
        with self.arrived:
            if self.port is port:
                self.port = None
            self.arrived.notify_all()

    def collect(self, port):
        """Reads until the port is closed or lost. Only this thread closes the handle: closing it
        during a read of another thread crashes pyserial on Windows."""
        try:
            while self.port is port:
                data = port.read(max(1, port.in_waiting))
                with self.arrived:
                    if self.port is not port:
                        break
                    self.inbox += data
                    if len(self.inbox) > MAX_WAITING:
                        break  # nobody reads: end as an error, never as a silent gap
                    if data:
                        self.arrived.notify_all()
        except OSError:  # unplugged
            pass
        finally:
            self.forget(port)
            with self.sending:
                port.close()

    def write(self, data):
        with self.sending:
            port = self.port
            if not port:
                raise OSError("The port is closed.")
            port.write(data)

    def signals(self, dtr=None):
        with self.sending:
            if dtr is not None and self.port:
                self.port.dtr = dtr

    def read(self):
        """What has arrived, or b"" after READ_WAIT_S. OSError when the port is closed or lost."""
        with self.arrived:
            if self.port and not self.inbox:
                self.arrived.wait(READ_WAIT_S)
            if not self.port and not self.inbox:  # what came before a loss is still delivered
                raise OSError("The port is closed.")
            data = bytes(self.inbox)
            self.inbox.clear()
            return data


def with_shim(page):
    head = page.index(b"<head>") + len(b"<head>")
    return page[:head] + b"\n" + SHIM.encode() + page[head:]


def handler(wires, tools=TOOLS):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        disable_nagle_algorithm = True

        def log_message(self, *_):
            pass

        def reply(self, code, body=b"", kind="text/plain; charset=utf-8"):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def local(self):
            """Not a foreign name that resolves to 127.0.0.1."""
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def foreign(self):
            """Loaded by another page, for example as a picture. The browser says so. Opening a
            page here frees the ports, which no other page may cause."""
            return self.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site")

        def do_GET(self):
            if not self.local() or self.foreign():
                self.reply(403)
                return
            # Compared with names from the folder: a path of the request never reaches the file
            # system, where Windows would follow the path of a network share.
            name = unquote(urlsplit(self.path).path).lstrip("/")
            path = next((p for p in tools.iterdir() if p.name == name and p.suffix in TYPES), None)
            if not path:
                self.reply(404)
                return
            body = path.read_bytes()
            if path.suffix == ".html":
                for wire in wires.values():
                    wire.close()
                body = with_shim(body)
            self.reply(200, body, TYPES[path.suffix])

        def do_POST(self):
            size = int(self.headers.get("Content-Length") or 0)
            if size > MAX_WRITE:
                self.close_connection = True
                self.reply(413)
                return
            body = self.rfile.read(size)
            # The header forces a preflight on other pages, and this server answers none.
            if not self.local() or self.headers.get("X-Serial-Bridge") != "1":
                self.reply(403)
                return
            _, _, name, action = (self.path.split("/") + [""] * 4)[:4]
            wire = wires.get(name)
            if not wire:
                self.reply(404)
                return
            try:
                if action == "read":
                    self.reply(200, wire.read(), "application/octet-stream")
                    return
                if action == "write":
                    wire.write(body)
                elif action == "signals":
                    wire.signals(b'"dataTerminalReady":true' in body
                                 if b"dataTerminalReady" in body else None)
                elif action in ("open", "close"):
                    getattr(wire, action)()
                else:
                    self.reply(404)
                    return
            except (OSError, serial.SerialException) as error:
                self.reply(409, str(error).encode())
                return
            self.reply(200)

    return Handler


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], ConnectionError):  # a page that closed is no error
            super().handle_error(request, client_address)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", required=True, help="data port, for example COM14")
    parser.add_argument("--shell", required=True, help="shell port, for example COM15")
    parser.add_argument("--port", type=int, default=8791, help="TCP port on 127.0.0.1")
    parser.add_argument("--seconds", type=float, default=0, help="stop after this time")
    options = parser.parse_args()
    wires = {"data": Wire(options.data), "shell": Wire(options.shell)}
    server = Server(("127.0.0.1", options.port), handler(wires))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"http://127.0.0.1:{options.port}/xyz-live.html", flush=True)
    print(f"http://127.0.0.1:{options.port}/xyz-setup.html", flush=True)
    end = time.monotonic() + options.seconds if options.seconds else float("inf")
    try:
        while time.monotonic() < end:
            time.sleep(0.2)
    except KeyboardInterrupt:
        pass
    finally:
        for wire in wires.values():
            wire.close()
        server.shutdown()


if __name__ == "__main__":
    main()
