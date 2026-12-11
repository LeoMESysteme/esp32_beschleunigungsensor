"""Replay a scalar Stage A RMS band and compare fixed-reference drift detectors."""

from collections import deque
from dataclasses import dataclass

import numpy as np

from scripts import events


EWMA_HALF_LIFE_S = 60
CUSUM_ALLOWANCE = 0.5
PAGE_HINKLEY_ALLOWANCE = 0.5
MK_BUCKET_S = 60
MK_BUCKETS = 12

REFERENCE_S = 2400
LEARN_S = 3600
DRIFT_S = 3 * 3600
DRIFT_BOUNDARY = 0.25
RATES_PER_HOUR = (0.10, 0.25, 1.0)
HORIZONS_S = (60, 600, 3600)
MIN_LIMITS = {"ewma": 0.2, "cusum": 5.0, "page_hinkley": 5.0, "mann_kendall": 0.6}


@dataclass
class BandReplay:
    center: np.ndarray
    trigger: np.ndarray
    learned: np.ndarray
    starts: list[int]


def replay_rms_band(values: np.ndarray, settings: events.Settings) -> BandReplay:
    """Upper-only X RMS model with Stage A learning, recompute timing and event hold."""
    values = np.asarray(values, dtype=events.F32)
    limit = settings.learn_s if settings.fixed else settings.horizon_s
    ring = deque(maxlen=min(max(1, limit), events.RING_WINDOWS))
    floor = events.F32(settings.floor[0])
    k = events.F32(settings.k)
    target = max(events.MIN_LEARNED, settings.learn_s)
    centers = np.full(len(values), np.nan, dtype=events.F32)
    triggers = np.full(len(values), np.inf, dtype=events.F32)
    learned_mask = np.zeros(len(values), dtype=bool)
    starts = []
    learned = since_request = basis = 0
    ready = False
    center = np.nan
    ceiling = end = np.inf
    pending = active = None
    quiet = 0
    for i, value in enumerate(values):
        if active is None and pending is not None and i >= pending[0]:
            _, basis, count, (center, spread, _, hi) = pending
            margin = events.F32(k * spread)
            ceiling = max(events.F32(hi + margin), floor)
            end = max(events.F32(hi + events.F32(0.5) * margin),
                      events.F32(events.OFF_FLOOR_RATIO * floor))
            pending = None
            ready = settings.enabled and basis >= target and count >= events.MIN_LEARNED

        centers[i] = center
        if ready:
            triggers[i] = ceiling
        if active is not None:
            quiet = quiet + 1 if value <= end else 0
            if quiet >= settings.post_s or i + 1 - active >= settings.max_s:
                active = None
            continue
        if ready and value > ceiling:
            active, quiet = i, 0
            starts.append(i)
            continue
        if (ready and settings.fixed) or not np.isfinite(value) or (ready and value > end):
            continue

        ring.append(value)
        learned_mask[i] = True
        learned += 1
        since_request += 1
        if pending is None and (since_request >= events.RECOMPUTE_EVERY
                                or (not ready and learned >= target > basis)):
            pending = (i + events.APPLY_DELAY, learned, len(ring),
                       events.band_stats(ring, settings.quantile))
            since_request = 0
    return BandReplay(centers, triggers, learned_mask, starts)


def trend_scores(residuals: np.ndarray) -> dict[str, np.ndarray]:
    """Scores from fixed-reference residuals, plus a running-mean Page-Hinkley comparator.

    Mann-Kendall is reported as a rolling ordinal trend statistic without an independence
    assumption or a significance test. All four outputs use observations available at time i.
    """
    ewma = cusum = page_mean = page_sum = page_min = tau = 0.0
    weight = 1 - 2 ** (-1 / EWMA_HALF_LIFE_S)
    scores = {name: np.zeros(len(residuals)) for name in MIN_LIMITS}
    bucket_values = deque(maxlen=MK_BUCKETS)
    earlier, later = np.triu_indices(MK_BUCKETS, k=1)

    for i, value in enumerate(residuals):
        ewma += weight * (value - ewma)
        cusum = max(0.0, cusum + value - CUSUM_ALLOWANCE)
        page_mean += (value - page_mean) / (i + 1)
        page_sum += value - page_mean - PAGE_HINKLEY_ALLOWANCE
        page_min = min(page_sum, page_min)

        if (i + 1) % MK_BUCKET_S == 0:
            bucket_values.append(np.median(residuals[i + 1 - MK_BUCKET_S:i + 1]))
            if len(bucket_values) == MK_BUCKETS:
                buckets = np.array(bucket_values)
                differences = np.sign(buckets[later] - buckets[earlier])
                distinct = int(np.count_nonzero(differences))
                tau = float(np.sum(differences) / np.sqrt(len(earlier) * distinct)) if distinct else 0.0
        scores["ewma"][i] = ewma
        scores["cusum"][i] = cusum
        scores["page_hinkley"][i] = page_sum - page_min
        scores["mann_kendall"][i] = tau
    return scores


def _delay_from_starts(starts: list[int], onset: int) -> int | None:
    return next((int(i) + 1 - onset for i in starts if i >= onset), None)


