"""Page with everything interactive: the tools, the figures that can be operated and the pages with live charts."""
import html
import posixpath
import re

import config

# Address, picture, name, text and the docs page that explains it. The search takes names and texts from here too.

ITEMS = [
    ("board.html", "board", "Board overview", "Connectors, contacts, wire colours, nets, parts and case of carrier Rev A.", "hardware/v1/README.md"),
    ("energy.html", "energy", "Energy calculator", "How long the battery lasts and how much data arrives, with the few settings that matter most for the battery life.", "docs/firmware/interval-energy-budget.md"),
    ("tools/energy-calculator.html", "energy-full", "Energy calculator, all inputs", "Every field of the energy model with its unit, the charge per phase and the constants.", "docs/firmware/interval-energy-budget.md"),
    ("bearing.html", "bearing", "Bearing diagnosis", "The rhythm of a damaged part, fault frequencies for any bearing and the 3D demonstration.", "docs/bearing-diagnosis.md"),
    ("tools/firmware-tour.html", "tour", "Firmware tour", "Steps through boot, sensor setup, one block and the USB frame, with the source line for every wire.", "docs/firmware-tour.md"),
    ("tools/xyz-live.html", "live", "Live view", "Shows the stream of a connected node: signal, spectrum and position. Chrome or Edge for the USB connection, with a simulator to try it.", "docs/live-view.md"),
    ("hardware/v1/layout.html", "layers", "Copper layers", "Tracks, pads and planes of the carrier and the earlier vibration board. Every net can be followed through all layers.", "hardware/v1/README.md"),
    ("tools/hybrid-lernset.html", "learned", "Learned set", "How the node keeps the newest hour exactly and older hours as histograms, and how wide their bins are.", "docs/research/hybrid-lernset.md"),
]
ABOUT = "Interactive pages that run in the browser without a connection to the internet."


def widgets(site):
    """The interactive figures of the docs pages, each once: name, title, picture, and its pages as (file, name in the navigation,
    address). The page it belongs to comes first (WIDGET_HOME in site/config.py), then the order of the navigation."""
    found, labels = {}, [(p, label) for _, pages in config.NAV for p, label in pages]
    labels += [(p, site.data[p]["title"]) for p in site.pages if p not in dict(labels)]
    for source, label in labels:
        for name in dict.fromkeys(re.findall(r'data-widget="([\w-]+)"', site.data.get(source, {}).get("body", ""))):
            figure = next(path for path, widget in config.WIDGETS.items() if widget[0] == name)
            found.setdefault(name, {"name": name, "title": config.WIDGET_TITLES[name], "figure": figure, "pages": []})["pages"].append((source, label, f"{source[:-3]}.html#figure-{name}"))
    for name, w in found.items():
        home = config.WIDGET_HOME.get(name)
        w["pages"].sort(key=lambda page: page[0] != home)      # stable: the rest stays in order
    return list(found.values())


def charts(site):
    """(page, name, number of its charts that show their values under the pointer), in the order of the navigation."""
    for name, pages in config.NAV:
        for source, label in pages:
            if name not in config.ARCHIVE and (count := site.data.get(source, {}).get("body", "").count("data-live=")):
                yield source, label, count


def render(site, doc):
    rows, labels = [], {page: label for _, pages in config.NAV for page, label in pages}
    for url, shot, name, text, page in ITEMS:
        rows.append(f'<li><a class="shot" href="{url}" tabindex="-1" aria-hidden="true"><img src="theme/shots/{shot}.webp" sizes="(min-width: 1700px) 390px, (min-width: 1101px) 24vw, (min-width: 861px) 50vw, 94vw" width="800" height="500" alt="" decoding="sync"></a>'
                    f'<div><h2><a href="{url}">{html.escape(name)}</a></h2><p>{html.escape(text)}</p><p><a href="{doc(page)}">{html.escape(labels[page])}</a></p></div></li>')
    figures = []
    for w in widgets(site):
        day, night = w["figure"], posixpath.splitext(w["figure"])[0] + ".dark.svg"
        pictures = "".join(f'<img class="{cls}" src="{file}" alt="" loading="lazy" decoding="async">' for cls, file in (("day", day), ("night", night)))
        pages = " · ".join(f'<a href="{url}">{html.escape(label)}</a>' for _, label, url in w["pages"])
        figures.append(f'<li><a href="{w["pages"][0][2]}"><span class="duo thumb">{pictures}</span><b>{html.escape(w["title"])}</b></a><p>{pages}</p></li>')
    live = "".join(f'<li><a href="{doc(source)}">{html.escape(label)}</a> <span>{count} chart{"s" if count > 1 else ""}</span></li>' for source, label, count in charts(site))
    return (f'<main id="main" class="tools"><header class="page-head"><div><h1>Tools</h1><p>{ABOUT} Below them: <a href="#figures">interactive figures</a> and <a href="#charts">pages with live charts</a>.</p></div></header><ul class="tool-list">' + "".join(rows) + "</ul>"
            + (f'<section><h2 id="figures">Interactive figures</h2><p>Change a value on the page that explains it and see what follows.</p><ul class="figure-list">{"".join(figures)}</ul></section>' if figures else "")
            + f'<section><h2 id="charts">Pages with live charts</h2><p>Point at a chart, tap it or use the arrow keys to read the exact values.</p><ul class="chart-list">{live}</ul></section></main>')
