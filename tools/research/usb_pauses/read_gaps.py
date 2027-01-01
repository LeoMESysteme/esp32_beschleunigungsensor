"""Measures how long capture_xyz.py record leaves the USB data port unread at full rate.

    python read_gaps.py <data port> <seconds> <busy processes> <output .xyz>

Busy processes load the CPU with endless loops. Prints one JSON line. away: from the return of one
read to the start of the next. returns: between two returns of a read, so it also holds the time
in which Windows did not run the program. Both in ms, the first second is left out.
"""
import json
import multiprocessing
from pathlib import Path
import sys
import time

import serial

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
import capture_xyz


def burn():
    while True:
        pass


def summary(values):
    values = sorted(values)
    at = lambda share: round(values[min(len(values) - 1, int(len(values) * share))] * 1e3, 2)
    return {"reads": len(values), "median": at(0.5), "p99": at(0.99), "p99_99": at(0.9999),
            "max": at(1), "over_20_ms": sum(v > 0.02 for v in values),
            "over_50_ms": sum(v > 0.05 for v in values)}


class Timed(serial.Serial):
    calls = []

    def read(self, size=1):
        start = time.perf_counter()
        data = super().read(size)
        self.calls.append((start, time.perf_counter(), len(data)))
        return data


def main():
    port, seconds, busy, output = sys.argv[1], float(sys.argv[2]), int(sys.argv[3]), Path(sys.argv[4])
    load = [multiprocessing.Process(target=burn, daemon=True) for _ in range(busy)]
    for process in load:
        process.start()
    serial.Serial = Timed
    try:
        capture_xyz.record(port, output, seconds)
        result = "passed"
    except capture_xyz.CaptureError as error:
        result = str(error)
    finally:
        for process in load:
            process.terminate()
    calls = [c for c in Timed.calls if c[0] > Timed.calls[0][0] + 1]
    print(json.dumps({
        "seconds": seconds, "busy": busy, "result": result,
        "away": summary([b[0] - a[1] for a, b in zip(calls, calls[1:])]),
        "returns": summary([b[1] - a[1] for a, b in zip(calls, calls[1:])]),
        "largest_read": max(c[2] for c in calls)}), flush=True)


if __name__ == "__main__":
    main()
