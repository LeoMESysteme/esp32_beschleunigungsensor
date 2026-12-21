"""Relative alarming: compare a cycle with the learned healthy level of the
same bearing and operating state, and combine that with the package R pattern.

Pure functions, NumPy only. Nothing here changes the envelope order spectrum
or the package R rules: `components()` at its defaults returns exactly the
scores and suspects of `analysis.indicators()`, plus the line amplitude that
the reference needs.

Two-step verdict
    rise      "something changed": a component's feature stands above its
              learned healthy level by at least the threshold.
    pattern   "which part": the package R rules name the component (its line
              is not owned by a comb, the shaft comb, a sideband head or a
              modulation).

What the node stores per operating state (speed band) and axis, see
`pack_reference`:
    header      4 bytes  learned cycles (u8), state id (u8), feature count (u16)
    band level  4 bytes  mean (i16) and spread (u16) in 0.01 dB
    per component and stored feature
                4 bytes  mean (i16) and spread (u16, standard deviation) in 0.01 dB
    Default: 4 + 4 + 4 components x 2 features (score_db, line_db) x 4 = 40 bytes,
    10 bytes per component. With line_db alone (enough for the frozen verdict):
    24 bytes.
    While learning, the node keeps a running sum and sum of squares per value
    (2 x f32 x 9 values = 72 bytes RAM, `update_reference`) and needs no list
    of cycles.

Features (all in dB, so that mean and spread are meaningful)
    score_db   the bearing/1 score: line over the local median floor, after
               the pattern transfers of package R
    own_db     the component's own line over its floor, before transfers
    line_db    the line amplitude itself, 20 log10(peak in g / 1 micro-g)
    floor_db   the local median floor, same unit (for diagnosis only)
"""
import math
from pathlib import Path
import struct
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent/"order_analysis"))
import analysis                     # noqa: E402

KEYS = ("BPFO", "BPFI", "BSF", "FTF")
FEATURES = ("score_db", "line_db")      # what the node stores by default
LINE_REF_G = 1e-6                       # line_db is relative to 1 micro-g

# Frozen candidate, chosen on the tune part only (see results/relative_findings.md).
# The same feature, mode and threshold with rule="rise" give the "changed" flag.
DEFAULTS = dict(rule="rise_and_pattern", feature="line_db", mode="z", threshold=2.5,
                spread_floor=2.0)

RULES = ("absolute", "rise", "rise_and_pattern", "rise_no_owner", "rise_or_absolute",
         "level_and_pattern", "any_rise_and_pattern")


# ---------------------------------------------------------------- features
def components(envelope, rev, nominal, repaired=0):
    """Package R indicators with the values a reference needs.

    Returns {component: dict(score_db, confidence, suspect, own_db, line_db,
    floor_db, at, owner)}. score_db, confidence and suspect equal
    analysis.indicators(envelope, rev, nominal, repaired). owner is the
    pattern owner of the component's line or None.
    """
    envelope = np.asarray(envelope, float)
    axis = np.arange(len(envelope))/rev
    found = {key: dict(order=order, **analysis.contrast(envelope, axis, rev, order))
             for key, order in nominal.items()}
    ball = found["BSF"]
    twice = analysis.contrast(envelope, axis, rev, 2*ball["order"])
    if twice["score_db"] > ball["score_db"]:
        ball.update(twice)
    owners = {}
    scored = analysis.indicators(envelope, rev, nominal, repaired, owners_out=owners)
    out = {}
    for key, c in found.items():
        peak = max(c["peak"], 1e-12)
        floor = peak/10**(c["score_db"]/20)
        out[key] = dict(scored[key], own_db=round(c["score_db"], 3),
                        line_db=round(20*math.log10(peak/LINE_REF_G), 3),
                        floor_db=round(20*math.log10(max(floor, 1e-12)/LINE_REF_G), 3),
                        at=c["at"], owner=owners.get(key))
    return out


