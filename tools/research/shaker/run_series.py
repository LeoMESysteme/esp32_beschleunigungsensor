#!/usr/bin/env python3
"""Play the shaker files one after another, record each with the node and log everything.

    python run_series.py <wav root> <out> --port COMxx --shell COMyy --output "Kopfh" --max-peak 0.08 \\
        simulated/calibration-160hz-leise quiet:30 ...

Every item gets <out>/<nn>-<name>.xyz and .json (hashes, times, output level, node status, levels), and one line in
<out>/log.jsonl. An item is a WAV below <wav root> without the suffix, or quiet:<seconds> for digital silence with the output open,
or idle:<seconds> with the output closed. --gain scales every file, for an output that is not at full level.
NAME+reset enters `baseline reset` 1.5 s after the playback starts, so the node learns from the file.

The playback stops at once, and the series with it, when Z passes 3.5 g, the stream stalls, the output level changed,
or the file is louder than --max-peak. Windows only (waveOut). The knob is not touched and must be set before.
"""

import argparse
import ctypes as ct
import datetime
import hashlib
import json
import subprocess
import sys
import threading
import time
import wave
from ctypes import wintypes as wt
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
from scripts import capture_xyz as cx                       # noqa: E402
from scripts import window_stats                            # noqa: E402

GRAVITY = 9.80665
LIMIT_G = 3.5                                               # Z, gravity included (guide, section 8)
LEAD_S, TAIL_S = 1.0, 1.5
RATE = 48000


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="milliseconds")


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ------------------------------------------------------------------ playback
class Format(ct.Structure):
    _pack_ = 1
    _fields_ = [("tag", wt.WORD), ("channels", wt.WORD), ("rate", wt.DWORD), ("bytes_per_s", wt.DWORD),
                ("align", wt.WORD), ("bits", wt.WORD), ("extra", wt.WORD)]


class Header(ct.Structure):
    _fields_ = [("data", ct.c_void_p), ("length", wt.DWORD), ("recorded", wt.DWORD), ("user", ct.c_size_t),
                ("flags", wt.DWORD), ("loops", wt.DWORD), ("next", ct.c_void_p), ("reserved", ct.c_size_t)]


class Caps(ct.Structure):
    _fields_ = [("mid", wt.WORD), ("pid", wt.WORD), ("version", wt.UINT), ("name", wt.WCHAR*32),
                ("formats", wt.DWORD), ("channels", wt.WORD), ("reserved", wt.WORD), ("support", wt.DWORD)]


class Player:
    """One WAV on one named output, as 32 bit float, the mix format of Windows, so nothing is rounded."""

    def __init__(self, output, samples):
        self.lib = ct.WinDLL("winmm")
        self.lib.waveOutOpen.argtypes = [ct.POINTER(ct.c_void_p), wt.UINT, ct.POINTER(Format), ct.c_size_t,
                                         ct.c_size_t, wt.DWORD]
        for name in ("waveOutPrepareHeader", "waveOutWrite", "waveOutUnprepareHeader"):
            getattr(self.lib, name).argtypes = [ct.c_void_p, ct.POINTER(Header), wt.UINT]
        for name in ("waveOutReset", "waveOutClose"):
            getattr(self.lib, name).argtypes = [ct.c_void_p]
        self.lib.waveOutGetVolume.argtypes = [ct.c_void_p, ct.POINTER(wt.DWORD)]
        self.lib.waveOutGetDevCapsW.argtypes = [ct.c_size_t, ct.POINTER(Caps), wt.UINT]
        found = []
        for k in range(self.lib.waveOutGetNumDevs()):
            caps = Caps()
            self.check(self.lib.waveOutGetDevCapsW(k, ct.byref(caps), ct.sizeof(caps)))
            if output.lower() in caps.name.lower():
                found.append((k, caps.name))
        if len(found) != 1:
            raise SystemExit(f"Output {output!r} matches {found}")
        self.index, self.name = found[0]
        self.handle = ct.c_void_p()
        form = Format(3, 2, RATE, RATE*8, 8, 32, 0)         # 3 = IEEE float
        self.check(self.lib.waveOutOpen(ct.byref(self.handle), self.index, ct.byref(form), 0, 0, 0))
        volume = wt.DWORD()
        self.check(self.lib.waveOutGetVolume(self.handle, ct.byref(volume)))
        self.volume = [round((volume.value >> s & 0xFFFF)/0xFFFF, 4) for s in (0, 16)]
        self.buffer = samples.astype("<f4").tobytes()
        self.keep = ct.create_string_buffer(self.buffer, len(self.buffer))
        self.header = Header(ct.addressof(self.keep), len(self.buffer))
        self.check(self.lib.waveOutPrepareHeader(self.handle, ct.byref(self.header), ct.sizeof(Header)))

    @staticmethod
    def check(code):
        if code:
            raise OSError(f"waveOut error {code}")

    def start(self):
        self.check(self.lib.waveOutWrite(self.handle, ct.byref(self.header), ct.sizeof(Header)))

    @property
    def done(self):
        return bool(self.header.flags & 1)

    def close(self):
        self.lib.waveOutReset(self.handle)
        self.lib.waveOutUnprepareHeader(self.handle, ct.byref(self.header), ct.sizeof(Header))
        self.lib.waveOutClose(self.handle)


