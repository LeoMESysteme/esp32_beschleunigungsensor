"""What the website contains and how it is ordered. The texts themselves stay in the Markdown pages."""

TITLE = "Vibration sensor node"

# Never on the site, whatever Git says: local notes, agent files and the design notes of single tools.
EXCLUDE = ("docs/lokal/", ".claude/", ".impeccable/", "CLAUDE.md", "AGENTS.md", "PRODUCT.md", "DESIGN.md")

# Navigation: group, then pages with the name they have on the site. A page that is missing here still gets built and
# lands under "More pages", so nothing disappears silently.
NAV = [
    ("Get started", [
        ("README.md", "Project overview"),
        ("docs/setup.md", "Set up the PC"),
        ("docs/hardware/anschlussbilder.md", "Wiring diagrams"),
        ("docs/hardware/verdrahtung.md", "Electrical checks"),
        ("docs/hardware/xiao-esp32s3-pinout.md", "XIAO pinout"),
        ("docs/quickstart.md", "Quickstart"),
        ("docs/live-view.md", "About the live view"),
        ("docs/glossar-fehlersuche.md", "Troubleshooting, glossary"),
    ]),
    ("Hardware", [
        ("hardware/v1/README.md", "Carrier Rev A"),
        ("hardware/v1/fit.md", "Enclosure fit"),
        ("hardware/v1/verification/README.md", "Verification"),
        ("hardware/v1/verification/wiring.md", "Wiring check"),
        ("hardware/v1/verification/signal-integrity.md", "Signal integrity"),
        ("hardware/v1/verification/spice.md", "SPICE simulation"),
        ("hardware/v1/verification/p4-sensoranschluss.md", "Sensor port P4 (German)"),
        ("docs/hardware/traegerplatine-anforderungen.md", "Requirements"),
        ("hardware/v1/verification/layout-study-esp32s3/layout-study.md", "Layout study"),
        ("hardware/v1/verification/outline-study/outline-study.md", "Outline study"),
        ("docs/referenz/quellen.md", "Manufacturer references"),
    ]),
    ("Firmware", [
        ("docs/firmware-tour.md", "About the firmware tour"),
        ("docs/firmware/erste-inbetriebnahme.md", "Firmware bring-up"),
        ("docs/firmware/datenpfad-und-verarbeitung.md", "Data path"),
        ("docs/config.md", "Configuration"),
        ("docs/usb-schnittstellen.md", "USB, shell and formats"),
        ("docs/wifi-tcp.md", "Wi-Fi and TCP"),
        ("docs/firmware/can-edge-protocol.md", "Protocol with CAN Edge"),
        ("docs/firmware/einsatzprofile.md", "Deployment profiles"),
        ("docs/xyz-setup.md", "XYZ setup page"),
        ("docs/xyz-setup-protocol.md", "Setup protocol"),
        ("docs/validation/xyz-setup.md", "Setup validation"),
        ("docs/firmware/modularitaet.md", "Module structure"),
        ("docs/firmware/ressourcen-und-optimierung.md", "Resources and latency"),
        ("docs/firmware/optimierungen.md", "Optimisation catalogue"),
        ("docs/firmware/gsvmulti.md", "GSVmulti"),
    ]),
    ("Fault detection", [
        ("docs/fault-detection.md", "How fault detection works"),
        ("docs/firmware/ereigniserkennung.md", "Event detection"),
        ("docs/firmware/baseline-v2-design.md", "Baseline v2"),
        ("docs/firmware/impact-threshold-explained.md", "Recurring impacts, explained"),
        ("docs/firmware/impact-threshold-study.md", "Impact threshold study"),
        ("docs/firmware/impact-rule-firmware.md", "Impact rule B in the firmware"),
        ("docs/research/stage-a-threshold.md", "Stage A threshold study"),
        ("docs/firmware/health-trend.md", "Health trend"),
        ("docs/firmware/envelope.md", "Envelope analysis"),
        ("docs/research/band-energy-shadow.md", "Frequency-band values"),
        ("docs/research/stage-c-prototype.md", "Stage C prototype"),
        ("docs/research/hybrid-lernset.md", "Learned set, explained"),
        ("docs/research/compact-learned-set.md", "Compact learned set"),
        ("docs/firmware/fehlererkennung-verbessern.md", "Improving fault detection"),
        ("docs/firmware/detection-architecture.md", "Detection architecture"),
        ("docs/research/detection-improvements.md", "Detection research report"),
    ]),
    ("Bearing diagnosis", [
        ("docs/bearing-diagnosis.md", "Bearing diagnosis at a glance"),
        ("docs/firmware/order-analysis-explained.md", "Order analysis, explained"),
        ("docs/firmware/order-analysis-design.md", "Order analysis design"),
        ("docs/firmware/bearing-core.md", "Bearing core in C++"),
        ("docs/research/real-bearing-data.md", "Real damaged bearings"),
        ("docs/research/factory-bearing-data.md", "Factory machines"),
        ("docs/research/bearing-detection-improvements.md", "Accuracy improvements"),
        ("docs/diagnostics/shaker-replay.md", "Shaker replay"),
        ("docs/diagnostics/shaker-results.md", "Shaker results"),
        ("docs/diagnostics/artificial-damage.md", "Artificial damage"),
        ("docs/diagnosis-demo.md", "About the 3D demonstration"),
    ]),
    ("Battery operation", [
        ("docs/firmware/intervallbetrieb-und-betriebsarten.md", "Interval mode"),
        ("docs/firmware/zyklusergebnis.md", "Cycle result"),
        ("docs/firmware/interval-energy-explained.md", "Interval energy, explained"),
        ("docs/firmware/interval-energy-budget.md", "Energy and compute budget"),
        ("docs/firmware/interval-energy-sources.md", "Interval energy inputs"),
        ("docs/firmware/energiesparmodus-und-sleep.md", "Power saving and sleep"),
    ]),
    ("Product and planning", [
        ("docs/competitor-comparison.md", "Competitor comparison"),
        ("docs/research/competitor-analysis-sensor-node.md", "Competitor analysis"),
        ("docs/research/setup-panel-survey.md", "Setup panel survey"),
        ("docs/firmware/sensorknoten-konzept.md", "Sensor node concept"),
        ("TODO.md", "Backlog"),
        ("CHANGELOG.md", "Changelog"),
        ("docs/research/2026-12-18-changes.md", "Changes of 2026-12-18"),
        ("docs/website.md", "About this website"),
    ]),
    ("Plans and reviews", [
        ("docs/todo/modular-sensor-pcb.md", "PCB plan"),
        ("docs/todo/modular-sensor-pcb-review.md", "PCB plan review"),
        ("docs/todo/modular-sensor-pcb-v1.1.md", "PCB V1.1 rework"),
        ("docs/todo/modular-sensor-pcb-v1.1-parts.md", "PCB V1.1 parts"),
        ("docs/superpowers/plans/2026-12-04-sensor-node-latency-and-can-edge.md", "Latency and CAN Edge"),
        ("docs/superpowers/plans/2026-12-16-xyz-setup-und-fehlererkennung.md", "XYZ setup (German)"),
        ("docs/research/detection-architecture-review.md", "Architecture review"),
        ("docs/research/detection-architecture-brief.md", "Architecture brief"),
        ("docs/research/fault-detection-visualization-brief.md", "Visualisation brief"),
        ("docs/diagnostics/spi-fifo-debugging.md", "SPI and FIFO debugging"),
        ("docs/diagnostics/usb-rohdaten-int1-hypothese.md", "INT1 hypothesis (German)"),
    ]),
    ("Study files", [
        ("tools/research/order_analysis/contract.md", "Bearing projection v1"),
        ("tools/research/order_analysis/inputs.md", "Order analysis inputs"),
        ("tools/research/order_analysis/real_data/README.md", "Real data results"),
        ("tools/research/bearing_model/PROTOCOL.md", "Artificial damage protocol"),
        ("tools/research/impact_threshold/datasets.md", "Impact study inputs"),
        ("tools/research/interval_energy/bench.md", "PC timing bench"),
        ("tools/research/detection_improvements/results/review_findings.md", "Review findings"),
        ("tools/research/detection_improvements/results/features_findings.md", "Feature findings"),
        ("tools/research/detection_improvements/results/relative_findings.md", "Relative alarm findings"),
        ("tools/research/detection_improvements/results/rules_findings.md", "Rule findings"),
        ("tools/research/detection_improvements/results/speed_findings.md", "Speed findings"),
        ("tools/research/detection_improvements/results/window_findings.md", "Window findings"),
        ("tools/research/detection_improvements/results/ext_findings.md", "Extension findings"),
        ("hardware/v1/verification/si/out/tables.md", "Signal integrity tables"),
    ]),
]

