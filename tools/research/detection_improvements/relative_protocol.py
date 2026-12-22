"""Who learns from whom: the evaluation items of the relative alarming study.

An item is (cycle, reference cycles). The reference cycles are always
healthy cycles that the node could have seen at commissioning, and never the
cycle itself. `part` is "tune" or "test" of the committed split.

Paderborn (CC BY-NC)  reference = K001 of the same condition: measurements
            1-5 for the tune part (cycles: K001 6-10, KA04 and KI18 1-10),
            1-10 for the test part (cycles: all three bearings 11-20).
            Models "same machine position, bearing replaced".
Ottawa      reference = healthy bearing, same speed profile: the other tune
            trial for the tune part (one cycle), trials 1-2 for trial 3.
UORED own   a record is cut into 4 sub-windows of 2.5 s. Reference = the
            first three sub-windows of the bearing's own healthy record
            (not independent cycles); cycles: its fourth healthy sub-window
            and the four sub-windows of its developing and faulty records.
UORED pop   whole records. Reference = the healthy records of the other
            tune bearings (tune part) or of all 12 tune bearings (test part):
            a population reference of the rig.
CWRU        test only. Reference = the first three sub-windows of the
            normal file 98; cycles: its fourth and the four of each faulty file.
"""
import pickle


def load(path):
    with open(path, "rb") as f:
        return pickle.load(f)


def number(c):
    return int(c["bearing"].split("_")[1])


def paderborn(cycles, part, learn=None, reference_condition=None):
    """learn: measurement numbers of K001 used as reference (default as in
    the module text). reference_condition: {cycle condition: reference
    condition} for the operating-state test."""
    c = [x for x in cycles if x["dataset"] == "Paderborn"]
    learn = learn or (range(1, 6) if part == "tune" else range(1, 11))
    for x in c:
        m = int(x["measurement"])
        if x["split"] != part or (part == "tune" and x["bearing"] == "K001" and m <= 5):
            continue
        cond = (reference_condition or {}).get(x["condition"], x["condition"])
        ref = [r for r in c if r["bearing"] == "K001" and r["condition"] == cond
               and int(r["measurement"]) in learn]
        yield x, ref


def ottawa(cycles, part):
    c = [x for x in cycles if x["dataset"] == "Ottawa"]
    for x in c:
        if x["split"] != part:
            continue
        t = int(x["measurement"])
        trials = {1: (2,), 2: (1,), 3: (1, 2)}[t]
        ref = [r for r in c if r["bearing"] == "H" and r["condition"] == x["condition"]
               and int(r["measurement"]) in trials]
        yield x, ref


def uored_own(cycles, part):
    c = [x for x in cycles if x["dataset"] == "UORED" and x["sub"] is not None]
    for x in c:
        if x["split"] != part or (x["fault_type"] == "healthy" and x["sub"] < 3):
            continue
        ref = [r for r in c if r["fault_type"] == "healthy" and number(r) == number(x)
               and r["sub"] < 3]
        yield x, ref


def uored_population(cycles, part):
    c = [x for x in cycles if x["dataset"] == "UORED" and x["sub"] is None]
    healthy = [r for r in c if r["fault_type"] == "healthy" and r["split"] == "tune"]
    for x in c:
        if x["split"] == part:
            yield x, [r for r in healthy if number(r) != number(x)]


def cwru(cycles, part):
    if part != "test":
        return
    c = [x for x in cycles if x["dataset"] == "CWRU" and x["sub"] is not None]
    ref = [r for r in c if r["fault_type"] == "healthy" and r["sub"] < 3]
    for x in c:
        if not (x["fault_type"] == "healthy" and x["sub"] < 3):
            yield x, ref


PROTOCOLS = {"Paderborn": paderborn, "Ottawa": ottawa, "UORED own": uored_own,
             "UORED pop": uored_population, "CWRU": cwru}
MAIN = ("Paderborn", "Ottawa", "UORED own", "CWRU")     # one protocol per data set


def items(cycles, name, part):
    return list(PROTOCOLS[name](cycles, part))