def outputs():
    done = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                           str(HERE/"audio_state.ps1")], capture_output=True, timeout=60, check=True)
    return json.loads(done.stdout.decode("utf-8"))


def read_wav(path, max_peak):
    with wave.open(str(path)) as w:
        n, channels, width, rate = w.getnframes(), w.getnchannels(), w.getsampwidth(), w.getframerate()
        data = np.frombuffer(w.readframes(n), np.uint8).reshape(n, channels, width)
    if (channels, width, rate) != (2, 3, RATE):
        raise SystemExit(f"{path}: 24 bit stereo at 48 kHz expected")
    full = np.zeros((n, 2, 4), np.uint8)
    full[:, :, 1:] = data
    x = full.view("<i4")[:, :, 0]/2**31
    peak = abs(x).max(axis=0)
    if peak[0] > max_peak or peak[1]:
        raise SystemExit(f"{path}: peak {peak}, allowed {max_peak} left and silence right")
    return x, float(peak[0])


# ------------------------------------------------------------------ node
def shell(port, *commands):
    import serial
    with serial.Serial(port, 115200, timeout=2, write_timeout=1) as s:
        s.reset_input_buffer()
        s.write(b"\r\n")
        time.sleep(0.3)
        s.reset_input_buffer()
        replies = {}
        for command in commands:
            replies[command] = cx.shell_exchange(s, command)
            time.sleep(0.05)
        return replies


