# About this website

[Project overview](../README.md) · [Live view](live-view.md) · [Backlog](../TODO.md)

The website shows the Markdown pages of this repository with navigation, search and interactive pages. This page explains how to build it, change it, add an interactive figure and publish it.

The Markdown files stay the only source of the texts: a change there appears after the next build, and the site adds no copies to Git.

| I want to | Go to |
| --- | --- |
| See the site on my PC | [Build and preview](#build-and-preview) |
| Change a text, a name or the look | [Change something](#change-something) |
| Make a term or a page easier to find | [Search](#search) |
| Turn a figure into one that can be operated | [Interactive figures](#interactive-figures) |
| Put a new version online | [Publish](#publish) |
| Understand an error of the check | [What the check covers](#what-the-check-covers) |

## Build and preview

```powershell
powershell -ExecutionPolicy Bypass -File site\build.ps1 -Serve
```

This builds `site/dist`, checks it and shows it on <http://127.0.0.1:8321> until you press Ctrl+C. Without `-Serve` it only builds and checks. A good run ends with `Scripts: … tests passed` and prints no line that starts with `ERROR`.

| Step | Time on the development PC |
| --- | --- |
| First build, which converts the pictures and restyles every figure | About 1 min |
| Later builds | 15 to 30 s |
| Check | 20 to 30 s |

A PC that is busy with other work takes two to three times as long. Finished pictures, figures and code views stay in `site/cache`, named by everything they depend on (`site/store.py`). You can delete the folder at any time; the next build fills it again.

Nothing has to be installed on a PC with the project tools. The generator uses `markdown-it-py`, `mdit-py-plugins` and `Pygments` from the ESP-IDF 6.0.2 Python environment, Pillow from KiCad 10 and Node.js for the checks.

`site/dist` is a folder of static files with relative links. It runs from any web server and also from a double click on `index.html`. It loads nothing from other hosts.

### Look at a page

`site/look.mjs` opens a built page in a headless Edge, takes a picture and reports what is wrong: console errors, requests to other hosts, a page wider than the window and interactive figures whose reserved height does not fit.

```powershell
node site/look.mjs docs/config.html --out page.png
node site/look.mjs docs/firmware/datenpfad-und-verarbeitung.html --at ".widget" --dark --width 390 --height 844 --out phone.png
node site/look.mjs docs/usb-schnittstellen.html --fit
```

`--fit` measures the heights that the interactive figures of the page need in all their settings and writes them into the first lines of their files. Build again afterwards. `--at` takes only one element. `--do "javascript"` runs something first, for example a click. `--print` shows the page as it goes to paper. Every run uses its own browser, so several can run at once.

## Change something

| Change | Where |
| --- | --- |
| Text of a page | The Markdown file |
| Landing page: tasks, entries by role | `site/pages/home.html`. The introduction is the first paragraph of the README |
| Navigation, names of the pages (`TITLES`), archive, tools, downloads, replaced words | `site/config.py` |
| New Markdown page | Appears under "More pages", before the archive, until it is added to `NAV` in `site/config.py` |
| Words the search knows | `SYNONYMS` and `TERM_TABLES` in `site/config.py`, see [Search](#search) |
| Ranking of the search results | `site/theme/search.js` |
| Look of the figures | `site/figure_style.py`: `GREYS`, `HUES`, `KINDS`, `EXCEPTIONS`. Afterwards run `site/mermaid.py --all`, because the diagrams use the same colours |
| Interactive figure | `site/theme/widgets/`, see [Interactive figures](#interactive-figures) |
| Look and behaviour | `site/theme/` |
| Look of the adopted tools | `site/theme/adopted.css`; buttons, switches, sliders and fields come from `site/theme/site.css`. Headings and replaced words: `site/tool_edits.json` |
| Text of the board overview | `site/board.py` |
| Renders and part outlines after a change of the board | `hardware/v1/tools/render_blender.py` for the GLB export, then `site/render.py` (about two hours without a graphics card; `--shapes` renews only the outlines in a minute) |
| New or changed Mermaid diagram | `site/mermaid.py` draws it with the Mermaid copy of VS Code and Edge. The build names pages with missing drawings |
| Preview pictures of the interactive pages | `site/shots.py` after a build, then build again |
| Widths of the pictures | `WIDTHS`, `SHOT_WIDTHS` and `DOCS` in `site/build.py`, rendered widths in `site/render.py` |
| Characters missing in the font | `site/font.py` with the Python of FreeCAD |

The body font is a subset of [Inter](https://rsms.me/inter/) under the SIL Open Font License (`site/theme/fonts/OFL.txt`). Headings use Bahnschrift where Windows provides it; its file is not shipped.

## Search

The button in the header, `/` or Ctrl+K opens the search. It looks for names first, then for titles, headings and text. Archive, changelog and backlog come last.

- **Terms, commands, counters, error texts.** A table whose first column is called "Term", "Symptom", "Command", "Counter" or another word of `TERM_TABLES` explains what stands in that column. Each row can be found by its name and has its own address, for example `#term-tag_errors`. To make something findable, give it a row in such a table.
- **Questions.** Small words are ignored, so "what does tag_errors mean" finds the same as "tag_errors" or "tag errors". When no section has all words, the search shows those with the most of them.
- **German and other words.** `SYNONYMS` lists what colleagues type and the word of the docs, for example "Akku" for "battery". The search looks up both, keeps room for up to 12 results of the second word and says so above the results. The check fails when a word of the docs in this list finds nothing.
- **Board.** Connectors, parts and nets lead to their place in the board overview.

## Interactive figures

An interactive figure (in the code: widget) takes the place of an SVG figure in a Markdown page. The reader changes a value and sees the result. The SVG stays the version for the Markdown view, for print, for browsers without scripts and for the case that the script fails. It therefore has to tell the story on its own.

The first one is on the page [Data path](firmware/datenpfad-und-verarbeitung.md#22-one-block-step-by-step): it shows how long the receiver may pause before the capture ring is full.

### Add one

1. Put the SVG figure into the Markdown page as usual, in a paragraph of its own.
2. Write `site/theme/widgets/<name>.js`. `capture-ring.js` there is the pattern. The first line names the figure and the heights in pixels that the page keeps free for the finished box, so that nothing moves when it appears. There is one height for each arrangement, see step 6:

   ```js
   /* figure: docs/assets/chain-capture-ring.svg, height 443, middle 615, phone 784
   ```

3. Keep the model apart from the page. Without a page the file only sets `globalThis.WidgetModel`, so that a test can calculate with it. With a page it calls `Widget("<name>", (host, kit) => { … })`.
4. Write `site/widget-tests/<name>.mjs`. Compare the model with the **source** of its numbers, that is the firmware, a CSV file or a table of the docs, not with copies of the numbers. `load.mjs` has `model(name)` and `source(path)` for this.
5. Build and check. The check fails when no page shows the figure, the test is missing or a test fails.
6. Measure the heights with `node site/look.mjs <page> --fit`, build again and look at it in both themes at 1440, 1280 and 390 px ([Look at a page](#look-at-a-page)). The room that the page gives to the figure decides the arrangement, not the window:

   | Width of the figure | Arrangement | Height |
   | --- | --- | --- |
   | More than 740 px | Controls beside the picture | `height` |
   | 441 to 740 px | Controls in two columns above the picture | `middle` |
   | Up to 440 px | Everything in one column | `phone` |

The figure then appears by itself on the page "Tools", beside its docs page under "Interactive" and in the search, under the title given to `kit.layout()`. When a figure stands on several pages, "Tools" lists it once with links to all of them. `WIDGET_HOME` in `site/config.py` names the page that comes first if it is not the first in the navigation.

### What the kit offers

The kit is `site/theme/widgets.js` with `widgets.css`. It makes the controls work with mouse, finger, keyboard and screen reader.

| Part of `kit` | Purpose |
| --- | --- |
| `slider`, `choice`, `toggle` | Controls with `label`, `value` and `input(value)`. `.value` reads and sets them |
| `facts()` | Results as rows of name, value and note. Screen readers hear what changed |
| `plot({ label, height, options })` | Chart that reads its values under the pointer, on a tap and with the keys. Arrow keys move by 1 %, with Shift or Page Up and Page Down by 10 %, Home and End go to the ends |
| `legend`, `layout` | Legend, and the usual arrangement of title, controls, picture, results and note |
| `el`, `svg`, `number`, `clamp`, `calm()` | Small helpers. `calm()` is true when the reader wants no motion |

Rules that keep the figures alike:

- Colours only as tokens: `var(--blue)`, `vermilion`, `teal`, `ochre`, `violet`, `rose`, `stone` and `mid` for marks, `alert` for limits, `ink` and `soft` for text. The hues have less contrast than text needs, so words stay `ink`, `soft` or `alert`.
- The note says whether the values are measured, simulated or computed, and from what.
- Nothing moves until the reader starts it.
- An error in a control or while drawing brings the picture back and shows up in the console.

## Interactive pages

These pages are built from the data of the repository. The page "Tools" lists them together with all interactive figures and the pages with live charts.

| Page | Data from |
| --- | --- |
| Board overview | Tables of the [hardware page](../hardware/v1/README.md), nets and pads of `carrier.kicad_pcb`, `bom.csv`, wire colours of `3d/wire_shapes.py`, label positions of `renders/photo-overview.json`, outlines from the Blender scene (`site/renders/shapes.json`) |
| Energy calculator | Model block of `tools/energy-calculator.html`, taken over unchanged. It starts with today's firmware and Wi-Fi; "All inputs" passes the settings on in the address. Data volume as in the [architecture review](research/detection-architecture-review.md#41-yearly-data-volume) |
| Bearing diagnosis | `orders()` of `tools/diagnosis-data.js`; examples and warnings of the [geometry study](firmware/order-analysis-explained.md#71-other-geometries) |
| Copper layers | Tracks, pads, vias and planes of the `.kicad_pcb` files, letters and outlines of `hardware/v1/layout.html` |
| Learned set | Numbers and logic of `docs/research/hybrid-lernset.html`, memory sizes of [Learned set, explained](research/hybrid-lernset.md) |
| Other tools | The offline pages in `tools/`. The build adds the header, the headings, type and controls of the site and the dark theme (`site/tool_pages.py`, `site/theme/adopted.css`). Changed words are listed in `site/tool_edits.json`; the files in the repository stay standalone |

## How it behaves

- **Loading.** The first paint waits for the scripts and the main picture of a page, so nothing jumps or fades in piece by piece, also after a reload. The bearing turns on from where it was, and an open 3D demonstration stays open.
- **Both themes.** Renders have a transparent background with a shadow and lie directly on the page. Every SVG figure is brought into the design of the site at build time, in a light and a dark version; the source files stay as they are. `site/figure_style.py` holds the rules for lettering, boxes, colours and titles and a short list of exceptions. New figures need no entry. Only the visible version is loaded. A few older photos and KiCad pictures have a light background of their own; they are dimmed in the dark theme.
- **Live charts.** Figures with measured or computed data show the exact values under the pointer, on a tap or with the arrow keys: 45 of the 134 figures on 2026-12-22, the check prints the present number. Pointing at a legend entry fades the other series, a click keeps it. `python site/charts.py [part of a path]` prints what is read from a figure. Drawings, matrices and charts that already print every value stay still.
- **Interactive figures.** Some figures can be operated instead: change a value and see what follows. See [Interactive figures](#interactive-figures).
- **Zoom.** The board, the copper layers and every enlarged picture use the same control: wheel or two fingers at the pointer, drag, double click, the keys `+`, `-`, `0` and the arrows. The wheel scrolls the page when everything is already in view.
- **Sharp pictures.** Every picture is stored in several widths, up to what its source has, and the browser loads the one that fits the screen. Zooming ends where a picture has no more detail. `node site/sharp.mjs` opens all pages on four screens up to 4K and names each picture that has fewer pixels than are shown.
- **Board overview.** Pointing at a part or at its line in the list brings out both: the part with its pads stays sharp, everything around it becomes soft and a little darker, without a drawn line. The shape comes from the 3D scene. A chosen part does the same more strongly, and a part under the pointer joins it. A net brings out its pads instead, on the side of the board where they can be seen. The back button returns to the part or net chosen before. The picture changes only when the pointer rests for a moment; the name of the part shows at once. Zooming with the wheel brings up the part next to the pointer. The views (case, top, underside, builds, bare board) fade into each other at the same place of the board.
- **From page to page.** Header, side navigation and board picture stay, the rest fades. Pages behind a link are prepared when the pointer rests on it. This needs a web server; from disk the pages change without a fade.
- **Previews.** Resting on a link shows title, first sentences and picture of the target, for a part its place on the board.
- **Reduced motion.** With "reduce motion" in the system settings nothing moves.
- **Paper.** A page prints in the light theme without navigation. Live charts and interactive figures print as their pictures.

## What the check covers

`site/check.py` runs its parts at the same time and stops with an error for:

- a dead link, anchor, picture or search result on any page
- a request to another host
- a figure with something the rules do not know: a character without a width, an unknown element, text that leaves its box or lies on other text, two colours that become one, or a colour word without that colour
- names, account folders, internal server addresses, manufacturer documents, STEP or GLB files in the output
- board data that differs from the README, the circuit board or the bill of materials, or a part outline more than 0.35 mm beside its pads
- interactive pages that differ from their source, through `site/check.mjs`, `site/check_tools.mjs` and the tests of the energy and bearing models
- an interactive figure without a page, without a test or with a model that differs from its source
- a value read from a chart that differs from the number printed in the figure, its CSV file or the SPICE result

A line that starts with `note` does not stop anything. It names a heading that skips a level, an anchor that stands twice on a page or a picture without a description.

The build replaces names and internal addresses (`REDACT` in `site/config.py`) and leaves out `docs/lokal/`. Links to files that are not part of the site appear as plain text with the note "Only in the repository".

## Publish

```powershell
powershell -ExecutionPolicy Bypass -File site\build.ps1 -Publish
```

This builds, checks and puts the site on the local branch `pages`. `-Push <remote>` also replaces that branch on the remote. The branch holds one commit without history, so its 45 MB do not pile up.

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

- [git-pages](https://codeberg.org/git-pages/git-pages) works like GitHub Pages for many repositories. It proves who may publish through DNS records or a wildcard domain, and its README does not say how it reads private repositories. Forgejo documents a [webhook](https://codeberg.org/forgejo/docs/src/branch/next/docs/user/repository/git-pages-webhook.md) for it from version 18; the server ran 15.0.6 on 2026-12-22. Worth it when more projects want pages.
- GitHub Pages is [readable for everyone](https://docs.github.com/en/enterprise-cloud@latest/pages/getting-started-with-github-pages/changing-the-visibility-of-your-github-pages-site) unless the organisation has Enterprise Cloud. **Do not put the full site there:** it contains planning, the competitor analysis and research for internal use, and results from the Paderborn bearing data are for non-commercial use only.

## Speed

`node site/measure.mjs` measures page weight, load time, frame times and console errors in a headless Edge. The table shows the run of 2026-12-22 on the development PC, from the local preview at 1440 × 900 with an empty cache.

| Measured | Result |
| --- | --- |
| Data sent per page, compressed | 150 to 280 kB for most pages, 614 kB (landing page), 855 kB (tools, with the pictures of all interactive figures), 903 kB (board with all contact and outline data) |
| First paint, finished page | 0.1 to 0.3 s, nothing moves afterwards (layout shift 0) |
| Scrolling the landing page, processor slowed down 4 times | 57 frames per second |
| Scrolling a docs page with many figures, slowed down 4 times | 53 frames per second |
| Board: wheel zoom, change of the view, pointing at parts, zoom to a part, slowed down 4 times | 57 to 59 frames per second |
| Wheel zoom on the copper layers, slowed down 4 times | 60 frames per second |
| Turning bearing, slowed down 4 times | 60 frames per second |
| Dragging the interval in the energy calculator, slowed down 4 times | 55 frames per second |
| Console errors, also when opened from disk | 0 |
| Requests to other hosts | 0 |

The 3D bearing demonstration is not part of these numbers. It loads only on request.
