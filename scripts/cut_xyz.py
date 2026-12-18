"""Cut a short clip from an .xyz recording, for example a golden test fixture.

    python scripts/cut_xyz.py peaks <in.xyz>
    python scripts/cut_xyz.py cut <in.xyz> <out.xyz> --window <first 1 s window> --seconds <n>

`peaks` lists the 1 s STATS windows with their largest peak, so a clip can start before an
impact. `cut` keeps the INFO frame and every frame of the chosen range: RAW stream 0 from a few
blocks before the window (the pre-roll the replay needs to settle its resampler), STATS,
SPECTRUM, EVENT and band STATUS frames from the window on. Frames are copied byte for byte,
so the clip keeps the device's CRCs and sequence numbers (with a gap at the start).
"""

import argparse
import struct
import sys

PREFIX, SUFFIX = 0xAA, 0x85
INFO, RAW, STATS = 0xE0, 0xE1, 0xE2
WINDOW = 10000
PREROLL_BLOCKS = 4  # 256 sensor samples, more than the 135 the resampler needs


def frames(data):
    pos = 0
    while pos + 31 <= len(data):
        if data[pos] != PREFIX:
            pos += 1
            continue
        (length,) = struct.unpack_from(">H", data, pos + 2)
        end = pos + length + 7
        if end > len(data) or data[end - 1] != SUFFIX:
            pos += 1
            continue
        kind = data[pos + 1]
        (index,) = struct.unpack_from(">Q", data, pos + 12)
        yield kind, index, data[pos:end], data[pos + 28 : end - 3]
        pos = end


def peaks(path):
    data = open(path, "rb").read()
    for kind, index, _, body in frames(data):
        if kind == STATS and len(body) >= 84:
            values = struct.unpack_from(">3I18f", body)
            peak = max(values[3 + 6 * axis + 4] for axis in range(3))
            print(f"window {index // WINDOW:5d}  index {index:9d}  peak {peak:8.3f} m/s^2")


def cut(path, output, window, seconds):
    data = open(path, "rb").read()
    first_out = window * WINDOW
    end_out = first_out + seconds * WINDOW
    # Output n takes input floor(8n / 3) as its newest sample.
    first_in = (first_out * 8 // 3) // 64 * 64 - PREROLL_BLOCKS * 64
    end_in = end_out * 8 // 3 + 64
    kept = bytearray()
    for kind, index, frame, body in frames(data):
        if kind == INFO and not kept:
            kept += frame
        elif kind == RAW and body[0] == 0:
            if first_in <= index < end_in:
                kept += frame
        elif kind != INFO and first_out <= index < end_out:
            kept += frame
    if not kept:
        sys.exit("cut_xyz: nothing in that range")
    open(output, "xb").write(kept)
    print(f"{output}: {len(kept)} bytes, sensor samples from {first_in}, windows {window} to "
          f"{window + seconds - 1}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("peaks")
    p.add_argument("input")
    c = sub.add_parser("cut")
    c.add_argument("input")
    c.add_argument("output")
    c.add_argument("--window", type=int, required=True)
    c.add_argument("--seconds", type=int, required=True)
    args = parser.parse_args()
    if args.command == "peaks":
        peaks(args.input)
    else:
        cut(args.input, args.output, args.window, args.seconds)


if __name__ == "__main__":
    main()
