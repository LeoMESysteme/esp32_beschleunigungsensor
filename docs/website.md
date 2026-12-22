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

This builds, checks and puts the site on the local branch `pages`. `-Push <remote>` also replaces that branch on the remote. The branch holds one commit without history, so the 40 MB do not pile up.

**Host: internal, from Forgejo** (decided on 2026-12-22). Forgejo serves no pages itself, so `site/server/` has a small Docker setup for the internal server. One container fetches the branch `pages` every minute with a read-only key, the other one is nginx and serves it. Every push of the branch is online a minute later.

Set up once, by the administrator of the server:

1. Copy the folder `site/server/` to the server.
2. Create a key in it: `ssh-keygen -t ed25519 -N "" -f deploy_key`.
3. In Forgejo, open **Settings → Deploy keys** of the repository and add the content of `deploy_key.pub` **without** write access.
4. Copy `env.example` to `.env` and enter the SSH address of the repository and a free port.
5. Start it with `docker compose up -d`. `docker compose logs fetch` shows the published commit.

Then publish from the development PC:

```powershell
powershell -ExecutionPolicy Bypass -File site\build.ps1 -Push origin
```

The website is at `http://<server>:8088`. **Everyone who reaches the server can read it**, also people without access to the repository. The fetch script is tested against a local repository; the containers have not run yet.

Two other ways were considered:

