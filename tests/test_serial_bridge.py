"""The serial bridge with a fake port: what the browser sends arrives, and only for its own page."""

import http.client
from pathlib import Path
import queue
import sys
import threading
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

try:
    import serial_bridge
except ModuleNotFoundError:  # no pyserial
    serial_bridge = None


class FakeSerial:
    def __init__(self):
        self.dtr = self.rts = None
        self.is_open, self.events, self.incoming, self.rest = False, [], queue.Queue(), b""
        self.reading = False

    def __setattr__(self, name, value):
        super().__setattr__(name, value)
        if name == "dtr" and "events" in self.__dict__:
            self.events.append(("dtr", value))

    @property
    def in_waiting(self):
        return len(self.rest)

    def open(self):
        self.is_open = True
        self.events.append("open")

    def close(self):
        assert not self.reading, "closed during a read"
        self.is_open = False

    def write(self, data):
        self.events.append(data)

    def read(self, size):
        if not self.is_open:
            raise OSError("closed")
        if not self.rest:
            self.reading = True
            try:
                item = self.incoming.get(timeout=0.05)
            except queue.Empty:
                return b""
            finally:
                self.reading = False
            if item is None:
                raise OSError("unplugged")
            self.rest = item
        part, self.rest = self.rest[:size], self.rest[size:]
        return part


@unittest.skipIf(serial_bridge is None, "pyserial is not installed")
class SerialBridgeTest(unittest.TestCase):
    def setUp(self):
        self.fake = FakeSerial()
        self.wire = serial_bridge.Wire("FAKE", lambda: self.fake)
        self.server = serial_bridge.Server(("127.0.0.1", 0),
                                           serial_bridge.handler({"data": self.wire}))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.wire.close)

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        self.addCleanup(connection.close)
        if headers is None:
            headers = {"X-Serial-Bridge": "1"} if method == "POST" else {}
        connection.request(method, path, body, headers)
        return connection.getresponse()

    def test_dtr_rises_only_after_opening(self):
        self.assertEqual(self.request("POST", "/bridge/data/open").status, 200)
        self.assertEqual(self.fake.events, [("dtr", False), "open", ("dtr", True)])

    def test_bytes_pass_in_both_directions(self):
        self.request("POST", "/bridge/data/open")
        everything = bytes(range(256))
        self.assertEqual(self.request("POST", "/bridge/data/write", everything).status, 200)
        self.assertEqual(self.fake.events[-1], everything)
        self.assertEqual(self.request("POST", "/bridge/data/read").read(), b"")  # a quiet line
        self.fake.incoming.put(everything)
        self.assertEqual(self.request("POST", "/bridge/data/read").read(), everything)

    def test_a_lost_or_closed_port_is_an_error_not_silence(self):
        self.request("POST", "/bridge/data/open")
        self.fake.incoming.put(None)
        self.assertEqual(self.request("POST", "/bridge/data/read").status, 409)
        self.wire.close()
        self.assertFalse(self.fake.is_open)
        self.request("POST", "/bridge/data/close")
        self.assertEqual(self.request("POST", "/bridge/data/read").status, 409)

    def test_a_page_that_pauses_loses_nothing(self):
        self.request("POST", "/bridge/data/open")
        parts = [bytes([n]) * 4096 for n in range(64)]
        for part in parts:
            self.fake.incoming.put(part)
        deadline = time.monotonic() + 5
        while len(self.wire.inbox) < 64 * 4096 and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(self.request("POST", "/bridge/data/read").read(), b"".join(parts))

    def test_bytes_before_a_loss_still_arrive(self):
        self.request("POST", "/bridge/data/open")
        self.fake.incoming.put(b"last words")
        self.fake.incoming.put(None)
        deadline = time.monotonic() + 5
        while self.wire.port and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(self.request("POST", "/bridge/data/read").read(), b"last words")
        self.assertEqual(self.request("POST", "/bridge/data/read").status, 409)

    def test_loading_a_page_frees_the_ports(self):
        self.request("POST", "/bridge/data/open")
        self.request("GET", "/xyz-live.html").read()
        self.assertFalse(self.fake.is_open)
        self.assertEqual(self.request("POST", "/bridge/data/open").status, 200)

    def test_a_port_is_never_closed_during_a_read(self):
        for _ in range(20):
            self.assertEqual(self.request("POST", "/bridge/data/open").status, 200)
            self.assertEqual(self.request("POST", "/bridge/data/close").status, 200)
            self.assertFalse(self.fake.is_open)

    def test_errors_of_the_port_reach_the_page(self):
        self.assertEqual(self.request("POST", "/bridge/data/write", b"x").status, 409)
        self.request("POST", "/bridge/data/open")
        self.assertEqual(self.request("POST", "/bridge/data/open").status, 409)

    def test_other_pages_and_other_ports_are_refused(self):
        self.assertEqual(self.request("POST", "/bridge/data/open", headers={}).status, 403)
        foreign = {"X-Serial-Bridge": "1", "Host": "example.test"}
        self.assertEqual(self.request("POST", "/bridge/data/open", headers=foreign).status, 403)
        self.assertEqual(self.request("GET", "/xyz-live.html", headers={"Host": "example.test"}).status, 403)
        self.assertEqual(self.request("POST", "/bridge/COM6/open").status, 404)
        self.assertEqual(self.request("OPTIONS", "/bridge/data/open").status, 501)
        self.assertFalse(self.fake.is_open)

    def test_another_page_cannot_free_the_ports(self):
        self.request("POST", "/bridge/data/open")
        for site in ("cross-site", "same-site"):
            reply = self.request("GET", "/xyz-live.html", headers={"Sec-Fetch-Site": site})
            self.assertEqual(reply.status, 403)
        self.assertTrue(self.fake.is_open)
        for site in ("none", "same-origin"):
            reply = self.request("GET", "/xyz-live.html", headers={"Sec-Fetch-Site": site})
            self.assertEqual(reply.status, 200)
            reply.read()

    def test_a_page_is_the_original_with_one_script(self):
        for name in ("xyz-live.html", "xyz-setup.html"):
            page = self.request("GET", f"/{name}").read()
            original = (ROOT / "tools" / name).read_bytes()
            self.assertEqual(page.replace(b"\n" + serial_bridge.SHIM.encode(), b"", 1), original)
        for path in ("/../README.md", "/%2e%2e/scripts/events.py", "/%5C%5Cserver%5Cshare%5Cx.html",
                     "/C:/x.html", "/research/x.html", "/"):
            self.assertEqual(self.request("GET", path).status, 404, path)


if __name__ == "__main__":
    unittest.main()
