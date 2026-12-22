"""Page with all interactive tools."""
import html

import config

# Address, picture, name, text and the docs page that explains it. The search takes names and texts from here too.

ITEMS = [
    ("board.html", "board", "Board overview", "Connectors, contacts, wire colours, nets, parts and case of carrier Rev A.", "hardware/v1/README.md"),
    ("energy.html", "energy", "Energy calculator", "Battery runtime and data volume in interval mode with the few settings that matter most.", "docs/firmware/interval-energy-budget.md"),
    ("tools/energy-calculator.html", "energy-full", "Energy calculator, all inputs", "Every field of the energy model with its unit, the charge per phase and the constants.", "docs/firmware/interval-energy-budget.md"),
    ("bearing.html", "bearing", "Bearing diagnosis", "The rhythm of a damaged part, fault frequencies for any bearing and the 3D demonstration.", "docs/bearing-diagnosis.md"),
    ("tools/firmware-tour.html", "tour", "Firmware tour", "Steps through boot, sensor setup, one block and the USB frame, with the source line for every wire.", "docs/firmware-tour.md"),
    ("tools/xyz-live.html", "live", "Live view", "Shows the stream of a connected node: signal, spectrum and position. Chrome or Edge for the USB connection, with a simulator to try it.", "docs/live-view.md"),
    ("hardware/v1/layout.html", "layers", "Copper layers", "Tracks, pads and planes of the carrier and the earlier vibration board. Every net can be followed through all layers.", "hardware/v1/README.md"),
    ("tools/hybrid-lernset.html", "learned", "Learned set", "How the node keeps the newest hour exactly and older hours as histograms, and how wide their bins are.", "docs/research/hybrid-lernset.md"),
]
ABOUT = "Interactive pages that run in the browser without a connection to the internet."


def render(here, doc):
    rows, labels = [], {page: label for _, pages in config.NAV for page, label in pages}
    for url, shot, name, text, page in ITEMS:
        rows.append(f'<li><a class="shot" href="{url}" tabindex="-1" aria-hidden="true"><img src="theme/shots/{shot}.webp" sizes="(min-width: 1700px) 390px, (min-width: 1101px) 24vw, (min-width: 861px) 50vw, 94vw" width="800" height="500" alt="" decoding="sync"></a>'
                    f'<div><h2><a href="{url}">{html.escape(name)}</a></h2><p>{html.escape(text)}</p><p><a href="{doc(page)}">{html.escape(labels[page])}</a></p></div></li>')
    return (f'<main id="main" class="tools"><header class="page-head"><div><h1>Tools</h1><p>{ABOUT}</p></div></header><ul class="tool-list">' + "".join(rows) + "</ul></main>")
