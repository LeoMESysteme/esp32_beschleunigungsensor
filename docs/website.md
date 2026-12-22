# About this website

[Project overview](../README.md) · [Live view](live-view.md) · [Backlog](../TODO.md)

The website shows the Markdown pages of this repository with navigation, search and interactive pages. The Markdown files stay the only source of the texts: a change there appears after the next build, and the site adds no copies to Git.

## Build and preview

```powershell
powershell -ExecutionPolicy Bypass -File site\build.ps1 -Serve
```

This builds `site/dist`, checks it and shows it on <http://127.0.0.1:8321>. Without `-Serve` it only builds and checks. A build takes about 10 s; the first one also converts the pictures and takes about 20 s.

Nothing has to be installed on a PC with the project tools. The generator uses `markdown-it-py`, `Pygments` and `PyYAML` from the ESP-IDF 6.0.2 Python environment, Pillow from KiCad 10 and Node.js for the checks.

`site/dist` is a folder of static files with relative links. It runs from any web server and also from a double click on `index.html`. It loads nothing from other hosts.

## Publish

```powershell
powershell -ExecutionPolicy Bypass -File site\build.ps1 -Publish
```

This builds, checks and puts the site on the local branch `pages`. `-Push <remote>` also replaces that branch on the remote. The branch holds one commit without history, so the 30 MB do not pile up. Both hosts below serve this branch, also below a sub path.

| Host | Needs | Who can read it |
| --- | --- | --- |
| Forgejo on the internal server | Forgejo serves no pages itself. The administrator installs [git-pages](https://codeberg.org/git-pages/git-pages) (Docker image or program) with a DNS name, and the repository gets a webhook to it. Forgejo 18 has a [ready-made webhook](https://codeberg.org/forgejo/docs/src/branch/next/docs/user/repository/git-pages-webhook.md); the server runs 15.0.6 (2026-12-22) and needs an ordinary one. Its documentation does not say how it reads a private repository, but it accepts an uploaded archive | Everyone who reaches the server |
| GitHub Pages | A GitHub repository with the branch `pages` as [publishing source](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site) | Everyone on the internet, unless the organisation has [Enterprise Cloud](https://docs.github.com/en/enterprise-cloud@latest/pages/getting-started-with-github-pages/changing-the-visibility-of-your-github-pages-site) |

**Do not put the full site on a public host.** It contains planning, the competitor analysis and research for internal use, and results from the Paderborn bearing data are for non-commercial use only. A public version needs a list of the pages that may be shown.

## Interactive pages

| Page | Data from |
| --- | --- |
| Board overview | Tables of the [hardware page](../hardware/v1/README.md), nets and pads of `carrier.kicad_pcb`, `bom.csv`, wire colours of `3d/wire_shapes.py`, label positions of `renders/photo-overview.json` |
| Energy calculator | Model block of `tools/energy-calculator.html`, taken over unchanged. Data volume as in the [architecture review](research/detection-architecture-review.md#41-yearly-data-volume) |
| Bearing diagnosis | `orders()` of `tools/diagnosis-data.js`; examples and warnings of the [geometry study](firmware/order-analysis-explained.md#71-other-geometries) |
| Other tools | The offline pages in `tools/`, unchanged except for their links |

## Change something

| Change | Where |
| --- | --- |
| Text of a page | The Markdown file |
| Navigation, names, tools, downloads, replaced words | `site/config.py` |
| New Markdown page | Appears under "More pages" at the end of the navigation until it is added to `NAV` in `site/config.py` |
| Look and behaviour | `site/theme/` |
| Text of the board overview | `site/board.py` |
| New or changed Mermaid diagram | `site/mermaid.py` draws it with the Mermaid copy of VS Code and Edge. The build names pages with missing drawings |
| Preview pictures of the interactive pages | `site/shots.py` after a build |
| Characters missing in the font | `site/font.py` with the Python of FreeCAD |

The body font is a subset of [Inter](https://rsms.me/inter/) under the SIL Open Font License (`site/theme/fonts/OFL.txt`). Headings use Bahnschrift where Windows provides it; its file is not shipped.

## What the check covers

`site/check.py` stops with an error for:

- a dead link, anchor, picture or search result on any page
- a request to another host
- names, account folders, internal server addresses, manufacturer documents, STEP or GLB files in the output
- board data that differs from the README, the circuit board or the bill of materials, or a board view whose outline moved by more than 0.5 mm
- interactive pages that differ from their source, through `site/check.mjs` and the tests of the energy and bearing models

The build replaces names and internal addresses (`REDACT` in `site/config.py`) and leaves out `docs/lokal/`. Links to files that are not part of the site appear as plain text with the note "Only in the repository".

`node site/measure.mjs` measures page weight, load time, frame times and console errors in a headless Edge. On 2026-12-22 on the development PC, from the local preview at 1440 × 900 with an empty cache:

| Measured | Result |
| --- | --- |
| Data sent per page, compressed | 113 kB (energy) to 377 kB (tools page) |
| First paint | 0.1 to 0.3 s |
| Scrolling the landing page, processor slowed down 4 times | 60 frames per second |
| Scrolling a docs page with many figures, slowed down 4 times | 45 to 50 frames per second |
| Turning bearing, slowed down 4 times | 60 frames per second |
| Dragging the interval, slowed down 4 times | 27 to 36 frames per second |
| Console errors, also when opened from disk | 0 |
| Requests to other hosts | 0 |

The 3D bearing demonstration is not part of these numbers. It loads only on request.
