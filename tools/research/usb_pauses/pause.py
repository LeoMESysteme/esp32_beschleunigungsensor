"""Counts bytes on both sides of USB while the program does not read for a while.

Needs a local test firmware with counters.patch (shell command usbcount), never a release:
    git apply tools/research/usb_pauses/counters.patch, build, flash, run, flash back.
    python pause.py <data port> <shell port> <FULL|MONITOR>,<pause s>,<read buffer, 0 = default>,<pauses> ...
Prints one JSON line per run. queues: bytes received before each pause, Windows error flags, bytes
queued at its end. breaks: where the byte stream stops being whole frames. Windows only.
runs.jsonl holds the runs of 2026-12-31 (docs/usb-schnittstellen.md, "When the program pauses").
In its last line, the run without a pause, queues is left empty.
"""
import ctypes
import json
from pathlib import Path
import re
import sys
import time

import serial
from serial import win32

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
from capture_xyz import SHELL_PROMPT, shell_exchange

def comm(port):
    flags, stat = ctypes.c_ulong(), win32.COMSTAT()
    win32.ClearCommError(port._port_handle, ctypes.byref(flags), ctypes.byref(stat))
    return flags.value, stat.cbInQue

def count(shell):
    t = shell_exchange(shell, "usbcount")
    n = [int(v) for v in re.findall(r"\d+", t)]
    return n[0], n[1:6], n[6]

def gaps(data):
    """Walks the frames; returns offsets where the stream is not a frame, and the missing length."""
    out, i = [], 0
    def frame(i):
        if i + 4 > len(data) or data[i] != 0xAA: return None
        n = int.from_bytes(data[i+2:i+4], "big")
        for end in (i + 4 + n + 3, ):
            if end <= len(data) and data[end-1] == 0x85: return end
        return None
    while i < len(data):
        e = frame(i)
        if e: i = e; continue
        if len(data) - i < 5000 and not out and frame(i) is None and i > len(data) - 200: break
        start = i; i += 1
        while i < len(data):
            e = frame(i)
            if e and (e == len(data) or frame(e)): break
            i += 1
        out.append((start, i - start))
    return out

def run(shell, command, pause, rx, cycles=1):
    before = count(shell)
    with serial.Serial(DATA, 115200, timeout=0.05, write_timeout=1) as p:
        if rx: p.set_buffer_size(rx_size=rx)
        p.write(command + b"\r\n")
        got, info = bytearray(), []
        for c in range(cycles):
            end = time.monotonic() + 2
            while time.monotonic() < end: got += p.read(65536)
            at = len(got); time.sleep(pause)
            info.append((at, *comm(p)))
        end = time.monotonic() + 2
        while time.monotonic() < end: got += p.read(65536)
        p.write(b"STOP\r\n"); quiet = time.monotonic()
        while time.monotonic() - quiet < 1:
            d = p.read(65536)
            if d: got += d; quiet = time.monotonic()
        after = count(shell)
    taken = after[0] - before[0]
    acked = max(a - b for a, b in zip(after[1], before[1]))
    r = dict(command=command.decode(), pause=pause, rx=rx, taken=taken, waiting=after[2], acked=acked,
             received=len(got), lost_node=taken - after[2] - acked, lost_host=acked - len(got),
             queues=info, breaks=gaps(got)[:12])
    print(json.dumps(r), flush=True); time.sleep(2)

DATA, SHELL = sys.argv[1:3]
with serial.Serial(SHELL, 115200, timeout=2, write_timeout=1) as shell:
    shell.read_until(SHELL_PROMPT)
    for spec in sys.argv[3:]:
        cmd, pause, rx, cycles = spec.split(",")
        run(shell, cmd.encode(), float(pause), int(rx), int(cycles))