def _delay_from_flags(flags: np.ndarray, onset: int) -> int | None:
    indices = np.flatnonzero(flags[onset:])
    return int(indices[0] + 1) if len(indices) else None


def _brief_alarm_record(delay: int | None, boundary_s: int | None) -> dict:
    return {
        "delay_s": delay,
        "lead_to_25pct_boundary_s": None if delay is None or boundary_s is None else boundary_s - delay,
    }


def _quiet_record(count: int, duration: int) -> dict:
    return {"starts": count, "starts_per_hour": count * 3600 / duration}


def drift_experiment(rms: np.ndarray) -> dict:
    """Use a held-out healthy RMS trace as the carrier of a deterministic 3 h drift sweep."""
    rms = np.asarray(rms, dtype=np.float64)
    if rms.ndim != 1 or len(rms) <= LEARN_S or not np.isfinite(rms).all() or (rms < 0).any():
        raise ValueError(f"Need more than {LEARN_S} consecutive, finite, nonnegative RMS windows")
    observed_tail = rms[LEARN_S:]
    center, spread, _, _ = events.band_stats(rms[:REFERENCE_S], events.Settings().quantile)
    if center <= 0:
        raise ValueError("A positive healthy RMS center is required for relative drift")
    scale = max(float(spread), float(center) * 0.0001)
    healthy_trends = trend_scores((rms - center) / scale)
    limits = {
        name: max(MIN_LIMITS[name], float(np.max(scores[REFERENCE_S:LEARN_S])))
        for name, scores in healthy_trends.items()
    }
    quiet_trends = {}
    for name, scores in healthy_trends.items():
        above = scores > limits[name]
        starts = above[1:] & ~above[:-1]
        quiet_trends[name] = _quiet_record(int(np.count_nonzero(starts[LEARN_S - 1:])),
                                          len(observed_tail))

    quiet_bands = []
    trend_rows = []
    band_rows = []
    seconds = np.arange(1, DRIFT_S + 1)
    background = np.resize(observed_tail, DRIFT_S)
    for rate in RATES_PER_HOUR:
        added = center * rate * (seconds / 3600)
        injected = np.r_[rms[:LEARN_S], background + added]
        boundary_s = int(np.ceil(DRIFT_BOUNDARY * 3600 / rate))
        scores = trend_scores((injected - center) / scale)
        trend_rows.append({
            "rate_ref_per_hour": rate,
            "boundary_s": boundary_s,
            "warnings": {
                name: _brief_alarm_record(_delay_from_flags(values > limits[name], LEARN_S), boundary_s)
                for name, values in scores.items()
            },
        })

        for floor in (events.Settings().floor[0], 0.0):
            for horizon in (None, *HORIZONS_S):
                settings = events.Settings(k=3.0, learn_s=LEARN_S, drop=False,
                                           fixed=horizon is None, horizon_s=horizon or LEARN_S,
                                           floor=(floor, *events.Settings().floor[1:]))
                if rate == RATES_PER_HOUR[0]:
                    healthy = replay_rms_band(rms, settings)
                    starts = sum(i >= LEARN_S for i in healthy.starts)
                    quiet_bands.append({
                        "floor_m_s2": floor,
                        "horizon_s": horizon,
                        **_quiet_record(starts, len(observed_tail)),
                    })
                replay = replay_rms_band(injected, settings)
                absorbed = float((replay.center[-1] - replay.center[LEARN_S - 1]) / added[-1])
                band_rows.append({
                    "rate_ref_per_hour": rate,
                    "boundary_s": boundary_s,
                    "floor_m_s2": floor,
                    "horizon_s": horizon,
                    **_brief_alarm_record(_delay_from_starts(replay.starts, LEARN_S), boundary_s),
                    "ending_center_gain_fraction": absorbed,
                    "fraction_of_injected_windows_learned": float(np.mean(replay.learned[LEARN_S:])),
                    "ending_trigger_m_s2": float(replay.trigger[-1]),
                })

    return {
        "settings": {
            "reference_s": REFERENCE_S,
            "band_warmup_and_trend_calibration_end_s": LEARN_S,
            "drift_duration_s": DRIFT_S,
            "boundary_ref_increase": DRIFT_BOUNDARY,
            "reference_center_m_s2": float(center),
            "reference_scale_m_s2": scale,
            "trend_limits": limits,
            "ewma_half_life_s": EWMA_HALF_LIFE_S,
            "cusum_allowance": CUSUM_ALLOWANCE,
            "page_hinkley_allowance": PAGE_HINKLEY_ALLOWANCE,
            "mann_kendall_bucket_s": MK_BUCKET_S,
            "mann_kendall_buckets": MK_BUCKETS,
            "model": "Stage A upper X-RMS only, one-second windows; no fast peak, drops or other axes",
            "method": "Train on genuine healthy prefix; replay its separate tail once for quiet "
                      "exposure. Tile only that held-out tail for the drift experiment and add a "
                      "linear feature-level ramp. The 25% boundary is an illustrative benchmark.",
        },
        "quiet": {"seconds": len(observed_tail), "trends": quiet_trends, "bands": quiet_bands},
        "fixed_reference": trend_rows,
        "band_sweep": band_rows,
    }
