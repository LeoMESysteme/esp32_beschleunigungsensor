"""Measure how a full-rate TCP stream survives pauses, on its own or with pauses made here.

    python scripts/check_tcp.py --shell COM15 --seconds 60 --pauses 1,3
    python scripts/check_tcp.py --shell COM15 --seconds 3600 --log tcp-1h.jsonl

The tool switches the node to `mode raw` and `output tcp`, connects, and checks every frame as
capture_xyz.py does, without storing the samples. When a capture ends early it connects again and
counts it. The exit code is 0 only if nothing was lost. With --pauses it stops reading for the given times, 10 s apart: the receive window of
the PC is kept small, so the pause reaches the node almost at once. At the end the former mode
and output are restored. Addresses and names of the network are never printed or stored.
"""

import argparse
import json
from pathlib import Path
import re
import socket
import sys
import time

import serial

from capture_xyz import (FULL_PROFILE, SHELL_PROMPT, CaptureError, Session, connect_tcp,
                         restore_usb_output, shell_exchange)

PORT = 5001
RECEIVE_BUFFER = 32768
PAUSE_EVERY_S = 10
MAX_BEHIND_S = 1.5  # start of a capture 0.4 s, frames on the way


def masked(text):
    """Without the address and the name of the node."""
    text = re.sub(r"\d+\.\d+\.\d+\.\d+", "<address>", str(text))
    return re.sub(r"iis3dwb-[0-9a-f]{6}", "iis3dwb-xxxxxx", text)


def node_address(terminal):
    match = re.search(r"\((\d+\.\d+\.\d+\.\d+)\)", shell_exchange(terminal, "wifi status"))
    if not match:
        raise CaptureError("The node has no address: check wifi status")
    return match[1], PORT


def link_figures(terminal):
    """The figures of `wifi status` without name and address. Older firmware has no counters."""
    text = shell_exchange(terminal, "wifi status")
    figures = {}
    for key, pattern in (("rssi_dbm", r"RSSI (-?\d+)"), ("links_lost", r"(\d+) links lost"),
                         ("failed_tries", r"(\d+) failed tries"),
                         ("beacon_timeouts", r"(\d+) beacon timeouts"),
                         ("loss_reason", r"lost \(reason (\d+)"),
                         ("try_reason", r"tries \(reason (\d+)"), ("clients", r"(\d+) clients"),
                         ("send_timeouts", r"(\d+) send timeouts"),
                         ("longest_wait_ms", r"longest wait (\d+)")):
        match = re.search(pattern, text)
        figures[key] = int(match[1]) if match else None
    return figures


def ring_figures(terminal):
    text = shell_exchange(terminal, "status")
    match = re.search(r"(\d+)/(\d+) blocks, peak (\d+)", text)
    dropped = re.search(r"dropped (\d+)", text)
    overruns = re.search(r"fifo (\d+), spi (\d+), tag (\d+)", text)
    fifo = re.search(r"peak (\d+)/512 entries, longest block ([\d.]+) ms", text)
    return {"fifo_peak": int(fifo[1]) if fifo else None,
            "longest_block_ms": float(fifo[2]) if fifo else None,
            "ring_blocks": int(match[2]), "ring_peak": int(match[3]),
            "dropped_blocks": int(dropped[1]), "fifo_spi_tag": [int(v) for v in overruns.groups()]}


def one_capture(address, until, pauses, begin):
    """Receive one capture until it ends or the time is up. Returns its report."""
    session = Session(expected_profile=FULL_PROFILE)
    result = {"start_s": round(time.monotonic() - begin, 1), "pauses_s": [], "ended_by": "client"}
    longest = 0.0
    with connect_tcp(address) as connection:
        connection.settimeout(0.5)
        if pauses:
            connection.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, RECEIVE_BUFFER)
        started = last = time.monotonic()
        next_pause = started + PAUSE_EVERY_S / 2
        while (now := time.monotonic()) < until:
            if pauses and now >= next_pause:
                pause = pauses.pop(0)
                time.sleep(pause)
                result["pauses_s"].append(pause)
                last = time.monotonic()
                next_pause = last + PAUSE_EVERY_S
            try:
                chunk = connection.recv(65536)
            except socket.timeout:
                if time.monotonic() - last > 10:
                    result["ended_by"] = "no data for 10 s"
                    break
                continue
            except OSError as error:
                result["ended_by"] = type(error).__name__
                break
            now = time.monotonic()
            longest, last = max(longest, now - last), now
            if not chunk:
                result["ended_by"] = "node closed the connection"
                break
            session.feed(chunk)
            if session.trailer is not None:
                result["ended_by"] = "final STATUS"
                break
        result["received_s"] = round(time.monotonic() - started, 1)
    result.update(samples=session.samples, signal_s=round(session.span_s(), 2),
                  longest_gap_ms=round(longest * 1000), diagnostic=session.diagnostic)
    return result