# ---------------------------------------------------------------- reference
def learn_reference(score_list, features=FEATURES, levels=None):
    """Learn the healthy level from the cycles of one operating state.

    score_list: one {component: {feature: dB value}} per learning cycle, as
    components() returns it. levels: optionally the band level in dB of each
    learning cycle (20 log10 of the RMS in the envelope band), stored as
    "level". Returns
    {"n": cycles, "features": [...], component: {feature: (mean, spread)},
    "level": (mean, spread) or None}.
    The spread is the sample standard deviation (0 for a single cycle); the
    floor is applied when the reference is used, not here.
    """
    score_list = list(score_list)
    if not score_list:
        raise ValueError("Need at least one learning cycle")
    keys = [k for k in score_list[0] if k in KEYS] or list(score_list[0])
    ref = dict(n=len(score_list), features=list(features), level=None)
    if levels is not None:
        v = np.array([float(x) for x in levels])
        if len(v) != len(score_list) or not np.isfinite(v).all():
            raise ValueError("One band level per learning cycle")
        ref["level"] = (float(v.mean()), float(v.std(ddof=1)) if len(v) > 1 else 0.)
    for key in keys:
        ref[key] = {}
        for f in features:
            v = np.array([float(s[key][f]) for s in score_list])
            if not np.isfinite(v).all():
                raise ValueError("Learning cycle with a missing value")
            ref[key][f] = (float(v.mean()), float(v.std(ddof=1)) if len(v) > 1 else 0.)
    return ref


def update_reference(state, scores, features=FEATURES, level=None):
    """Running form for the node: state holds n, sum and sum of squares.
    Start with state=None. reference_of(state) gives the learn_reference()
    result without a list of cycles."""
    if state is None:
        state = dict(n=0, features=list(features), level=None if level is None else [0., 0.],
                     sums={k: {f: [0., 0.] for f in features} for k in scores if k in KEYS})
    state["n"] += 1
    if state["level"] is not None:
        state["level"][0] += float(level)
        state["level"][1] += float(level)**2
    for key, per in state["sums"].items():
        for f, acc in per.items():
            v = float(scores[key][f])
            acc[0] += v
            acc[1] += v*v
    return state


def reference_of(state):
    n = state["n"]

    def stats(s, ss):
        mean = s/n
        return mean, math.sqrt(max(0., (ss - n*mean*mean)/(n-1))) if n > 1 else 0.

    ref = dict(n=n, features=list(state["features"]),
               level=None if state["level"] is None else stats(*state["level"]))
    for key, per in state["sums"].items():
        ref[key] = {f: stats(s, ss) for f, (s, ss) in per.items()}
    return ref


def pack_reference(reference, state_id=0):
    """The bytes the node keeps in NVS for one operating state and axis:
    4 (header) + 4 (band level) + 4 x components x features bytes, 40 by
    default. A missing band level is stored as mean -327.68."""
    keys = [k for k in KEYS if k in reference]
    out = struct.pack("<BBH", min(255, reference["n"]), state_id, len(reference["features"]))
    level = reference.get("level") or (-327.68, 0.)
    out += struct.pack("<hH", int(round(max(-327.68, min(327.67, level[0]))*100)),
                       int(round(min(655.35, level[1])*100)))
    for key in keys:
        for f in reference["features"]:
            mean, spread = reference[key][f]
            out += struct.pack("<hH", int(round(max(-327.68, min(327.67, mean))*100)),
                               int(round(min(655.35, spread)*100)))
    return out


def unpack_reference(data, features=FEATURES):
    n, _state, count = struct.unpack_from("<BBH", data)
    if count != len(features):
        raise ValueError("Feature count does not match")
    mean, spread = struct.unpack_from("<hH", data, 4)
    ref, at = dict(n=n, features=list(features),
                   level=None if mean == -32768 else (mean/100, spread/100)), 8
    for key in KEYS:
        ref[key] = {}
        for f in features:
            mean, spread = struct.unpack_from("<hH", data, at)
            ref[key][f] = (mean/100, spread/100)
            at += 4
    return ref


