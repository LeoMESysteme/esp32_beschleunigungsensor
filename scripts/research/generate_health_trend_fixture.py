"""Regenerate the host oracle with python -m scripts.research.generate_health_trend_fixture."""

from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from scripts.research import stage_c as sc

F32 = np.float32
BASE = np.array([0.0625, 0.25, 4, 0.078125, 0.375, 4, 0.09375, 0.5, 4], F32)
PEAK = np.array([0, 1, 0] * 3, F32)
LEARN_REPEATS = 10
PARAMS = sc.Params(learn_s=6 * LEARN_REPEATS)
RESTART_AFTER = 90


@dataclass(frozen=True)
class Segment:
    count: int
    values: np.ndarray
    slope: tuple = (0,) * sc.CHANNELS
    quality: int = 0  # gap=1, saturation=2, capture error=3


def learned_segments():
    # A skewed peak distribution exercises nonzero bias and both choices of scale.
    return tuple(Segment(1, BASE + PEAK * F32(offset)) for offset in
                 (0, 0, 0.03125, 0, -0.0078125, 0))


def learned_windows():
    return expand(learned_segments() * LEARN_REPEATS)[0]


def sequences():
    mixed = BASE.copy()
    mixed[[0, 4, 8]] *= np.array([1.3, 0.7, 1.3], F32)
    rise = BASE.copy()
    rise[0] *= F32(1.3)
    both = rise.copy()
    both[8] *= F32(0.7)
    rising = BASE.copy()
    rising[[0, 8]] *= F32(1.3)
    missing = rising.copy()
    missing[8] = np.nan
    return {
        "quiet": learned_segments() + (Segment(360, BASE),),
        "step_return": (Segment(60, BASE), Segment(120, mixed), Segment(500, BASE)),
        "slow_ramp": (Segment(30, BASE), Segment(4400, BASE, (2**-18,) + (0,) * 8)),
        "restart": (Segment(16, rise), Segment(74, both),
                    Segment(5, BASE, quality=1), Segment(7, BASE, quality=2),
                    Segment(4, BASE, quality=3), Segment(54, both), Segment(550, BASE)),
        "single_nan": (Segment(59, rising), Segment(1, missing), Segment(1, rising),
                       Segment(160, BASE)),
    }


def expand(segments):
    values, valid = [], []
    for segment in segments:
        offsets = np.arange(segment.count, dtype=F32)[:, None]
        rows = segment.values + offsets * np.asarray(segment.slope, F32)
        values.extend(rows)
        valid.extend([segment.quality == 0] * segment.count)
    return np.asarray(values, F32), valid


class Replay:
    """Apply the D2 approval and whole-window quality gate around the Stage C oracle."""

    def __init__(self):
        self.detector = None

    def approve(self, reference):
        self.detector = sc.Detector(PARAMS, reference)

    def discard(self):
        self.detector = None

    def step(self, values, number, valid=True):
        if self.detector is None or not valid:
            return []
        return self.detector.step(values, number)

    def checkpoint(self):
        return deepcopy(self)


def approved_replay():
    replay = Replay()
    replay.approve(sc.freeze(learned_windows(), PARAMS))
    return replay


def state_words(detector):
    return [word for channel in zip(detector.accumulator, detector.up, detector.down,
                                    detector.up_n, detector.down_n) for word in channel]


def float_words(values):
    return np.asarray(values, F32).view(np.uint32).tolist()


def reference_bits(reference):
    by_channel = zip(*(float_words(getattr(reference, attr)) for attr in
                       ("center", "spread", "lo", "hi", "scale", "inv")), reference.bias.tolist())
    return tuple(by_channel)


def words_line(words):
    return " ".join(map(str, words))


def segment_line(segment):
    return words_line((segment.count, segment.quality, *float_words(segment.values),
                       *float_words(segment.slope)))


def render():
    learning = learned_segments()
    ref = approved_replay().detector.reference
    lines = [words_line((len(learning), LEARN_REPEATS)), *(map(segment_line, learning)),
             *(map(words_line, reference_bits(ref)))]
    cases = sequences()
    lines.append(str(len(cases)))
    for name, segments in cases.items():
        restart = RESTART_AFTER if name == "restart" else 0
        lines.append(words_line((name, len(segments), restart)))
        lines.extend(map(segment_line, segments))
        oracle = approved_replay()
        signature = 2166136261
        windows, valid = expand(segments)
        for number, (row, ok) in enumerate(zip(windows, valid)):
            oracle.step(row, number, ok)
            # Mix every channel's integer state after every window, including invalid ones.
            for word in state_words(oracle.detector):
                signature = ((signature ^ (word & 0xFFFFFFFF)) * 16777619) & 0xFFFFFFFF
        notices = oracle.detector.notices
        lines.append(words_line((signature, len(notices))))
        for n in notices:
            causes = {"ewma": 1, "cusum": 2, "ewma+cusum": 3}[n.detector]
            lines.append(words_line((n.channel, n.direction, causes, n.window,
                                     n.end if n.end is not None else -1, f"{n.change:.9g}")))
    return "\n".join(lines) + "\n"


def main():
    path = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "health_trend.txt"
    path.write_text(render(), encoding="ascii", newline="\n")


if __name__ == "__main__":
    main()
