"""Checks scripts/cycle_reader.py against the shared frame files in tests/fixtures/cycle_frames.

tests/cycle_frames_test.cpp checks the same files against the same JSON with the C++ decoder.

    python tests/test_cycle_reader.py            run
    python tests/test_cycle_reader.py --write    write the JSON files again, then review the diff
"""

import ast
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import struct
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import cycle_reader as cr  # noqa: E402

FOLDER = ROOT / "tests/fixtures/cycle_frames"
NAMES = ("normal", "bearing", "bearing-hint", "rejected", "no-speed", "not-measured", "future",
         "damaged-crc", "split-reads", "three-bearings", "refused")
NOW = datetime(2026, 12, 22, 20, tzinfo=timezone.utc)


def data(name):
    return (FOLDER / f"{name}.bin").read_bytes()


def records(name):
    return cr.read_all(data(name))["frames"]


def payload(name="bearing"):
    return data(name)[4:-3]


def frame(content, kind=cr.CYCLE):
    checked = struct.pack(">BH", kind, len(content)) + content
    return b"\xAA" + checked + struct.pack(">H", cr.crc16(checked)) + b"\x85"


class Files(unittest.TestCase):
    def test_expected_json(self):
        self.assertEqual({p.stem for p in FOLDER.glob("*.bin")}, set(NAMES))
        for name in NAMES:
            with self.subTest(name):
                expected = json.loads((FOLDER / f"{name}.json").read_text("utf8"))
                self.assertEqual(cr.read_all(data(name)), expected)

    def test_any_cut_gives_the_same_records(self):
        for name in ("split-reads", "damaged-crc", "future", "refused"):
            content = data(name)
            expected = cr.read_all(content)
            self.assertEqual(cr.read_all(content, [1] * len(content)), expected)
            for cut in range(0, len(content), 7):
                self.assertEqual(cr.read_all(content, [cut]), expected, cut)

    def test_meaning(self):
        x = records("bearing")[0]["bearings"][0]["axes"]["x"]
        self.assertEqual({k: v["status"] for k, v in x["lines"].items()},
                         {"bpfo": "suspect", "bpfi": "clear", "bsf": "clear", "ftf": "clear"})
        hint = records("bearing-hint")[0]["bearings"][0]["axes"]["x"]["lines"]["bsf"]
        self.assertEqual((hint["status"], hint["confidence_pct"]), ("hint", 25))
        rejected = records("rejected")[0]
        self.assertEqual(rejected["bearings"][0]["axes"]["x"]["reason"], "signal")
        self.assertIsNotNone(rejected["axes"]["x"]["rms"])
        future = records("future")[0]
        self.assertEqual([s["id"] for s in future["unknown_sections"]], [1, 200, 60])
        self.assertEqual(future["bearings"][0]["axes"]["x"]["lines"]["code_4"]["order"], 2.5)
        known = records("bearing")[0]
        self.assertEqual(future["axes"], known["axes"])
        self.assertEqual(future["bands"], known["bands"])

    def test_command_and_python_version(self):
        source = ROOT / "scripts/cycle_reader.py"
        ast.parse(source.read_text("utf8"), feature_version=(3, 9))
        for options in ([], ["--points"]):
            out = subprocess.run([sys.executable, "-I", str(source), str(FOLDER / "bearing.bin"),
                                  *options], capture_output=True, check=True, text=True).stdout
            self.assertTrue(json.loads(out))


