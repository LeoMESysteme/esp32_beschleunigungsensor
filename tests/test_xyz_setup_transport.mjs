// node --test tests/test_xyz_setup_transport.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { crc32, SimulatedTransport, UsbTransport } from "../tools/xyz-setup-transport.js";
import { EXAMPLES, FakePort, firmware, MONITORING, NO_SENSOR } from "./xyz_setup_fake_port.mjs";

const usb = async (port, options) => UsbTransport.open(port, { timeoutMs: 150, ...options });
const code = (expected) => (e) => { assert.equal(e.code, expected, e.message); return true; };

for (const [name, node] of Object.entries({ MONITORING, NO_SENSOR })) {
  test(`USB and the simulator give the same replies (${name})`, async () => {
    const port = new FakePort({ answer: firmware(node) });
    const device = await usb(port), simulator = new SimulatedTransport(node, { delayMs: 0 });
    const deviceId = node.describe.deviceId;
    for (const message of [
      { op: "describe" }, { op: "read", deviceId }, { op: "status", deviceId }, { op: "status", requestId: "own.id-1" },
    ]) assert.deepEqual(await device.request(message), await simulator.request(message));
    await device.close();
    await simulator.close();
  });
}

test("both adapters give the refusals of the protocol examples", async () => {
  const device = await usb(new FakePort({ answer: firmware() }));
  const simulator = new SimulatedTransport(MONITORING, { delayMs: 0 });
  for (const name of ["wrong-device", "unknown-operation"]) {
    const { request, reply } = EXAMPLES[name];
    assert.deepEqual(await device.request(request), reply, name);
    assert.deepEqual(await simulator.request(request), reply, name);
  }
  // The simulated node has no data port: only the USB adapter reaches a preview.
  for (const name of ["preview-busy", "preview-stop-not-owner"]) {
    const { request, reply } = EXAMPLES[name];
    assert.deepEqual(await device.request(request), reply, name);
  }
  await device.close();
});

test("opening the shell sends nothing", async () => {
  const port = new FakePort({ answer: firmware() });
  await (await usb(port)).close();
  assert.deepEqual(port.lines, []);
  assert.equal(port.closes, 1);
});

test("requests run one after the other and replies find their request", async () => {
  for (const chunk of [1, 7, 64, 9000]) {
    const port = new FakePort({ answer: firmware(), chunk });
    const device = await usb(port);
    const replies = await Promise.all(["describe", "read", "status"].map((op) => device.request({ op })));
    assert.deepEqual(replies.map((r) => [r.op, r.requestId]), [["describe", "q1"], ["read", "q2"], ["status", "q3"]]);
    assert.equal(port.lines.length, 3);
    await device.close();
  }
});

test("the data port is closed before it starts a recording", async () => {
  const port = new FakePort({ role: "data" });
  await assert.rejects(usb(port), code("wrongPort"));
  await new Promise((resolve) => setTimeout(resolve, 400));
  assert.equal(port.recordings, 0);
  assert.equal(port.closes, 1);
  assert.deepEqual(port.lines, []);
});

test("a data port that is already sending is refused", async () => {
  const port = new FakePort({ greeting: "" });
  port.send = function () { this.out?.enqueue(new Uint8Array([0xaa, 0xe1, 1, 0])); };
  await assert.rejects(usb(port), code("wrongPort"));
  assert.equal(port.closes, 1);
});

test("another device with text but without the prompt is refused", async () => {
  await assert.rejects(usb(new FakePort({ greeting: "boot ok\r\n> " }), { greetingMs: 80 }), code("wrongPort"));
});

test("a busy port is reported", async () => {
  await assert.rejects(usb(new FakePort({ busy: true })), code("portBusy"));
});

test("old firmware is recognised", async () => {
  const device = await usb(new FakePort());
  await assert.rejects(device.request({ op: "describe" }), code("unsupportedFirmware"));
  await device.close();
});

test("another protocol version is refused", async () => {
  const device = await usb(new FakePort({ answer: (line) => `${JSON.stringify({ ...JSON.parse(line.slice(6)), protocol: 2, ok: true })}\r\n` }));
  await assert.rejects(device.request({ op: "describe" }), code("unsupportedProtocol"));
  await device.close();
});

test("a damaged reply fails only its own request", async () => {
  let first = true;
  const good = firmware();
  const device = await usb(new FakePort({ answer: (line) => { const r = good(line), bad = first; first = false; return bad ? `${r.slice(0, 90)}\r\n` : r; } }));
  await assert.rejects(device.request({ op: "read" }), code("badReply"));
  assert.equal((await device.request({ op: "read" })).ok, true);
  await device.close();
});