# Groups that are kept for reference. They stand together under "Archive" at the end of the navigation, and in the search their
# pages come after the documentation.
ARCHIVE = ("Plans and reviews", "Study files")

# Pages whose own heading does not say what they are called on the site, or says the same as another page. The site shows
# this name as their title; the Markdown file keeps its heading.
TITLES = {
    "README.md": "Project overview",
    "TODO.md": "Backlog",
    "docs/live-view.md": "About the live view",
    "docs/firmware-tour.md": "About the firmware tour",
    "docs/diagnosis-demo.md": "About the 3D demonstration",
    "docs/fault-detection.md": "How fault detection works",
    "docs/bearing-diagnosis.md": "Bearing diagnosis at a glance",
    "docs/firmware/order-analysis-design.md": "Order analysis design",
    "docs/research/detection-improvements.md": "Detection research report",
    "docs/research/fault-detection-visualization-brief.md": "Visualisation brief",
}

GERMAN = ("docs/diagnostics/usb-rohdaten-int1-hypothese.md", "docs/superpowers/plans/2026-12-16-xyz-setup-und-fehlererkennung.md",
          "hardware/v1/verification/p4-sensoranschluss.md")

# Interactive pages that belong to a docs page. They appear beside its table of contents.
BOARD, ENERGY, BEARING = ("board.html", "Board overview"), ("energy.html", "Energy calculator"), ("bearing.html", "Bearing diagnosis")
LAYERS = ("hardware/v1/layout.html", "Copper layers")
INTERACTIVE = {
    "hardware/v1/README.md": [BOARD, LAYERS],
    "hardware/v1/fit.md": [BOARD],
    "hardware/v1/verification/README.md": [BOARD, LAYERS],
    "hardware/v1/verification/p4-sensoranschluss.md": [("board.html#P4", "P4 Sensor on M8")],
    "hardware/v1/verification/wiring.md": [BOARD],
    "docs/hardware/traegerplatine-anforderungen.md": [BOARD],
    "docs/firmware/interval-energy-budget.md": [ENERGY],
    "docs/firmware/interval-energy-explained.md": [ENERGY],
    "docs/firmware/interval-energy-sources.md": [ENERGY],
    "docs/firmware/energiesparmodus-und-sleep.md": [ENERGY],
    "docs/firmware/intervallbetrieb-und-betriebsarten.md": [ENERGY, BEARING],
    "docs/research/detection-architecture-review.md": [("energy.html#volume", "Data volume")],
    "docs/bearing-diagnosis.md": [BEARING],
    "docs/diagnosis-demo.md": [BEARING],
    "docs/firmware/order-analysis-explained.md": [BEARING],
    "docs/firmware/order-analysis-design.md": [BEARING],
    "docs/firmware-tour.md": [("tools/firmware-tour.html", "Firmware tour")],
    "docs/firmware/datenpfad-und-verarbeitung.md": [("tools/firmware-tour.html", "Firmware tour")],
    "docs/live-view.md": [("tools/xyz-live.html", "Live view")],
    "docs/research/hybrid-lernset.md": [("tools/hybrid-lernset.html", "Learned set")],
}