class Damage(unittest.TestCase):
    def test_every_cut_payload_is_refused(self):
        content = payload()
        without_section = 320
        for size in range(len(content)):
            if size == without_section:
                self.assertEqual(cr.decode_payload(content[:size])["bearings"], [])
                continue
            with self.assertRaises(cr.FrameError, msg=size):
                cr.decode_payload(content[:size])

    def test_every_changed_byte_is_found(self):
        content = data("bearing")
        for at in range(len(content)):
            changed = bytearray(content)
            changed[at] ^= 0x5A
            result = cr.read_all(bytes(changed))
            self.assertEqual(result["frames"], [], at)

    def test_any_payload_raises_only_frame_error(self):
        content = payload()
        for at in range(24, len(content)):
            for value in (0, 1, 0x7F, 0xFF):
                changed = bytearray(content)
                changed[at] = value
                try:
                    json.dumps(cr.decode_payload(bytes(changed)), allow_nan=False)
                except cr.FrameError:
                    pass

    def test_false_start_does_not_hide_a_frame(self):
        # A stray 0xAA announces 4096 bytes. Only finish() can know that they will not come.
        reader = cr.CycleReader()
        self.assertEqual(reader.feed(b"\xAA\xE7\x10\x00" + data("normal")), [])
        self.assertEqual(len(reader.finish()), 1)
        self.assertEqual(reader.stream["bad_frames"], 1)

    def test_other_and_rejected_frames_are_counted(self):
        newer = bytearray(payload("normal"))
        newer[24] = 2
        result = cr.read_all(frame(b"\0" * 30, 0xE4) + frame(bytes(newer)) + data("normal"))
        self.assertEqual((result["stream"]["other_frames"], result["stream"]["rejected_frames"],
                          result["stream"]["cycle_frames"]), (1, 1, 1))
        self.assertIn("layout 2", result["refused"][0]["error"])

    def test_a_refused_frame_can_be_acknowledged_and_archived(self):
        reader = cr.CycleReader()
        self.assertEqual(len(reader.feed(data("refused"))), 1)
        refused = reader.take_refused()
        self.assertEqual(reader.take_refused(), [])
        self.assertEqual([(r["node"], r["boot"], r["cycle"]) for r in refused],
                         [("1a2b3c4d", "5eed0001", cycle) for cycle in (50, 51, 52)]
                         + [(None, None, None)])
        layout, _, _, short = refused
        self.assertEqual(data("refused")[4:4 + len(layout["payload"])], layout["payload"])
        self.assertEqual(len(short["payload"]), cr.IDENTITY_END - 1)
        self.assertEqual(cr.refusal(payload()[:cr.IDENTITY_END], "")["cycle"], 43)

    def test_no_refused_frame_is_lost(self):
        content = bytearray(payload("normal"))
        content[24] = 2  # a later layout
        stream = b""
        for cycle in range(1, 251):
            content[44:48] = cycle.to_bytes(4, "big")
            stream += frame(bytes(content))
        reader = cr.CycleReader()
        self.assertEqual(reader.feed(stream), [])
        self.assertEqual([r["cycle"] for r in reader.take_refused()], list(range(1, 251)))
        for reads in ([], [100] * 200):
            self.assertEqual(len(cr.read_all(stream, reads)["refused"]), 250)

    def test_payloads_on_request(self):
        (record, raw), = cr.CycleReader(payloads=True).feed(data("bearing"))
        self.assertEqual((record, raw), (records("bearing")[0], payload()))

    def test_bearing_numbers_and_later_sections(self):
        section = payload()[320:]
        numbered = lambda n: section[:9] + bytes([n]) + section[10:]
        self.assertEqual([b["number"] for b in records("three-bearings")[0]["bearings"]], [0, 1, 7])
        with self.assertRaisesRegex(cr.FrameError, "repeated bearing number"):
            cr.decode_payload(payload() + section)
        with self.assertRaisesRegex(cr.FrameError, "repeated bearing number"):
            cr.decode_payload(payload() + numbered(1) + numbered(1))
        broken = bytearray(numbered(2))
        broken[7] = 9
        with self.assertRaises(cr.FrameError):
            cr.decode_payload(payload() + numbered(1) + broken)

    def test_short_numbers_keep_the_32_bits(self):
        for bits in (0x3DCCCCCD, 0x7F7FFFFF, 0x00000001, 0x80000000, 0x4B7FFFFF, 0x3F800001):
            value = struct.unpack(">f", struct.pack(">I", bits))[0]
            self.assertEqual(struct.pack(">f", cr._real(value)), struct.pack(">I", bits))