# ---------------------------------------------------------------- rise
def rise(scores, reference, feature="line_db", mode="z", spread_floor=2.0):
    """Rise of every component over its learned level.

    mode "db": value - mean, in dB. mode "z": (value - mean) / s with
    s = max(spread, spread_floor) * sqrt(1 + 1/n), the prediction spread of
    one new cycle against a mean of n cycles. The floor keeps a reference
    that happened to be very steady, or has a single cycle (spread 0), from
    alarming on nothing.
    """
    n = max(1, reference["n"])
    out = {}
    for key in KEYS:
        if key not in reference or key not in scores:
            continue
        mean, spread = reference[key][feature]
        d = float(scores[key][feature]) - mean
        if mode == "z":
            d /= max(spread, spread_floor)*math.sqrt(1 + 1/n)
        elif mode != "db":
            raise ValueError("mode is db or z")
        out[key] = d
    return out


def level_rise(level_db, reference):
    """Rise of the band level over its learned mean in dB, or None."""
    if level_db is None or reference.get("level") is None:
        return None
    return float(level_db) - reference["level"][0]


def verdict(scores, reference, pattern_suspects=None, *, rule="rise_and_pattern",
            feature="line_db", mode="z", threshold=2.5, spread_floor=2.0,
            high_absolute_db=30.0, min_cycles=1, level_db=None, level_threshold=3.0):
    """Two-step verdict for one cycle.

    scores            {component: dict(score_db, suspect, owner, ...)} from
                      components()
    reference         from learn_reference(), or None while nothing is learned
    pattern_suspects  components the package R pattern names at its absolute
                      16 dB; default: those with suspect == True in scores
    level_db          band level of this cycle in dB, for the level rules
    rule
      absolute          package R as it is: pattern_suspects. The reference
                        is not used.
      rise              every component whose feature rose by the threshold
      rise_and_pattern  risen and named by the pattern
      rise_no_owner     risen and its line has no pattern owner (the relative
                        threshold replaces the absolute one)
      rise_or_absolute  named by the pattern and (risen or score_db at least
                        high_absolute_db)
      level_and_pattern the pattern's suspects, when the band level rose by
                        level_threshold dB over its learned mean
      any_rise_and_pattern  named by the pattern and (the component rose or
                        the band level rose)

    Returns dict(suspects, changed, rise, level_rise, rule, learned). changed
    is True when any component or the band level rose, whatever the pattern
    says ("something changed").
    Without a reference, or with fewer than min_cycles learned cycles, the
    verdict falls back to the absolute rule and learned is False.
    """
    if rule not in RULES:
        raise ValueError(f"rule is one of {RULES}")
    if pattern_suspects is None:
        pattern_suspects = [k for k in KEYS if k in scores and scores[k].get("suspect")]
    pattern = [k for k in KEYS if k in pattern_suspects]
    if rule == "absolute" or reference is None or reference["n"] < min_cycles:
        return dict(suspects=pattern, changed=None, rise={}, level_rise=None, rule="absolute",
                    learned=False if rule != "absolute" else reference is not None)
    r = rise(scores, reference, feature, mode, spread_floor)
    risen = [k for k in KEYS if k in r and r[k] >= threshold]
    lift = level_rise(level_db, reference)
    lifted = lift is not None and lift >= level_threshold
    if rule in ("level_and_pattern", "any_rise_and_pattern") and lift is None:
        raise ValueError("The level rules need level_db and a reference with a level")
    if rule == "level_and_pattern":
        suspects = pattern if lifted else []
    elif rule == "any_rise_and_pattern":
        suspects = [k for k in pattern if lifted or k in risen]
    elif rule == "rise":
        suspects = risen
    elif rule == "rise_and_pattern":
        suspects = [k for k in risen if k in pattern]
    elif rule == "rise_no_owner":
        suspects = [k for k in risen if scores[k].get("owner") is None]
    else:
        suspects = [k for k in pattern
                    if k in risen or scores[k]["score_db"] >= high_absolute_db]
    return dict(suspects=suspects, changed=bool(risen or lifted),
                rise={k: round(v, 3) for k, v in r.items()}, level_rise=lift, rule=rule,
                learned=True)