def problems(captures, before, after, pauses_left):
    """Everything that speaks against a complete stream, empty if there is nothing."""
    found = []
    if not captures:
        found.append("no capture")
    elif not any(capture.get("samples") for capture in captures):
        found.append("no samples arrived")
    for number, capture in enumerate(captures, 1):
        if capture["ended_by"] != "client":
            found.append(f"capture {number} ended early: {capture['ended_by']}")
        elif capture["received_s"] - capture["signal_s"] > MAX_BEHIND_S:
            found.append(f"capture {number}: signal of {capture['signal_s']} s in "
                         f"{capture['received_s']} s, the rest did not arrive")
        ring = capture["ring"]
        if ring["dropped_blocks"] or any(ring["fifo_spi_tag"]):
            found.append(f"capture {number}: the node counted errors: {ring}")
    if after["send_timeouts"] != before["send_timeouts"]:
        found.append("send timeouts on the node")
    if pauses_left:
        found.append(f"pauses not made, --seconds is too short: {pauses_left}")
    return found


def run(shell, seconds, pauses, log):
    begin = time.monotonic()
    captures = []
    with serial.Serial(shell, baudrate=115200, timeout=1, write_timeout=1) as terminal:
        terminal.read_until(SHELL_PROMPT)
        mode = shell_exchange(terminal, "mode")
        output = shell_exchange(terminal, "output")
        address = node_address(terminal)
        before = link_figures(terminal)
        try:
            for command in ("mode raw", "output tcp"):
                reply = shell_exchange(terminal, command)
                if reply != f"ok {command}":
                    raise CaptureError(f"Shell refused {command}: {reply}")
            until = time.monotonic() + seconds
            while time.monotonic() < until:
                try:
                    capture = one_capture(address, until, pauses, begin)
                except CaptureError as error:
                    capture = {"start_s": round(time.monotonic() - begin, 1),
                               "ended_by": masked(error)}
                    time.sleep(1)
                capture.update(link=link_figures(terminal), ring=ring_figures(terminal))
                captures.append(capture)
                if log:
                    with log.open("a", encoding="utf-8") as file:
                        file.write(json.dumps(capture) + "\n")
        finally:
            # First USB: the node refuses a change while the TCP capture still stops.
            try:
                restore_usb_output(terminal)
            finally:
                for command in (mode, output):
                    reply = shell_exchange(terminal, command)
                    if reply != f"ok {command}":
                        print(f"Warning: {command} not restored: {masked(reply)}", file=sys.stderr)
        after = link_figures(terminal)
    found = problems(captures, before, after, pauses)
    return {"passed": not found, "problems": found[:10], "seconds": seconds,
            "captures": len(captures),
            "aborted": sum(capture["ended_by"] != "client" for capture in captures),
            "samples": sum(capture.get("samples", 0) for capture in captures),
            "link_before": before, "link_after": after, "last_captures": captures[-5:]}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--shell", required=True, metavar="COMxx")
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--pauses", default="", help="seconds without reading, for example 1,3")
    parser.add_argument("--log", type=Path, help="append one JSON line per capture")
    args = parser.parse_args()
    pauses = [float(value) for value in args.pauses.split(",") if value]
    result = run(args.shell, args.seconds, pauses, args.log)
    print(json.dumps(result, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (CaptureError, OSError) as problem:
        sys.exit(f"check_tcp: {masked(problem)}")
