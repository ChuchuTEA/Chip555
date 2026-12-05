# Licenses and third-party material

Chip555's own code is under the [GPL-3.0-or-later](../LICENSE) ([LICENSING.md](../LICENSING.md)). Its Chip Cards are under CC BY 4.0 in
[chip555-packs](https://github.com/ChuchuTEA/chip555-packs). This page lists everything else it uses, and what it
deliberately does **not** include.

## What Chip555 does not redistribute

| Material | License or owner | How Chip555 uses it |
|---|---|---|
| Datasheets | Their manufacturers | Never stored in the repo or the packs. Cards keep facts and a link (`source.url`). The loader keeps a local copy on the user's own PC (`datasheets/cache`, ignored by git). |
| KiCad symbol libraries | CC-BY-SA 4.0 (with KiCad's exception for designs) | Read from the user's own KiCad installation at run time. Pinouts taken from them are removed before a card is published, and the packs CI rejects them. |
| Boards used in the benchmark | Each project's own license | `evals/placas.txt` lists repo and path; `dev/bajar_placas.py` downloads them to an ignored folder. Only results are published. |
| Boards from HeyPCB | Their authors, HeyPCB terms | Opened one by one, stored in the ignored `evals/cache/`; only results are published. |
| Real-world errors | Each project's own license | `evals/errores-reales.csv` holds links to public commits, not the designs. |

The two PDFs in `tests/fixtures/` are invented datasheets generated with ReportLab for the tests.

## What the Windows installer contains

`chip555.exe` is built with PyInstaller and includes:

| Component | License |
|---|---|
| Python runtime and standard library | PSF License |
| Tcl/Tk (file dialog) | Tcl/Tk license (BSD-style) |
| MCP Python SDK (`mcp`) and its dependencies (pydantic, anyio, httpx, starlette…) | MIT / BSD / Apache-2.0 |
| pypdfium2 and PDFium (datasheet evidence in reports) | Apache-2.0 / BSD-3-Clause |
| Pillow (images in reports) | MIT-CMU |
| PyInstaller bootloader | GPL-2.0 with an exception that allows distributing the built program under any license |

The installer itself is built with [Inno Setup](https://jrsoftware.org/isinfo.php) (Inno Setup License), including its
Chinese (Simplified) translation file in `instalador/idiomas/`. The mascot and the icon are original to Chip555.

The installer does **not** contain PyQt6 (GPL-3.0), which is only used by the optional desktop app when run from
source.

## Optional dependencies (from source)

| Package | License | Used for |
|---|---|---|
| PyQt6 | GPL-3.0 | Desktop assistant app (`chip555 chat`), from source only |
| google-genai | Apache-2.0 | Cloud model for the assistant and the card loader |
| slack-bolt | MIT | Benny, the Slack bot |
| pypdf | BSD-3-Clause | Reading datasheets in the loader |
| pdfplumber | MIT | Pinout tables in the loader |
| pypdfium2 (PDFium) | Apache-2.0 / BSD-3-Clause | Rendering datasheet pages for the evidence in reports |
| Pillow | MIT-CMU | Images in the reports |
| mcp | MIT | `chip555 mcp` |
| pytest, reportlab | MIT, BSD | Tests and test fixtures |

All of these licenses are compatible with the GPL-3.0 (Apache-2.0 is compatible with version 3, not with version 2;
Chip555 uses version 3 or later).

AI models (Ollama models, or an API the user configures) are chosen and run by the user; Chip555 does not ship any.
The review itself does not use AI.

## Names

KiCad is a trademark of the KiCad project. Chip555 is an independent project and is not affiliated with or endorsed
by KiCad, HeyPCB, or any component manufacturer.
