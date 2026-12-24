"""Record XYZ while exercising the second USB COM port on Windows."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
from threading import Event

import serial

from capture_xyz import CaptureError, record


ANSI = re.compile(rb"\x1b\[[0-9;]*m")
# The prompt as sent. The shell sends plain text unless "color on" was given.
PROMPT = b"iis3dwb> "


def read_reply(connection):
    """Read up to the shell prompt and return the reply without colours or the prompt."""
    answer = connection.read_until(PROMPT)
    if not answer.endswith(PROMPT):
        raise CaptureError(f"Shell prompt timed out: {answer!r}")
    text = ANSI.sub(b"", answer[: -len(PROMPT)]).decode("ascii")
    return text.replace("\r\n", "\n").strip()


def exchange(connection, command):
    connection.write((command + "\r\n").encode("ascii"))
    reply = read_reply(connection)
    # The shell echoes the typed line before its reply. Older firmware does not.
    echoed, _, rest = reply.partition("\n")
    return rest.strip() if echoed.strip() == command else reply


def open_terminal(port):
    connection = serial.Serial(port, baudrate=115200, timeout=1, write_timeout=1)
    read_reply(connection)  # Greeting sent when the port opens.
    return connection


def exercise_shell(port, finished):
    checks = 0
    reopened = False
    connection = open_terminal(port)
    try:
        if "status" not in exchange(connection, "help"):
            raise CaptureError("Shell help did not list status")
        if exchange(connection, "mode") != "mode raw":
            raise CaptureError("Unexpected initial shell mode")
        if not exchange(connection, "unknown").startswith("error unknown command"):
            raise CaptureError("The shell did not reject an unknown command")

        while not finished.is_set():
            status = exchange(connection, "status")
            recording = re.search(r"^\s*State\s+recording$", status, re.M)
            if "id 0x7B" not in status and not re.search(
                r"^\s*State\s+initialising$", status, re.M
            ):
                raise CaptureError(f"Unexpected sensor status: {status}")
            if recording and re.search(r"^\s*Samples\s+[1-9]\d*$", status, re.M):
                sample = exchange(connection, "sample")
                if not re.fullmatch(
                    r"x +[+-]\d+\.\d{3} mg +y +[+-]\d+\.\d{3} mg +z +[+-]\d+\.\d{3} mg", sample
                ):
                    raise CaptureError(f"Unexpected sample response: {sample}")
                checks += 1
                if checks == 3:
                    connection.close()
                    finished.wait(0.5)
                    connection = open_terminal(port)
                    reopened = bool(
                        re.search(r"^\s*State\s+recording$", exchange(connection, "status"), re.M)
                    )
                    if not reopened:
                        raise CaptureError("Capture was not active after reopening the shell")
                    spectrum = exchange(connection, "spectrum")
                    if not re.search(r"^\s*Interval\s+\d+ s", spectrum, re.M):
                        raise CaptureError(f"Unexpected spectrum response: {spectrum}")
                    events = exchange(connection, "events")
                    if not re.search(r"^\s*Phase\s+(off|learning|armed|event)$", events, re.M):
                        raise CaptureError(f"Unexpected events response: {events}")
                    baseline = exchange(connection, "baseline")
                    # With impact rule B on, a second table with the same channels follows.
                    tables = re.split(r"^\s*Rule B\s.*$", baseline, flags=re.M)
                    if any(len(re.findall(r"^\s*[xyz] (rms|peak|kurt)\s", table, re.M)) != 9
                           for table in tables):
                        raise CaptureError(f"Unexpected baseline response: {baseline}")
            finished.wait(0.25)
    finally:
        connection.close()
    if not reopened:
        raise CaptureError("The shell was not reopened during the recording")
    return {"shell_checks_during_capture": checks, "shell_reopened_during_capture": reopened}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data_port")
    parser.add_argument("shell_port")
    parser.add_argument("output", type=Path)
    parser.add_argument("--seconds", type=int, default=300)
    args = parser.parse_args()
    if args.data_port.upper() == args.shell_port.upper() or args.seconds < 3:
        parser.error("Use two distinct COM ports and a duration of at least three seconds")
    finished = Event()
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            shell = pool.submit(exercise_shell, args.shell_port, finished)
            try:
                result = record(args.data_port, args.output, args.seconds)
            finally:
                finished.set()
            result.update(shell.result())
    except (CaptureError, OSError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