test("a late reply is not taken for the next one", async () => {
  const good = firmware();
  let late = null;
  const port = new FakePort({
    answer(line) {
      if (late === null) { late = good(line); return null; }
      return `${good(line)}`;
    },
  });
  const device = await usb(port);
  await assert.rejects(device.request({ op: "read" }), code("timeout"));
  const next = device.request({ op: "status" });
  port.send(`${late}iis3dwb> `);
  const reply = await next;
  assert.deepEqual([reply.op, reply.requestId], ["status", "q2"]);
  await device.close();
});

test("closing fails the running and the waiting requests", async () => {
  const port = new FakePort({ answer: () => null });
  const device = await usb(port, { timeoutMs: 5000 });
  let lost = 0;
  device.onLost = () => lost++;
  const jobs = [device.request({ op: "read" }), device.request({ op: "status" })];
  const results = Promise.all(jobs.map((job) => assert.rejects(job, code("closed"))));
  await new Promise((resolve) => setTimeout(resolve, 5));
  await device.close();
  await results;
  await assert.rejects(device.request({ op: "read" }), code("closed"));
  assert.equal(port.lines.length, 1);
  assert.equal(lost, 0);
});

test("a pulled cable ends the session once", async () => {
  const port = new FakePort({ answer: () => null });
  const device = await usb(port, { timeoutMs: 5000 });
  const lost = [];
  device.onLost = (e) => lost.push(e.code);
  const job = assert.rejects(device.request({ op: "read" }), code("lost"));
  await new Promise((resolve) => setTimeout(resolve, 5));
  port.unplug();
  await job;
  await device.close();
  assert.deepEqual(lost, ["lost"]);
});

test("a request longer than a shell line goes in one frame", async () => {
  const seen = [];
  const port = new FakePort({ answer: (line) => { seen.push(line); return firmware()(line); } });
  const device = await usb(port);
  const deviceId = MONITORING.describe.deviceId;
  const message = { op: "read", requestId: "long.1", deviceId, note: "µ".repeat(60) };
  assert.equal((await device.request(message)).requestId, "long.1");
  assert.deepEqual(port.lines.map((line) => line.replace(/ [0-9a-f]{8}$/, " crc")), [`setup frame ${port.frames[0].length} crc`]);
  assert.deepEqual(JSON.parse(port.frames[0]), message);
  // The shell is a normal terminal again, and the longest line is still a line.
  await device.request({ op: "status", deviceId });
  assert.equal(port.lines.at(-1), `setup {"op":"status","requestId":"q1","deviceId":"${deviceId}"}`);
  await device.close();
});

test("the frame checksum is the one of zlib", () => {
  assert.equal(crc32("123456789"), "cbf43926");
  assert.equal(crc32(""), "00000000");
});

test("a frame that arrived damaged fails its own request at once", async () => {
  const damaged = '{"protocol":1,"requestId":null,"op":null,"ok":false,"error":"badChecksum"}\r\n';
  const device = await usb(new FakePort({ answer: () => damaged }));
  assert.equal((await device.request({ op: "apply", note: "x".repeat(300) })).error, "badChecksum");
  await device.close();
});

test("a request can wait longer than the others", async () => {
  const port = new FakePort({ answer: () => null });
  const device = await usb(port, { timeoutMs: 40 });
  const start = performance.now();
  await assert.rejects(device.request({ op: "apply" }, { timeoutMs: 160 }), code("timeout"));
  assert.ok(performance.now() - start >= 150);
  await device.close();
});

test("a request that does not fit a frame is not sent", async () => {
  const port = new FakePort({ answer: firmware() });
  const device = await usb(port);
  await assert.rejects(device.request({ op: "validate", changes: { note: "x".repeat(2048) } }), code("tooLong"));
  await device.request({ op: "read", note: "µ\r" });
  assert.deepEqual(port.lines, ['setup {"op":"read","requestId":"q2","note":"\\u00b5\\r"}']);
  await device.close();
});

test("USB claims the reserved preview after opening the selected data port", async () => {
  const starts = [];
  const node = {
    ...MONITORING,
    "preview.start": EXAMPLES["preview-start"].reply,
    "preview.stop": EXAMPLES["preview-stop"].reply,
  };
  const control = firmware(node);
  const shellPort = new FakePort({ answer: (line) => {
    const message = JSON.parse(line.slice(6));
    starts.push(message);
    return control(line);
  } });
  const transport = await UsbTransport.open(shellPort);
  const writes = [], received = [];
  const expected = new Uint8Array([0xaa, 0xe0, 0x00, 0x34]);
  let output;
  const data = {
    async open() {
      assert.equal(starts.at(-1).op, "preview.start");
      this.readable = new ReadableStream({ start(controller) { output = controller; } });
      this.writable = new WritableStream({ write(bytes) {
        writes.push(new TextDecoder().decode(bytes));
        output.enqueue(expected);
      } });
    },
    async setSignals(options) { assert.equal(options.dataTerminalReady, true); },
    async close() {
      assert.equal(this.readable.locked || this.writable.locked, false);
      this.closed = true;
    },
  };
  transport.onFrame = (bytes) => received.push(bytes);
  try {
    await transport.startPreview({ deviceId: node.describe.deviceId, profile: "monitoring" },
      () => {
        assert.equal(starts.length, 0);
        return data;
      });
    assert.deepEqual(writes, ["PREVIEW 5f3e9a01\n"]);
    assert.deepEqual(received, [expected]);
    await transport.stopPreview();
    assert.equal(starts.at(-1).op, "preview.stop");
    assert.equal(starts.at(-1).previewId, starts[0].requestId);
    assert.equal(data.closed, true);
  } finally {
    await transport.close();
  }
});