- [git-pages](https://codeberg.org/git-pages/git-pages) works like GitHub Pages for many repositories. It needs its own DNS names, and its documentation does not say how it reads private repositories. Forgejo has a [ready-made webhook](https://codeberg.org/forgejo/docs/src/branch/next/docs/user/repository/git-pages-webhook.md) for it from version 18; the server runs 15.0.6. Worth it when more projects want pages.
- GitHub Pages is [readable for everyone](https://docs.github.com/en/enterprise-cloud@latest/pages/getting-started-with-github-pages/changing-the-visibility-of-your-github-pages-site) unless the organisation has Enterprise Cloud. **Do not put the full site there:** it contains planning, the competitor analysis and research for internal use, and results from the Paderborn bearing data are for non-commercial use only.

## How it behaves

- **Loading.** The first paint waits for the scripts and the main picture of a page, so nothing jumps or fades in piece by piece, also after a reload. The bearing turns on from where it was, and an open 3D demonstration stays open.
- **Both themes.** Renders have a transparent background with a shadow and lie directly on the page. Every SVG figure is brought into the design of the site at build time, in a light and a dark version; the source files stay as they are. `site/figure_style.py` holds the rules for lettering, boxes, colours and titles and a short list of exceptions. New figures need no entry. Only the visible version is loaded. A few older photos and KiCad pictures have a light background of their own; they are dimmed in the dark theme.
- **Live charts.** 42 figures with measured or computed data show the exact values under the pointer, on a tap or with the arrow keys. Pointing at a legend entry fades the other series, a click keeps it. `python site/charts.py [part of a path]` prints what is read from a figure. Drawings, matrices and charts that already print every value stay still.
- **Zoom.** The board, the copper layers and every enlarged picture use the same control: wheel or two fingers at the pointer, drag, double click, the keys `+`, `-`, `0` and the arrows. The wheel scrolls the page when everything is already in view.
- **Sharp pictures.** Every picture is stored in several widths, up to what its source has, and the browser loads the one that fits the screen. Zooming ends where a picture has no more detail. `node site/sharp.mjs` opens all pages on four screens up to 4K and names each picture that has fewer pixels than are shown.
- **Board overview.** Pointing at a part or at its line in the list brings out both: the part with its pads stays sharp, everything around it becomes soft and a little darker, without a drawn line. The shape comes from the 3D scene. A chosen part does the same more strongly, and a part under the pointer joins it. A net brings out its pads instead, on the side of the board where they can be seen. The back button returns to the part or net chosen before. The picture changes only when the pointer rests for a moment; the name of the part shows at once. Zooming with the wheel brings up the part next to the pointer. The views (case, top, underside, builds, bare board) fade into each other at the same place of the board.
- **From page to page.** Header, side navigation and board picture stay, the rest fades. Pages behind a link are prepared when the pointer rests on it. This needs a web server; from disk the pages change without a fade.
- **Previews.** Resting on a link shows title, first sentences and picture of the target, for a part its place on the board.
- With "reduce motion" in the system settings nothing moves.

## Interactive pages

| Page | Data from |
| --- | --- |
| Board overview | Tables of the [hardware page](../hardware/v1/README.md), nets and pads of `carrier.kicad_pcb`, `bom.csv`, wire colours of `3d/wire_shapes.py`, label positions of `renders/photo-overview.json`, outlines from the Blender scene (`site/renders/shapes.json`) |
| Energy calculator | Model block of `tools/energy-calculator.html`, taken over unchanged. It starts with today's firmware and Wi-Fi; "All inputs" passes the settings on in the address. Data volume as in the [architecture review](research/detection-architecture-review.md#41-yearly-data-volume) |
| Bearing diagnosis | `orders()` of `tools/diagnosis-data.js`; examples and warnings of the [geometry study](firmware/order-analysis-explained.md#71-other-geometries) |
| Copper layers | Tracks, pads, vias and planes of the `.kicad_pcb` files, letters and outlines of `hardware/v1/layout.html` |
| Learned set | Numbers and logic of `docs/research/hybrid-lernset.html`, memory sizes of [Learned set, explained](research/hybrid-lernset.md) |
| Other tools | The offline pages in `tools/`. The build adds the header, the headings, type and controls of the site and the dark theme (`site/tool_pages.py`, `site/theme/adopted.css`). Changed words are listed in `site/tool_edits.json`; the files in the repository stay standalone |

## Change something

| Change | Where |
| --- | --- |
| Text of a page | The Markdown file |
| Navigation, names of the pages (`TITLES`), archive, tools, downloads, replaced words | `site/config.py` |
| Ranking of the search results | `site/theme/search.js` |
| Look of the figures | `site/figure_style.py`: `GREYS`, `HUES`, `KINDS`, `EXCEPTIONS`. Afterwards run `site/mermaid.py --all`, because the diagrams use the same colours |
| New Markdown page | Appears under "More pages" at the end of the navigation until it is added to `NAV` in `site/config.py` |
| Look and behaviour | `site/theme/` |
| Look of the adopted tools | `site/theme/adopted.css`; buttons, switches, sliders and fields come from `site/theme/site.css`. Headings and replaced words: `site/tool_edits.json` |
| Text of the board overview | `site/board.py` |
| Renders and part outlines after a change of the board | `hardware/v1/tools/render_blender.py` for the GLB export, then `site/render.py` (about two hours without a graphics card; `--shapes` renews only the outlines in a minute) |
| New or changed Mermaid diagram | `site/mermaid.py` draws it with the Mermaid copy of VS Code and Edge. The build names pages with missing drawings |
| Preview pictures of the interactive pages | `site/shots.py` after a build, then build again |
| Widths of the pictures | `WIDTHS`, `SHOT_WIDTHS` and `DOCS` in `site/build.py`, rendered widths in `site/render.py` |
| Characters missing in the font | `site/font.py` with the Python of FreeCAD |

The body font is a subset of [Inter](https://rsms.me/inter/) under the SIL Open Font License (`site/theme/fonts/OFL.txt`). Headings use Bahnschrift where Windows provides it; its file is not shipped.

## What the check covers

`site/check.py` stops with an error for:

- a dead link, anchor, picture or search result on any page
- a request to another host
- a figure with something the rules do not know: a character without a width, an unknown element, text that leaves its box or lies on other text, two colours that become one, or a colour word without that colour
- names, account folders, internal server addresses, manufacturer documents, STEP or GLB files in the output
- board data that differs from the README, the circuit board or the bill of materials, or a part outline more than 0.35 mm beside its pads
- interactive pages that differ from their source, through `site/check.mjs`, `site/check_tools.mjs` and the tests of the energy and bearing models
- a value read from a chart that differs from the number printed in the figure, its CSV file or the SPICE result

The build replaces names and internal addresses (`REDACT` in `site/config.py`) and leaves out `docs/lokal/`. Links to files that are not part of the site appear as plain text with the note "Only in the repository".

`node site/measure.mjs` measures page weight, load time, frame times and console errors in a headless Edge. On 2026-12-22 on the development PC, from the local preview at 1440 × 900 with an empty cache:

| Measured | Result |
| --- | --- |
| Data sent per page, compressed | 140 to 270 kB for most pages, 628 kB (landing page), 653 kB (tools), 896 kB (board with all contact and outline data) |
| First paint, finished page | 0.1 to 0.4 s, nothing moves afterwards (layout shift 0) |
| Scrolling the landing page, processor slowed down 4 times | 60 frames per second |
| Scrolling a docs page with many figures, slowed down 4 times | 56 frames per second |
| Board: wheel zoom, change of the view, pointing at parts, zoom to a part, slowed down 4 times | 58 to 60 frames per second |
| Wheel zoom on the copper layers, slowed down 4 times | 60 frames per second |
| Turning bearing and dragging the interval, slowed down 4 times | 60 frames per second |
| Console errors, also when opened from disk | 0 |
| Requests to other hosts | 0 |

The 3D bearing demonstration is not part of these numbers. It loads only on request.
