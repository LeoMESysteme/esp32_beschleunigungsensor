"""Rule-level variants of analysis.indicators() for the detection study.

indicators_r2() works on the envelope order spectrum alone, like the package
R rules of contract.md. With every option at its default it returns exactly
what analysis.indicators() returns (test_rules.py proves it on synthetic
spectra, rules_score.py on every cached record and simulated window).

Options (all off by default):

notch           Whole-order notch for components with a `whole` warning of
                analysis.geometry_warnings(): their line search skips the
                shaft line on a whole order inside their window. The pattern
                rules still read the unmasked spectrum.
                  "window"  prototype of real_data.indicators_notched(): all
                            bins within w = 2/rev of the whole order.
                  "exact"   only when the largest bin within w of the whole
                            order lies within notch_snap/rev of it (a line of
                            the shaft sits exactly there when the speed is
                            exact). The mask is the measured line: from that
                            bin down both skirts to the first rise, and at
                            least the bins within w of it.
notch_keep_comb A component that the shaft comb owns on the unmasked spectrum
                keeps that owner; the notch and the fixed lines then apply
                only to components the comb does not explain (False: to
                every component).
fixed_orders    Orders of lines that are fixed in Hz (mains harmonics, lines
                learned at commissioning), already divided by the shaft rate
                of this cycle. Every line search skips such a line the same
                way as "exact" does, within fixed_snap/rev.
shaft_cage      Shaft +- cage family: a line at k +- the measured cage line
                belongs to the shaft when the family is present around it.
                  "mirror"     the mirrored line k -+ cage and both
                               neighbours one order away, all >= COMB_RATIO
                               of the line.
                  "neighbours" only the neighbours one order away.
                  "three"      neighbours and the family's lines at orders
                               1, 2, 3 on the same side.
sideband_range  Largest sideband step of the sideband rule (package R: 4).
second_db       A race (BPFO, BPFI) is a suspect only when its line at twice
                the order has at least this contrast in dB (None: off).
ball_both_db    The rolling element is a suspect only when its lines at one
                and at two times the spin order both have at least this
                contrast in dB (None: off).
suspect_db      Contrast that raises a suspect (package R: 16 dB).
fold            Sideband rule: a lower sideband beyond order 0 is looked for at
                its mirror image |carrier - n| (the envelope spectrum of a
                real signal folds at 0). False: package R.
minor_ratio     A suspect whose line is below this share of the largest
                suspect line is not reported (None: off).
one_sided       Sideband rule without the mirrored sideband when the carrier
                is at least as high as the line itself (False: package R).

A dict passed as detail receives the per-component lines and the owners.
"""
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"order_analysis"))

import numpy as np                                                   # noqa: E402
from analysis import (COMB_RATIO, COMPLETE_RATIO, EVIDENCE_DB, HARMONICS, SHAFT,       # noqa: E402
                      SHAFT_SPACINGS, SUSPECT_DB, geometry_warnings, line, spacing)

FAMILY = "shaft"    # the shaft +- cage family is shaft content: same owner as the comb
# Options the study recommends (results/rules_findings.md). The mains
# harmonics are added per cycle with mains_orders() at constant speed.
RECOMMENDED = dict(notch="exact", notch_snap=.5, notch_keep_comb=True, fold=True)


def notch_keys(geometry):
    """Components with a `whole` warning; "2xBSF" for twice the spin order."""
    return {w["component"] for w in geometry_warnings(geometry) if w["kind"] == "whole"}


def measured_line(envelope, rev, centre, snap):
    """Bins of the line at order `centre`, or an empty array.

    The line is the largest bin within w = 2/rev of the centre. It counts
    only when it lies within snap/rev of the centre (snap None: always). Its
    bins are the top, the two bins on either side (the main lobe of the Hann
    window) and each skirt down to the first rise."""
    n = len(envelope)
    c = centre*rev
    lo, hi = max(1, math.ceil(c-2)), min(n-1, math.floor(c+2))
    if hi < lo:
        return np.empty(0, int)
    top = lo + int(np.argmax(envelope[lo:hi+1]))
    if snap is not None and abs(top-c) > snap + 1e-9:
        return np.empty(0, int)
    a = top
    while a > 1 and (top-a < 2 or envelope[a-1] < envelope[a]):
        a -= 1
    b = top
    while b < n-1 and (b-top < 2 or envelope[b+1] < envelope[b]):
        b += 1
    return np.arange(a, b+1)