# ---------------------------------------------------------------- over cycles
def mean_scores(score_list, features=("score_db", "own_db", "line_db")):
    """Average the dB features of k cycles of one operating state. suspect and
    owner are taken by majority (more than half of the cycles)."""
    score_list = list(score_list)
    k = len(score_list)
    out = {}
    for key in score_list[0]:
        out[key] = {f: float(np.mean([s[key][f] for s in score_list]))
                    for f in features if f in score_list[0][key]}
        out[key]["suspect"] = sum(bool(s[key].get("suspect")) for s in score_list) > k/2
        owned = sum(s[key].get("owner") is not None for s in score_list) > k/2
        out[key]["owner"] = "pattern" if owned else None
    return out


def mean_spectrum(spectra, revs=None):
    """Average the envelope order spectra (amplitudes) of k cycles.

    revs: revolutions of each cycle (spectrum[i] is the line at order
    i / rev). Cycles with different revolutions are brought to the order
    axis of the shortest one by linear interpolation; a Hann line is four
    bins wide, so this costs it less than 1 dB. Returns (mean, rev), or the
    mean alone when revs is None (all spectra then need the same length).
    The node would keep a running mean on a fixed order grid.
    """
    spectra = [np.asarray(s, float) for s in spectra]
    if revs is None:
        if len({len(s) for s in spectra}) != 1:
            raise ValueError("Spectra of different length need revs")
        return np.mean(spectra, axis=0)
    rev = min(revs)
    top = min((len(s)-1)/r for s, r in zip(spectra, revs))
    axis = np.arange(int(math.floor(top*rev + 1e-9)) + 1)/rev
    return np.mean([np.interp(axis, np.arange(len(s))/r, s) for s, r in zip(spectra, revs)],
                   axis=0), rev


def votes(suspect_lists, need):
    """Components that are suspects in at least `need` of the cycles."""
    return [k for k in KEYS if sum(k in s for s in suspect_lists) >= need]


def cusum(values, allowance=3.0, limit=8.0):
    """One-sided CUSUM of a rise in dB over cycles. Returns the index of the
    first cycle at which the sum exceeds the limit, or None. allowance is
    the rise that counts as nothing (dB per cycle)."""
    s = 0.
    for i, v in enumerate(values):
        s = max(0., s + float(v) - allowance)
        if s > limit:
            return i
    return None


# ---------------------------------------------------------------- confidence
def fit_probability(rises, damaged, iterations=50):
    """Logistic map p = 1 / (1 + exp(-(a + b * rise))) fitted by Newton steps
    with a weak ridge. rises: the largest rise of a cycle; damaged: 0 or 1."""
    x = np.asarray(rises, float)
    y = np.asarray(damaged, float)
    a, b = 0., .1
    for _ in range(iterations):
        p = 1/(1 + np.exp(-np.clip(a + b*x, -30, 30)))
        w = p*(1-p) + 1e-9
        g = np.array([np.sum(p-y), np.sum((p-y)*x) + 1e-3*b])
        h = np.array([[np.sum(w), np.sum(w*x)], [np.sum(w*x), np.sum(w*x*x) + 1e-3]])
        step = np.linalg.solve(h, g)
        a, b = a - step[0], b - step[1]
    return float(a), float(b)


def probability(rise_db, a, b):
    return 1/(1 + math.exp(-max(-30., min(30., a + b*rise_db))))