test("a missing or malformed claim cancels the reservation before opening the data port", async () => {
  const requests = [];
  const node = {
    ...MONITORING,
    "preview.start": { ...EXAMPLES["preview-start"].reply, preview: { token: "bad-token" } },
    "preview.stop": EXAMPLES["preview-stop"].reply,
  };
  const control = firmware(node);
  const port = new FakePort({ answer: (line) => {
    requests.push(JSON.parse(line.slice(6)));
    return control(line);
  } });
  const transport = await UsbTransport.open(port);
  try {
    const data = { async open() { assert.fail("Malformed token opened the data port"); } };
    await assert.rejects(transport.startPreview({ profile: "monitoring" }, () => data),
      { code: "badPreview" });
    assert.deepEqual(requests.map(({ op }) => op), ["preview.start", "preview.stop"]);
    assert.equal(requests[1].previewId, requests[0].requestId);
  } finally {
    await transport.close();
  }
});

test("the simulated preview emits data and leaves an autonomous acquisition running", async () => {
  const frame = new Uint8Array([0xaa, 0xe0, 0x00, 0x34]);
  const transport = new SimulatedTransport(MONITORING, { delayMs: 0, previewFrames: () => frame });
  const got = [];
  transport.onFrame = (bytes) => got.push(bytes);
  const initial = await transport.request({ op: "status" });
  const reply = await transport.startPreview({ profile: "monitoring" });
  assert.equal(reply.ok, true);
  assert.equal(reply.preview.capture, "shared");
  assert.deepEqual(got, [frame]);
  await transport.stopPreview();
  const refused = await transport.startPreview({ profile: "full" });
  assert.equal(refused.error, "busy");
  assert.equal(refused.profile, "monitoring");
  assert.deepEqual((await transport.request({ op: "status" })).acquisition, initial.acquisition);
  await transport.close();
});

test("a claim write that never settles releases the data port and reservation", { timeout: 5000 }, async (t) => {
  const requests = [];
  const node = {
    ...MONITORING,
    "preview.start": EXAMPLES["preview-start"].reply,
    "preview.stop": EXAMPLES["preview-stop"].reply,
  };
  const control = firmware(node);
  const transport = await usb(new FakePort({ answer: (line) => {
    requests.push(JSON.parse(line.slice(6)));
    return control(line);
  } }));
  t.after(() => transport.close());
  const data = {
    async open() {
      this.readable = new ReadableStream();
      this.writable = new WritableStream({ write: () => new Promise(() => {}) });
    },
    async setSignals() {},
    async close() {
      assert.equal(this.readable.locked || this.writable.locked, false);
      this.closed = true;
    },
  };
  await assert.rejects(transport.startPreview({ profile: "monitoring" }, () => data),
    { code: "previewTimeout" });
  assert.equal(data.closed, true);
  assert.deepEqual(requests.map(({ op }) => op), ["preview.start", "preview.stop"]);
});

test("a stop during the claim makes the start fail instead of reporting a live preview", { timeout: 5000 }, async (t) => {
  const requests = [];
  const node = {
    ...MONITORING,
    "preview.start": EXAMPLES["preview-start"].reply,
    "preview.stop": EXAMPLES["preview-stop"].reply,
  };
  const control = firmware(node);
  const transport = await usb(new FakePort({ answer: (line) => {
    requests.push(JSON.parse(line.slice(6)));
    return control(line);
  } }));
  t.after(() => transport.close());
  let stopping;
  const data = {
    async open() {
      this.readable = new ReadableStream();
      this.writable = new WritableStream({ write: () => { stopping = transport.stopPreview(); } });
    },
    async setSignals() {},
    async close() { this.closed = true; },
  };
  await assert.rejects(transport.startPreview({ profile: "monitoring" }, () => data), { code: "closed" });
  await stopping;
  assert.equal(data.closed, true);
  assert.equal(transport.preview, null);
  assert.deepEqual(requests.map(({ op }) => op), ["preview.start", "preview.stop"]);
});