def masked(envelope, axis, rev, order, whole, notch_snap, fixed_orders, fixed_snap):
    """The envelope for the line search of `order` without shaft lines on
    whole orders (whole: None, "window" or "exact") and without the given
    fixed lines. Only bins inside the search window change, so the floor of
    the contrast keeps its values."""
    half = max(.025*order, .65/rev)
    inside = abs(axis-order) <= half
    hit = np.zeros(len(envelope), bool)
    if whole == "window":
        k = np.round(axis)
        hit |= (k >= 1) & (abs(axis-k) <= 2/rev)
    elif whole == "exact":
        for k in range(max(1, math.ceil(order-half-2/rev)), math.floor(order+half+2/rev)+1):
            hit[measured_line(envelope, rev, k, notch_snap)] = True
    for f in fixed_orders:
        if abs(f-order) <= half + 2/rev:
            hit[measured_line(envelope, rev, f, fixed_snap)] = True
    hit &= inside
    if not hit.any():
        return envelope
    out = envelope.copy()
    out[hit] = 0
    return out


def contrast(envelope, axis, rev, order, search=None):
    """analysis.contrast() with the line searched in `search` (default: the
    envelope) and the floor taken from the unmasked envelope."""
    half = max(.025*order, .65/rev)
    peak, at = line(envelope if search is None else search, axis, order, half)
    distance = abs(axis-order)
    side = (distance > half+2/rev) & (distance < half+1.5) & (axis > .1)
    floor = max(1e-8, float(np.median(envelope[side]))) if side.any() else 1e-8
    return dict(at=at, peak=peak, score_db=20*math.log10(max(peak, floor)/floor))


def family_owner(envelope, axis, rev, c, cage_at, mode):
    """True when the line of c belongs to the shaft +- cage family."""
    w = 2/rev
    for sign in (1, -1):
        k = math.floor(c["at"] - sign*cage_at + .5)
        if k < 1 or abs(c["at"] - (k + sign*cage_at)) > w:
            continue
        need = COMB_RATIO*c["peak"]
        offset = c["at"] - k
        near = [line(envelope, axis, c["at"]+1, w)[0]]
        if k >= 2:
            near.append(line(envelope, axis, c["at"]-1, w)[0])
        if min(near) < need:
            continue
        if mode == "neighbours":
            return True
        if mode == "mirror" and line(envelope, axis, k-offset, w)[0] >= need:
            return True
        if mode == "three" and min(line(envelope, axis, m+offset, w)[0] for m in (1, 2, 3)) >= need:
            return True
    return False