class Storage(unittest.TestCase):
    def test_duplicates_gaps_and_restart(self):
        first, second = records("split-reads")  # cycles 42 and 47 of one boot
        tracker = cr.CycleTracker()
        self.assertEqual(tracker.add(second), "new")
        self.assertEqual(tracker.add(first), "new")  # late
        self.assertEqual(tracker.add(first), "repeat")
        self.assertEqual(tracker.missing(first["node"], first["boot"]), [[43, 46]])
        restored = cr.CycleTracker(json.loads(json.dumps(tracker.state)))
        self.assertEqual(restored.add(second), "repeat")
        # A later boot starts at 1, so its first numbers can be missing too.
        self.assertEqual(restored.add({**first, "boot": "00000002", "cycle": 3}), "new")
        self.assertEqual(restored.missing(first["node"], "00000002"), [[1, 2]])
        self.assertEqual(restored.missing(first["node"], first["boot"]), [[43, 46]])

    def test_a_jump_of_the_cycle_number_costs_no_memory(self):
        record = records("normal")[0]
        tracker = cr.CycleTracker()
        for cycle in (1, 0xFFFFFFFF):
            self.assertEqual(tracker.add({**record, "cycle": cycle}), "new")
        self.assertEqual(tracker.missing(record["node"], record["boot"]), [[2, 0xFFFFFFFE]])

    def test_ranges_against_a_plain_set(self):
        record, tracker, seen = records("normal")[0], cr.CycleTracker(), set()
        for step in range(400):
            cycle = 1 + step * 7919 % 211 + step // 100
            self.assertEqual(tracker.add({**record, "cycle": cycle}),
                             "repeat" if cycle in seen else "new", cycle)
            seen.add(cycle)
            gaps = [n for a, b in tracker.missing(record["node"], record["boot"])
                    for n in range(a, b + 1)]
            self.assertEqual(gaps, sorted(set(range(min(seen), max(seen))) - seen))

    def test_a_full_tracker_never_calls_an_unseen_cycle_a_repeat(self):
        record, tracker = records("normal")[0], cr.CycleTracker()
        add = lambda cycle: tracker.add({**record, "cycle": cycle})
        for cycle in range(1, 2 * tracker.KEEP + 4, 2):  # 1, 3 ... 2003
            self.assertEqual(add(cycle), "new")
        boot, = tracker.state.values()
        self.assertEqual((len(boot["seen"]), boot["forgotten_to"]), (tracker.KEEP, 3))
        self.assertEqual([add(cycle) for cycle in (1, 2, 3)], ["unknown"] * 3)
        self.assertEqual((add(5), add(4), add(4)), ("repeat", "new", "repeat"))
        self.assertEqual(tracker.missing(record["node"], record["boot"])[0], [6, 6])
        # Any order: "repeat" is only said about a number that was there.
        tracker, seen = cr.CycleTracker(), set()
        tracker.KEEP = 5
        for step in range(3000):
            cycle = step * 7919 % 101
            answer = add(cycle)
            self.assertTrue(answer != "repeat" or cycle in seen)
            self.assertTrue(answer != "new" or cycle not in seen)
            seen.add(cycle)

    def test_an_unknown_cycle_is_stored_without_harm(self):
        record, raw = records("bearing")[0], payload()
        def store(received_at, seen, record=record):
            (ts, source), = cr.delivery_times([record], received_at)
            return {(p["measurement"], tuple(sorted(p["tags"].items())), p["ts"]): p["fields"]
                    for p in cr.points(record, {}, ts, source, raw, seen)}
        later = NOW + timedelta(days=3)
        first = store(NOW, "new")
        self.assertEqual(len(first), 22)
        self.assertEqual(store(later, "unknown"), first)  # same series, time stamps and values
        self.assertEqual(store(later, "repeat"), {})
        # Without a time from the node the copy would count twice: only the raw frame is kept.
        for time in ({"utc_s": None, "clock_s": 100, "sync_age_s": None},
                     {"utc_s": None, "clock_s": None, "sync_age_s": None}):
            blank = {**record, "time": time}
            self.assertEqual({key[0] for key in store(later, "unknown", blank)}, {"esp_cycle_frame"})
            with self.assertRaises(ValueError):
                cr.points(blank, {}, later, "receipt", None, "unknown")

    def test_time(self):
        record = records("normal")[0]
        expected = datetime(2026, 12, 22, 10, tzinfo=timezone.utc) + timedelta(
            seconds=42 * 600 + 10.6495)
        self.assertEqual(cr.delivery_times([record], NOW), [(expected, "node")])
        # A node clock that is ahead of the gateway is wrong.
        early = expected - timedelta(seconds=61)
        self.assertEqual(cr.delivery_times([record], early), [(early, "receipt")])
        # Without a measurement the start of the cycle counts.
        skipped = records("not-measured")[0]
        self.assertEqual(cr.delivery_times([skipped], NOW)[0][0],
                         datetime.fromtimestamp(skipped["time"]["utc_s"], timezone.utc))

        new = records("no-speed")[0]
        old = {**new, "time": {**new["time"], "clock_s": new["time"]["clock_s"] - 1200}}
        other = {**old, "boot": "0"}
        blank = {**new, "time": {"utc_s": None, "clock_s": None, "sync_age_s": None}}
        ms = timedelta(milliseconds=1)
        self.assertEqual(cr.delivery_times([other, blank, old, new], NOW), [
            (NOW - 3 * ms, "receipt"), (NOW - 2 * ms, "receipt"),
            (NOW - timedelta(seconds=1200), "clock"), (NOW, "clock")])
        # In a session the node tells its own clock, so a single late cycle gets its time too.
        # Its clock value is the start of the window, the time stamp the last sample.
        told = (old["node"], old["boot"], old["time"]["clock_s"] + 1200, NOW)
        measured = NOW - timedelta(seconds=1200) + timedelta(seconds=10.6495)
        self.assertEqual(cr.delivery_times([old, record], NOW, told),
                         [(measured, "clock"), (expected, "node")])
        # The same cycle gets the same time from its clock and from UTC.
        utc = {**old, "time": {**old["time"], "utc_s": int(NOW.timestamp()) - 1200,
                               "clock_s": None}}
        self.assertEqual(cr.delivery_times([utc], NOW), [(measured, "node")])
        # Without a measurement the start counts here too, also beside a measured last cycle.
        empty = {**old, "window": {**old["window"], "samples": 0}}
        self.assertEqual(cr.delivery_times([empty], NOW, told),
                         [(NOW - timedelta(seconds=1200), "clock")])
        self.assertEqual(cr.delivery_times([empty, new], NOW), [
            (NOW - timedelta(seconds=1200 + 10.6495), "clock"), (NOW, "clock")])
        # A frame that comes 4 s late keeps its time, and receipt times of two parts differ.
        late = NOW + timedelta(seconds=4)
        self.assertEqual(cr.delivery_times([old], late, told), [(measured, "clock")])
        self.assertEqual(cr.delivery_times([other], late, told), [(late, "receipt")])
        # The clock of the node and UTC are never compared.
        self.assertEqual(cr.delivery_times([old, record], NOW),
                         [(NOW - ms, "receipt"), (expected, "node")])

    def test_strongest_line_uses_the_measured_sensor_rate(self):
        record = records("normal")[0]
        def strongest(rate, *flags):
            changed = {**record, "flags": list(flags),
                       "window": {**record["window"], "sensor_rate_hz": rate}}
            return next(p["fields"]["strongest_hz"] for p in cr.points(changed, {}, NOW, "node")
                        if p["measurement"] == "esp_cycle_axis" and p["tags"]["channel"] == "x")
        line, size = record["axes"]["x"]["strongest_bin"], record["window"]["fft_size"]
        nominal = line * 10000 / size
        self.assertAlmostEqual(strongest(26826.0, "rate_measured"), line * 26826 * 3 / 8 / size)
        self.assertAlmostEqual(strongest(26826.0, "rate_measured") / nominal, 1.006, 4)
        for rate, flags in ((26826.0, ()), (None, ("rate_measured",)), (0.0, ("rate_measured",))):
            self.assertEqual(strongest(rate, *flags), nominal)

    def test_points(self):
        counts = {}
        for name in NAMES:
            for record in records(name):
                made = cr.points(record, {"device": "21"}, NOW, "node", payload=b"\0")
                keys = {(p["measurement"], tuple(sorted(p["tags"].items())), p["ts"]) for p in made}
                self.assertEqual(len(keys), len(made), "points would overwrite each other")
                for point in made:
                    self.assertTrue(all(isinstance(v, str) for v in point["tags"].values()))
                    self.assertTrue(all(isinstance(v, (bool, int, float, str))
                                        for v in point["fields"].values()))
                counts[name] = len(made)
        self.assertEqual((counts["normal"], counts["bearing"], counts["not-measured"]), (17, 22, 2))

    def test_a_field_keeps_its_type(self):
        types = {}
        for name in NAMES:
            for record in records(name):
                for point in cr.points(record, {}, NOW, "node"):
                    for key, value in point["fields"].items():
                        types.setdefault((point["measurement"], key), set()).add(type(value))
        self.assertEqual({key: kinds for key, kinds in types.items() if len(kinds) > 1}, {})


if __name__ == "__main__":
    if "--write" in sys.argv:
        for file_name in NAMES:
            text = json.dumps(cr.read_all(data(file_name)), indent=2, allow_nan=False)
            (FOLDER / f"{file_name}.json").write_bytes((text + "\n").encode())
        sys.exit()
    unittest.main()