def measure(args, path, item, samples, reset):
    """Record while playing. Returns times and the reason of an abort, if any."""
    import serial
    session = cx.Session(expected_profile=cx.FULL_PROFILE, keep_samples=True)
    note = dict(abort=None)
    player = Player(args.output, samples) if samples is not None else None
    if player:
        note.update(waveout_device=player.name, waveout_volume=player.volume)
        if min(player.volume) < 1:
            player.close()
            raise SystemExit(f"Program volume is {player.volume}, not 1")
    partial = path.with_suffix(".partial")
    scale = 1/8192                                          # +-4 g, checked below
    seen = 0
    try:
        with partial.open("xb") as out, serial.Serial(args.port, 115200, timeout=0.02, write_timeout=1) as link:
            link.write(cx.PROFILE_COMMANDS[cx.FULL_PROFILE])
            begin = last = time.monotonic()
            first = play = stop = None
            stopped = resetting = False
            while session.trailer is None:
                t = time.monotonic()
                chunk = link.read(8192)
                if chunk:
                    out.write(chunk)
                    session.feed(chunk)
                    last = t
                fresh = np.frombuffer(bytes(session.raw[seen:len(session.raw)//6*6]), ">i2").reshape(-1, 3)
                seen += fresh.size*2
                if len(fresh):
                    if first is None:
                        first = t
                        note["recording_started"] = now()
                    if abs(fresh[:, 2].astype(float)).max()*scale > LIMIT_G and not note["abort"]:
                        note["abort"] = f"Z above {LIMIT_G} g"
                if t - last > 2 and not stopped:
                    note["abort"] = note["abort"] or "stream stalled"
                if t - last > 8 or t - begin > 600:
                    note["abort"] = note["abort"] or "no end of the capture"
                    break
                if first and play is None and t - first > LEAD_S:
                    play = t
                    if player:
                        player.start()
                        note["playback_started"] = now()
                    else:
                        stop = t + item["seconds"]
                if reset and play and not resetting and t - play > 1.5:
                    resetting = True
                    note["baseline_reset_at"] = now()
                    threading.Thread(target=lambda: note.update(reset_reply=shell(args.shell, "baseline reset")),
                                     daemon=True).start()
                if player and play and stop is None and player.done:
                    stop = t + TAIL_S
                    note["playback_ended"] = now()
                if (note["abort"] or stop and t > stop) and not stopped:
                    if player and note["abort"]:
                        player.close()
                        player = None
                    link.write(b"STOP\n")
                    stopped = True
    finally:
        if player:
            player.close()
    if session.infos and abs(window_stats.session_scale(session)/GRAVITY*32768 - 4) > 0.01:
        note["abort"] = note["abort"] or "range is not 4 g"
    partial.rename(path)
    return note


def levels(path):
    from scipy import signal
    counts, session = window_stats.read_recording(path)
    g = counts*window_stats.session_scale(session)/GRAVITY
    fs = session.report()["measured_hz"]
    g = g[int(0.3*fs):]
    result = dict(mean_g=[round(float(v), 4) for v in g.mean(axis=0)],
                  z_peak_g=round(float(abs(g[:, 2] - g[:, 2].mean()).max()), 4))
    for name, band in (("20_500", (20, 500)), ("500_2000", (500, 2000)), ("2000_4000", (2000, 4000))):
        sos = signal.butter(4, band, "bandpass", fs=fs, output="sos")
        result[f"rms_mg_{name}"] = [round(float(signal.sosfilt(sos, g[:, k])[int(fs/2):].std()*1e3), 2) for k in range(3)]
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("wav_root", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("items", nargs="+")
    p.add_argument("--port", required=True)
    p.add_argument("--shell", required=True)
    p.add_argument("--output", required=True, help="part of the name of the audio output")
    p.add_argument("--max-peak", type=float, default=0.08, help="highest digital peak after the gain")
    p.add_argument("--gain", type=float, default=1.0)
    p.add_argument("--note", default="", help="set-up remark, copied into every entry")
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    commit = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    number = len(list(a.out.glob("*.xyz")))
    reference = None
    for text in a.items:
        reset = text.endswith("+reset")
        key = text.removesuffix("+reset")
        entry = dict(item=text, commit=commit, script_sha256=digest(__file__), note=a.note)
        samples = None
        if key.startswith(("quiet:", "idle:")):
            name, _, seconds = key.partition(":")
            entry["seconds"] = float(seconds)
            if name == "quiet":
                samples = np.zeros((round(entry["seconds"]*RATE), 2))
        else:
            source = a.wav_root/f"{key}.wav"
            samples, peak = read_wav(source, a.max_peak/a.gain)
            samples = samples*a.gain
            name = source.stem
            entry.update(seconds=len(samples)/RATE, wav=str(source), wav_sha256=digest(source), wav_peak=round(peak, 5), gain=a.gain)
        found = [o for o in outputs() if a.output.lower() in o["name"].lower()]
        if len(found) != 1 or found[0]["mute"] or found[0]["is_default"]:
            raise SystemExit(f"Output not usable: muted, missing or the default device: {found}")
        entry["audio"] = found[0]
        reference = reference or found[0]["level_db"]
        if found[0]["level_db"] != reference:
            raise SystemExit(f"Output level changed from {reference} to {found[0]['level_db']} dB")
        entry["status_before"] = shell(a.shell, "status")["status"]
        path = a.out/f"{number:02d}-{name}.xyz"
        number += 1
        entry.update(measure(a, path, entry, samples, reset))
        entry["status_after"] = shell(a.shell, "status")["status"]
        entry.update(recording=path.name, recording_sha256=digest(path))
        try:
            with path.open("rb") as f:
                entry["verify"] = cx.verify(f)
            entry["levels"] = levels(path)
        except Exception as problem:                        # noqa: BLE001, logged and ends the series
            entry["abort"] = entry["abort"] or f"verify: {problem}"
        path.with_suffix(".json").write_text(json.dumps(entry, indent=1, ensure_ascii=False), "utf-8", newline="\n")
        with (a.out/"log.jsonl").open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        print(path.name, entry.get("levels"), "ABORT: " + entry["abort"] if entry["abort"] else "ok", flush=True)
        if entry["abort"]:
            raise SystemExit(2)


if __name__ == "__main__":
    main()