def explain(envelope, axis, rev, found, shaft_cage="off", sideband_range=4,
            suspect_db=SUSPECT_DB, one_sided=False, fold=False):
    """analysis.explain() with the optional rules. See there for the four
    package R patterns; the family rule runs after the shaft comb."""
    suspects = {key: c for key, c in found.items() if c["score_db"] >= suspect_db}
    owners = {}
    combs = {key: spacing(envelope, axis, rev, f["order"]) for key, f in found.items()}
    for key, c in found.items():
        if c["score_db"] < EVIDENCE_DB:
            continue
        for other, f in sorted(found.items(), key=lambda item: item[1]["order"]):
            s, lines = combs[other]
            k = math.floor(c["at"]/s + .5)
            if (f["order"] >= c["order"] or k < 2 or abs(c["at"]-k*s) > 2/rev
                    or min(lines) < COMB_RATIO*c["peak"]):
                continue
            if min(line(envelope, axis, c["at"]-s, 2/rev)[0],
                   line(envelope, axis, c["at"]+s, 2/rev)[0]) >= COMB_RATIO*c["peak"]:
                owners[key] = other
                break
    for s in SHAFT_SPACINGS:
        lines = [line(envelope, axis, m*s, 2/rev)[0] for m in (1, 2, 3)]
        for key, c in found.items():
            k = math.floor(c["at"]/s + .5)
            if (key in owners or c["score_db"] < EVIDENCE_DB or k < 1 or abs(c["at"]-k*s) > 2/rev
                    or min(lines) < COMB_RATIO*c["peak"]):
                continue
            if min(line(envelope, axis, (k-1)*s, 2/rev)[0] if k >= 2 else math.inf,
                   line(envelope, axis, (k+1)*s, 2/rev)[0]) >= COMB_RATIO*c["peak"]:
                owners[key] = SHAFT

    # Shaft +- cage family. Its first line is the cage line itself, so the
    # cage needs evidence; the cage line is never owned here.
    if shaft_cage != "off" and found["FTF"]["score_db"] >= EVIDENCE_DB:
        cage_at = found["FTF"]["at"]
        for key, c in found.items():
            if key == "FTF" or key in owners or c["score_db"] < EVIDENCE_DB:
                continue
            if family_owner(envelope, axis, rev, c, cage_at, shaft_cage):
                owners[key] = FAMILY

    cage, cage_lines = combs["FTF"]
    heads = [("BPFO", 1.), ("BPFI", 1.), ("BSF", cage)]
    steps = [n for n in range(-sideband_range, sideband_range+1) if n]
    candidates = []
    for rank, (head, step) in enumerate(heads):
        if head in owners or found[head]["score_db"] < EVIDENCE_DB:
            continue
        for key, c in suspects.items():
            if key in owners or key == head:
                continue
            best = 0.
            for at, peak in found[head]["carriers"]:
                for n in steps:
                    target = abs(at+n*step) if fold else at+n*step
                    if (peak >= COMB_RATIO*c["peak"] and abs(c["at"]-target) <= 2/rev
                            and (line(envelope, axis, at-n*step, 2/rev)[0] >= COMB_RATIO*c["peak"]
                                 or one_sided and peak >= c["peak"])):
                        best = max(best, peak)
            if best:
                candidates.append((-best, rank, list(found).index(key), key, head))
    for *_, key, head in sorted(candidates):
        if key not in owners and head not in owners:
            owners[key] = head

    ball = found["BSF"]
    if ("FTF" in suspects and ball["score_db"] >= EVIDENCE_DB and "BSF" not in owners
            and "FTF" not in owners):
        sidebands = any(min(line(envelope, axis, at-cage, 2/rev)[0],
                            line(envelope, axis, at+cage, 2/rev)[0]) >= COMB_RATIO/2*peak
                        for at, peak in ball["carriers"][:2] if peak >= COMB_RATIO*ball["peak"])
        if sidebands and min(cage_lines[1:]) < COMPLETE_RATIO*cage_lines[0]:
            owners["FTF"] = "BSF"
    return owners


