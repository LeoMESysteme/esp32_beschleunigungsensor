#!/usr/bin/env python3
"""Draw which firmware module uses which other one, from the #include lines in main/ and components/wifi.

Only the order of the modules is set by hand (LAYERS). A new module, a removed one or a new dependency shows up by itself; a
module without a layer stops the script. The page that explains the figure is docs/firmware/modularitaet.md.

    python scripts/generate_module_map.py
"""

import re
from pathlib import Path

from generate_performance_charts import ASSETS, Chart

ROOT = Path(__file__).resolve().parents[1]
LAYERS = (  # from the top of the firmware down to what everything may use
    ("Start", "s7", ("main",)),
    ("Shell", "s4", ("shell", "shell_commands", "setup_service", "shadow_settings")),
    ("Storage", "s5", ("node_store", "setup_changes", "setting_commands", "stored_settings", "setup_validation", "presets", "settings_slots", "recording_store")),
    ("Data port", "s6", ("data_stream", "raw_stream", "gsvmulti_stream", "frame_builder")),
    (
        "Signal chain",
        "deep",
        ("acquisition", "iis3dwb", "xyz_capture", "processing", "spectrum", "band_values", "monitor", "monitor_learned_set"),
    ),
    (
        "Cycle result",
        "s1",
        ("interval_mode", "shadow_cycle", "bearing_vote", "cycle_record", "cycle_bearing", "cycle", "bearing_reference", "bearing", "bearing_rules", "health_trend", "envelope", "signal_check", "welch"),
    ),
    ("Connections", "s3", ("usb_cdc", "tcp_port", "wifi_station")),
    ("Basics", "other", (
            "transport", "frames", "machine_frame", "command_queue", "device_identity", "gsvmulti_format", "echo",
            "wifi_arguments", "impact_rhythm", "impact_rule", "pulse_track", "moments", "resampler", "resampler_taps", "dsp_dot", "real_fft", "large_vector",
        )),
)


def read():
    """(lines per module, {(user, used): True when the header needs it})."""
    files = [p for folder in ("main", "components/wifi") for p in sorted((ROOT / folder).rglob("*.[ch]pp"))]
    names = {p.stem for p in files}
    lines, uses = dict.fromkeys(names, 0), {}
    for path in files:
        text = path.read_text(encoding="utf-8")
        lines[path.stem] += len(text.splitlines())
        for used in re.findall(r'#include "(\w+)\.hpp"', text):
            if used in names and used != path.stem:
                uses[path.stem, used] = uses.get((path.stem, used), False) or path.suffix == ".hpp"
    placed = [m for _, _, modules in LAYERS for m in modules]
    if sorted(placed) != sorted(names):
        raise SystemExit(f"LAYERS does not match the sources: {sorted(set(placed) ^ names)}")
    return lines, uses, placed


def main():
    lines, uses, order = read()
    place = {m: i for i, m in enumerate(order)}
    back = sorted((user, used) for user, used in uses if place[used] < place[user])
    cell, x0, y0 = 16, 262, 128
    size = cell * len(order)
    chart = Chart(
        max(880, x0 + size + 150),
        y0 + size + 74,
        "Which module uses which",
        f"Dependency matrix of the {len(order)} firmware modules from their include lines, {len(uses)} dependencies. "
        "A mark in a row says that this module uses the module of the column. Marks right of the diagonal point to a lower "
        "layer. Marks left of it point back: " + ", ".join(f"{a} uses {b}" for a, b in back) + ".",
    )
    chart.heading(
        f"{len(order)} modules, {len(uses)} dependencies, {len(back)} of them point back up",
        "A row uses the modules of its marked columns. Read from the #include lines of the firmware.",
    )
    chart.text(24, y0 - 12, "Module", size=12, cls="ink2")
    chart.text(x0, y0 - 28, "uses module number", size=12, cls="ink2")
    chart.text(x0 + size + 18, y0 - 12, "Lines of code", size=12, cls="ink2")
    longest = max(lines.values())
    row = 0
    for layer, cls, modules in LAYERS:
        top, height = y0 + row * cell, len(modules) * cell
        chart.rect(24, top + 1, 4, height - 2, cls)
        chart.rect(x0 + row * cell, top, height, height, "track")
        for module in modules:
            y = y0 + row * cell
            chart.line(x0, y, x0 + size, y, "grid")
            chart.line(x0 + row * cell, y0, x0 + row * cell, y0 + size, "grid")
            chart.text(36, y + 12, module, size=13, weight=600)
            chart.text(x0 - 10, y + 12, str(row + 1), size=12, cls="ink2", anchor="end")
            chart.text(x0 + (row + 0.5) * cell, y0 - 10, str(row + 1), size=11, cls="ink2", anchor="middle")
            for used, column in place.items():
                if (module, used) in uses:
                    mark = "s2" if column < row else "s1"
                    chart.rect(x0 + column * cell + 4, y + 4, cell - 8, cell - 8, mark)
            chart.text(x0 + (row + 0.5) * cell, y + 12, "·", size=13, cls="ink2", anchor="middle")
            bar = x0 + size + 18
            chart.rect(bar, y + 4, max(2, 84 * lines[module] / longest), cell - 8, "other")
            chart.text(bar + 84 * lines[module] / longest + 6, y + 12, str(lines[module]), size=11, cls="ink2")
            row += 1
    chart.line(x0, y0 + size, x0 + size, y0 + size, "grid")
    chart.line(x0 + size, y0, x0 + size, y0 + size, "grid")
    x = 24
    for layer, cls, _ in LAYERS:
        x = chart.swatch(x, y0 + size + 30, cls, layer)
    x = chart.swatch(24, y0 + size + 54, "s1", "uses a module below it or beside it")
    chart.swatch(x, y0 + size + 54, "s2", "uses a module above it: the two cannot be built or tested apart")
    chart.save("module-map.svg")
    print(f"Wrote module-map.svg: {len(uses)} dependencies, back: {back}")


if __name__ == "__main__":
    main()
