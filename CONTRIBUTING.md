# Contributing to Chip555

Thanks for helping. Chip555 checks KiCad designs for wiring mistakes before they reach the fab; every false alarm
it stops raising and every real mistake it learns to catch saves someone a board.

> **Note on language:** the code, comments and commit messages are in Spanish (the project started in Argentina).
> Issues and pull requests are welcome in English or Spanish.

## Ways to help, from easiest

| | What | Time | Where |
|---|---|---|---|
| 1 | **Report a false alarm** or **a mistake Chip555 missed** | 5 min | Issue templates in this repo |
| 2 | **Review a Chip Card** against its datasheet | 10 min | [chip555-packs](https://github.com/ChuchuTEA/chip555-packs/blob/main/CONTRIBUTING.md) |
| 3 | **Review a translation** (pt, fr, de, ru, zh, ja) | 20 min | [docs/TRADUCCIONES.md](docs/TRADUCCIONES.md) |
| 4 | **Add a real-world error** to the dataset | 20 min | [evals/errores-reales.csv](evals/errores-reales.csv) |
| 5 | **Write a new rule** | a few hours | `Agent/core/reglas.py`, see below |

Issues labelled `good first issue` are a good place to start.

## Set up

```
git clone https://github.com/ChuchuTEA/Chip555 && cd Chip555
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q tests      # no network, no GPU, no KiCad needed
python check_arch.py           # architecture rules and every Chip Card's schema
```

Tests run on Windows and Linux on every push and pull request. `Agent/core/` must not import Qt or `ui/`: it is
shared by the KiCad plugin, the CLI, the MCP server, the Slack bot and the evals (`check_arch.py` enforces it;
the full map is in [MAP.md](MAP.md)).

## Report a false alarm or a missed mistake

The most useful report has the design. If you can share it, attach the `.kicad_sch`/`.kicad_pcb` or link a public
repo and commit. If you cannot, paste the finding and the few nets involved (net names and pins). Say which KiCad
version you use.

## Write a new rule

A rule is worth adding when it catches a mistake that real boards have shipped with. Before writing one:

1. **Find the case.** Ideally a public commit that fixed the mistake (that is how
   [evals/errores-reales.csv](evals/errores-reales.csv) was built).
2. **Write the rule** in `Agent/core/reglas.py`. Use `CONFIRMADO` only when the connections prove the error
   without any external data; otherwise `PROBABLE`; context goes as `INFO`.
3. **Add its English mold** in `Agent/core/traduccion.py` (`_HALLAZGOS`) and, if there is a standard fix, a
   suggestion in `Agent/core/sugerencias.py`. `tests/test_traduccion.py` counts the messages and fails if one is
   missing.
4. **Add a test** with the smallest netlist that shows the error, and one that shows a correct circuit not being
   flagged.
5. **Run the benchmark** on clean boards and seeded errors, and say the numbers in the PR:

   ```
   python dev/bajar_placas.py                  # downloads the public boards listed in evals/placas.txt
   python dev/eval_revision.py --fuente auto    # clean boards, plus 3 seeded errors per board
   ```

   A new rule must not add CONFIRMED alarms on boards that were already fabricated and work. Those are false alarms
   by definition.

## Pull requests

- One topic per PR, with tests. Keep the existing style (Spanish names, short functions, comments that say *why*).
- Never commit `.env`, `config.json`, API keys, tokens, datasheet PDFs, boards you do not have the right to share,
  or files copied from the KiCad libraries.
- **Licensing of contributions.** Code you contribute is licensed by you under the
  [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0), and Chip555 distributes it under the
  GPL-3.0-or-later with the rest of the project ([LICENSING.md](LICENSING.md) explains why). You keep your
  authorship and nobody asks you to sign anything. Chip Cards go under CC BY 4.0.
- **Sign off every commit** with `git commit -s`. It adds `Signed-off-by: Your Name <you@example.com>`, which certifies
  the [Developer Certificate of Origin](https://developercertificate.org/): you wrote it, or have the right to submit
  it. A check on each pull request reminds you if a commit is missing it.

## Code of conduct

This project follows its [code of conduct](CODE_OF_CONDUCT.md). Be kind and be precise.
