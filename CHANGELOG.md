# Changelog

All notable changes to Chip555. Versions follow [semantic versioning](https://semver.org/).

## [Unreleased]

### Routing (preview, chapter 9)
- `chip555 rutear board.kicad_pcb`: Chip555's own autorouter, written from scratch. It routes only the ratsnest
  lines that are still missing and never moves or deletes anything already on the board: your tracks, vias and
  zones are fixed obstacles, and a half-routed net is finished from your copper. The result goes to a copy,
  `board-chip555.kicad_pcb` (plus a copy of the `.kicad_pro` so the design rules are the project's); the original is
  not touched. Everything new is in one group, "Chip555 autoruta", so it can be selected or deleted at once.
- `--plan` lists what is missing; `--redes` routes only some nets; `--no-tocar` (or `[ruteo] no_tocar` in
  `chip555.toml`) leaves nets for you to route by hand.
- Two layers, 45° steps, vias, netclass widths and clearances from the `.kicad_pro`. Fine-pitch pads (QFN, TSSOP)
  are left through a short straight stub. Every route is checked with exact geometry against copper, board edge,
  holes, keepouts and drill spacing before it is accepted; when `kicad-cli` (KiCad 8+) is available its DRC runs on
  the original and on the copy, and only new errors are reported.
- Reads KiCad 6 to 10 boards, including copper graphics (logos, printed antennas) as obstacles.
- Rip-up and reroute: when a connection does not fit, routes that Chip555 itself placed (never yours) can be ripped
  up and routed again, with a limit so it cannot loop; what still fails gets a second pass on a 0.05 mm grid.
- Round-rect and chamfered pads use their real shape (they were taken as rectangles).
- The A* search also exists in Rust (`rust/`, module `chip555_nucleo`), optional: it gives exactly the same routes
  as the Python one (a test checks it) and makes routing about 3 times faster. CI builds it for Windows, Linux and
  macOS. Without it, Python is used.
- Critical nets are left for you by default and listed with the reason: differential pairs (USB and any
  `_P`/`_N`, `+`/`-` pair), crystal and oscillator nets, regulator feedback (FB, ADJ), antenna, and rails declared
  in `chip555.toml` with 1 A or more. `--incluir-criticas` routes them too. Rails with a smaller declared current
  are routed with the IPC-2221 width.
- Live in KiCad: the Chip555 window has *Route what is missing*. It routes a snapshot of the open board (your file is
  not touched), shows the result and, if you accept, adds it in one undo step (Ctrl+Z removes it all). If the API
  refuses, it writes the copy instead.
- Desktop console: `/rutear <board>`.
- Time limit (`--max-segundos`; 5 minutes in the KiCad button and the console): what is left stays in the ratsnest.
- Clearance per pair of netclasses, as KiCad does (it used the largest clearance of the project for everything).
- Reads KiCad 10.99 boards (footprint position in `(transform ...)`).
- The Rust core is now inside the Windows installer, the portable zip and the Linux/macOS builds (also for the
  KiCad button); `chip555 estado` says which one is in use. A via costs more in the search (30 cells instead of 12):
  same completion, fewer vias.
- Measured on open-source boards after removing the tracks of their small nets (2–6 pads) and routing them again,
  0 clearance problems on every board: 89.1% on 50 boards routed by people (94.7% on the two-layer ones, 85.0% on
  four-layer ones, where people also used the inner layers), 98.8% on 3 boards made by AI tools, and 79.8% on the
  16 exam boards, never used for tuning. It still places more vias than a person; that is the next step. Every method is cited in [docs/REFERENCES.md](docs/REFERENCES.md).

### Changed
- KiCad plugin identifier is now `com.github.chuchutea.chip555`, the same as the PCM package.

## [1.0.0] - unreleased

First public release.

### License
- Chip555 is now under the **GPL-3.0-or-later** (it was MIT), like KiCad. Using it stays free for anyone, including
  companies; whoever distributes a modified version must share its source under the same license. A separate license
  is available for products that are not GPL. See [LICENSING.md](LICENSING.md).
- Code contributions come in under Apache-2.0 with a `Signed-off-by` line (Developer Certificate of Origin); a check
  on each pull request warns when it is missing. Chip Cards stay under CC BY 4.0.
- The installer license page (8 languages), the KiCad PCM package and the portable zip carry the new license.

### Review
- Reads KiCad 6 to 10 schematics natively (hierarchical sheets, buses, multiple top-level sheets in KiCad 10), so
  it works without `kicad-cli`. On 59 open-source projects its netlist matches the board's on 99.6% of nets.
- New rules: reverse-polarity P-MOSFET installed backwards, reversed reset diode, USB-C CC on the wrong pads,
  regulator feedback divider that does not give the rail's voltage (14 regulators), I2C pull-up value, supply rail
  with no source (informational), LDO output capacitor below what its datasheet asks for (7 common LDOs).
- Op-amp negative supply pins on negative rails are no longer reported as power pins on ground.
- An AI-generated Chip Card that contradicts the user's symbol now gives one informational note instead of false
  alarms, and the part falls back to the general rules.
- KiCad 5 boards: pin names are filled in from KiCad's official symbols, and the report says how many chips could
  not be, since the rules that depend on pin names skip them.
- Supply rail with no source: 0 Ω jumpers, net ties, internal regulator outputs, power entering through several
  pins of a large connector and RC filters from another rail count as sources (8 → 0 notes on the test boards).
  Values written with the footprint (`R_10k_0402`) and analog rails (`+5VA`) are understood.
- Messages in Spanish use neutral Spanish instead of the Rioplatense voseo.
- `chip555.toml` next to the project (optional): declare rail voltages and currents, which connectors bring power
  in, pins left open on purpose, and single findings to ignore with a reason. Turned-off findings are listed, never
  hidden. Example: `docs/chip555.ejemplo.toml`.
- Routing checks from the `.kicad_pcb`: narrowest track of a rail against its declared current (IPC-2221), and USB
  D+/D- length mismatch on boards that can run High Speed.
- KiCad's own ERC and DRC (kicad-cli 8+) in the same report, without repeating what Chip555 already explains.
  `CHIP555_SIN_ERC=1` turns it off; the KiCad button skips it (it is one click away inside KiCad).
- MCP: `trace_net` ("where does I2C_SDA go?") and `kicad_checks` in `review_kicad_project`.
- Measurement split into practice and exam boards (`evals/examen.txt`, fixed seed): rules are tuned on practice
  only; releases report both. Practice 88 boards: 98.2 % detected, 0.08 confirmed false alarms per board; exam 34:
  97.3 %, 0.03. Nine boards nobody had seen, measured blind: 0.67 per board, all from one cause (a negative analog
  rail named `A-2V5`), now fixed.
- Negative rails named like `A-2V5` or `D-5V` are no longer read as positive supplies.
- Interactive HTML report, still one offline file: filter by level, search, "checked" per finding (remembered by
  the browser) with a progress bar, click a reference to copy it, click a datasheet page to zoom, dark mode, and
  why some chips have no highlighted datasheet.

### Measured
- 109 open-source boards: 98.4% of 1,452 seeded errors found, 0.07 confirmed false alarms per board.
- 20 real mistakes that projects fixed in public commits: 6 found. The set is published in
  `evals/errores-reales.csv` so other tools can measure against it.
- Full method and results: `docs/Chip555_Validation_Report.pdf`.

### For AI agents
- `chip555 mcp`: a local MCP server with `review_kicad_project`, `review_design` (a JSON netlist, for agents that
  generate circuits) and `check_symbol`. Deterministic, offline. See `docs/MCP.md`.
- `--explicar`: optional plain-language summary written by a local Ollama model or any OpenAI-compatible API with
  your own key. Only the findings' text is sent.

### Install and use
- Windows installer: language picker (8 languages), GPL-3.0 license page, adds the KiCad button by itself, removes it on
  uninstall, works without Python.
- The report opens by itself and ends with a one-line verdict. Reports in English and Spanish; the report frame and
  the installer in Portuguese, French, German, Russian, Chinese and Japanese too.
- Portable version for a USB drive (`Chip555-portable-<version>.zip`): double-click "Revisar todo" to review every
  KiCad project on a PC; nothing is installed or written outside the drive. Also `chip555 revisar-todo`.
- An empty or damaged file is now an error instead of "no errors found".
- A daily check for new versions (version number only; `CHIP555_SIN_INTERNET=1` turns it off).

### Platforms
- Windows installer and portable zip. Linux and macOS (Intel and Apple Silicon) builds are made and tested
  end to end in CI, and published as experimental until someone tests them with KiCad on those systems.
- `chip555 plugin` also finds KiCad's plugin folder on Linux (`~/.local/share/kicad`).

### Community
- `CONTRIBUTING.md`, code of conduct, security policy, issue and pull request templates.
- Chip Cards in [chip555-packs](https://github.com/ChuchuTEA/chip555-packs) with a review flow
  (generated → reviewed → verified) checked by CI.
- `docs/THIRD_PARTY.md`: licenses, and what is deliberately not redistributed (datasheets, KiCad library pinouts,
  benchmark boards).

## [0.2.0] - 2026-12-02

- Review from the KiCad PCB editor button, the command line, `revisar.bat` and the BOM generator.
- Rules for floating reset/boot and power pins, ground on a supply, reversed diodes, I2C without pull-ups, shorted
  outputs, missing decoupling, labels that go nowhere, all-passive symbols.
- Symbols checked pin by pin against the official KiCad libraries; `chip555 arreglar` fixes a library.
- Datasheet evidence in the HTML report, with the relevant text highlighted.
- Chip Cards with trust levels; overnight loader that reads datasheets with a local model.
- Benny, a Slack bot that reviews uploaded boards.
