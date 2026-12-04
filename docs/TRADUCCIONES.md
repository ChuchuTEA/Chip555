# Translations / Traducciones

Chip555 speaks 8 languages: Spanish, English, Portuguese, French, German, Russian, Chinese (Simplified) and
Japanese. The Spanish and English texts are written by the maintainer. The other six were drafted with an AI
assistant and **have not been reviewed by a native speaker yet**. If you speak one of them, a review is one of the
most useful first contributions you can make.

| What | File | es | en | pt | fr | de | ru | zh | ja |
|---|---|---|---|---|---|---|---|---|---|
| Installer (Windows) | `instalador/chip555.iss`, sections `[Messages]` and `[CustomMessages]` | ✓ | ✓ | review | review | review | review | review | review |
| Report frame (titles, counts, legend, one-line verdict, KiCad window) | `Agent/core/traduccion.py`, `_T` | ✓ | ✓ | review | review | review | review | review | review |
| Findings and suggestions | `Agent/core/traduccion.py`, `_HALLAZGOS` and `_SUGERENCIAS` | ✓ | ✓ | — | — | — | — | — | — |

"—" means the findings are shown in English for now. Adding a language there is welcome too.

## How to help

1. Open the file and find your language code (`pt`, `fr`, `de`, `ru`, `zh`, `ja`).
2. Fix what reads wrong or unnatural. Keep the `{placeholders}` and `%n` (line break) exactly as they are.
3. Open a pull request titled `Translation review: <language>`, or an issue with your corrections if you prefer.

Electronics terms matter more than style: if a word is not what an engineer in your country would say (for
example "pull-up", "decoupling", "catch diode"), please change it.

## Para el que mantiene el proyecto

- Si agregás una regla nueva en `reglas.py` o `kicad.py`, sumá su molde en `_HALLAZGOS` (español → inglés).
  `tests/test_traduccion.py` cuenta los mensajes y avisa si falta uno.
- El instalador elige el idioma al empezar y lo guarda en `idioma.txt`; Chip555 lo lee como `CHIP555_LANG`.
  Instalado desde el código, poné `CHIP555_LANG=en` (o el que quieras) en el `.env`.