# Offline pages of the repository and the files they load. site/tool_pages.py gives them the header and the themes of the site
# or, for the copper layers and the learned set, builds a new page at the same address.
TOOLS = ("tools/energy-calculator.html", "tools/diagnosis-demo.html", "tools/diagnosis-data.js", "tools/diagnosis-examples.js",
         "tools/firmware-tour.html", "tools/xyz-live.html", "hardware/v1/layout.html", "docs/research/hybrid-lernset.html")
MOVED = {"docs/research/hybrid-lernset.html": "tools/hybrid-lernset.html"}   # the page of hybrid-lernset.md has the same name

# Own documents that a page may offer as a download. Manufacturer PDFs, STEP and GLB files stay in the repository:
# datasheets are the makers' copyright and the assembly models contain parts for internal use only.
DOWNLOADS = ("hardware/v1/carrier/carrier.pdf", "hardware/v1/vibration/vibration.pdf", "hardware/v1/carrier/bom.csv",
             "hardware/v1/vibration/bom.csv")

# Text files that a docs page links to are shown with syntax colours up to this size.
SOURCE_TYPES = (".py", ".cpp", ".hpp", ".c", ".h", ".ps1", ".yml", ".csv", ".cir", ".lib", ".ucf", ".defaults", ".json", ".mjs",
                ".js", ".clang-format", ".txt")
SOURCE_LIMIT = 120_000

# Replaced in every text on its way to the site: names, account folders and the internal server.
REDACT = [
    (r"Herrn? Kabelitz['’]s", "the hardware lead's"),
    (r"Herrn? Kabelitz|Kabelitz", "the hardware lead"),
    (r"(?i)([A-Z]:[\\/]+Users[\\/]+)PaulBrand", r"\1<user>"),
    (r"ssh://git@ds1515\S+?\.git|git@ds1515\S+?\.git", "<repository address>"),
    (r"https?://ds1515\.me-systeme\.de[^\s)\]>\"']*", "internal:"),
    (r"ds1515(\.me-systeme\.de)?(:\d+)?", "<internal server>"),
    (r"\bl\.hentschke\b|\bm\.ziebura\b", "<account>"),
]
# check.py fails when one of these is left in the finished site.
FORBIDDEN = [r"Kabelitz", r"Hentschke", r"Ziebura", r"PaulBrand", r"ds1515", r"192\.168\.\d", r"BEGIN [A-Z ]*PRIVATE KEY"]