def indicators_r2(envelope, rev, nominal, geometry=None, notch="off", notch_snap=.5,
                  shaft_cage="off", fixed_orders=(), fixed_snap=1., sideband_range=4,
                  second_db=None, ball_both_db=None, suspect_db=SUSPECT_DB, one_sided=False,
                  notch_keep_comb=False, fold=False, minor_ratio=None, repaired=0,
                  owners_out=None, detail=None):
    """Score, confidence and suspect per component; see the module text.

    geometry is needed for the notch only (which components have a `whole`
    warning). All options off: identical to analysis.indicators()."""
    if notch not in ("off", "window", "exact"):
        raise ValueError("notch is off, window or exact")
    if shaft_cage not in ("off", "mirror", "neighbours", "three"):
        raise ValueError("shaft_cage is off, mirror, neighbours or three")
    if notch != "off" and geometry is None:
        raise ValueError("The notch needs the geometry")
    envelope = np.asarray(envelope, float)
    axis = np.arange(len(envelope))/rev
    fixed_orders = tuple(fixed_orders)

    def measure(flagged, fixed, kept=()):
        def score(key, order):
            whole = notch if key in flagged else None
            if key.replace("2x", "") in kept or (whole is None and not fixed):
                return contrast(envelope, axis, rev, order)
            return contrast(envelope, axis, rev, order,
                            masked(envelope, axis, rev, order, whole, notch_snap,
                                   fixed, fixed_snap))

        def harmonic(key, m):
            # Twice the spin order has its own warning.
            return "2xBSF" if key == "BSF" and m == 2 else key

        found = {key: dict(order=order, **score(key, order)) for key, order in nominal.items()}
        for key, c in found.items():
            c["carriers"] = [(c["at"], c["peak"])] + [
                (h["at"], h["peak"]) for h in (score(harmonic(key, m), m*c["order"])
                                               for m in range(2, HARMONICS.get(key, 0)+1))]
        second = {key: score(key, 2*found[key]["order"])["score_db"]
                  for key in ("BPFO", "BPFI")} if second_db is not None else {}
        ball = found["BSF"]
        twice = score(harmonic("BSF", 2), 2*ball["order"])
        weaker = min(twice["score_db"], ball["score_db"])
        if twice["score_db"] > ball["score_db"]:
            ball.update(twice)
        owners = explain(envelope, axis, rev, found, shaft_cage, sideband_range, suspect_db,
                         one_sided, fold)
        return found, owners, second, weaker

    flagged = notch_keys(geometry) if notch != "off" else set()
    kept = set()
    if (flagged or fixed_orders) and notch_keep_comb:
        # First pass on the unmasked spectrum: a component that the shaft comb
        # owns there stays with the shaft and is not searched again.
        kept = {key for key, owner in measure(set(), ())[1].items() if owner == SHAFT}
    found, owners, second, weaker = measure(flagged, fixed_orders, kept)
    if owners_out is not None:
        owners_out.update(owners)
    final = {key: c["score_db"] for key, c in found.items()}
    for member in owners:
        top = member
        while top in owners:
            top = owners[top]
        if top != SHAFT:
            final[top] = max(final[top], found[member]["score_db"])
    scored = {}
    for key, s in final.items():
        mine = key not in owners
        if mine and key in second and second[key] < second_db:
            mine = False
        if key == "BSF" and ball_both_db is not None and weaker < ball_both_db:
            mine = False
        strength = min(1., max(0., (s-EVIDENCE_DB)/16)) * (.75 if repaired else 1) * mine
        scored[key] = dict(score_db=round(s, 3), confidence=round(strength, 3),
                           suspect=bool(mine and s >= suspect_db))
    if minor_ratio is not None:
        top = max((found[key]["peak"] for key, c in scored.items() if c["suspect"]), default=0.)
        for key, c in scored.items():
            if c["suspect"] and found[key]["peak"] < minor_ratio*top:
                c.update(suspect=False, confidence=0.)
    if detail is not None:
        detail.update(found={k: dict(at=c["at"], peak=c["peak"], score_db=c["score_db"])
                             for k, c in found.items()}, owners=dict(owners), second=second)
    return scored


def mains_orders(mains_hz, rate_hz, top_order):
    """Orders of the mains harmonics up to top_order at a shaft rate in Hz."""
    return [m*mains_hz/rate_hz for m in range(1, int(top_order*rate_hz/mains_hz)+1)]


def lines_hz(envelope, rev, rate_hz, db=SUSPECT_DB):
    """Frequencies in Hz of the envelope lines with a contrast of at least db
    against the local median floor (as contrast() takes it, around the bin)."""
    envelope = np.asarray(envelope, float)
    axis = np.arange(len(envelope))/rev
    out = []
    for i in range(max(2, int(.1*rev)+1), len(envelope)-2):
        if envelope[i] < envelope[i-2:i+3].max():
            continue
        distance = abs(axis-axis[i])
        side = (distance > 4/rev) & (distance < 1.5) & (axis > .1)
        floor = max(1e-8, float(np.median(envelope[side])))
        if 20*math.log10(max(envelope[i], floor)/floor) >= db:
            out.append(axis[i]*rate_hz)
    return out


def learn_lines(cycles, db=SUSPECT_DB, share=.5):
    """Lines of a machine with a healthy bearing, from commissioning cycles.

    cycles is a list of (envelope, rev, rate_hz). A line is learned when at
    least `share` of the cycles have a line of db or more within one spectrum
    step of it. Returns the frequencies in Hz. With one constant speed a line
    fixed in Hz and one fixed in orders cannot be told apart; both are
    learned as Hz."""
    found = []      # (hz, cycle)
    steps = []
    for n, (envelope, rev, rate_hz) in enumerate(cycles):
        steps.append(rate_hz/rev)
        found += [(f, n) for f in lines_hz(envelope, rev, rate_hz, db)]
    if not found:
        return []
    found.sort()
    step = max(steps)
    learned, group = [], [found[0]]
    for item in found[1:] + [(math.inf, -1)]:
        if item[0] - group[-1][0] <= step:
            group.append(item)
            continue
        if len({n for _, n in group}) >= share*len(cycles):
            learned.append(float(np.median([f for f, _ in group])))
        group = [item]
    return learned
