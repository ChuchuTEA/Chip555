# Chip555

![tests](https://github.com/ChuchuTEA/Chip555/actions/workflows/tests.yml/badge.svg)

**Revisa tu placa de KiCad antes de mandarla a fabricar.** Chip555 lee tu esquemático o tu PCB y encuentra los errores que cuestan una placa: un RESET flotante, un diodo al revés, un pin de alimentación sin conectar, un I2C sin pull-ups, un chip alimentado por encima de su máximo absoluto, un símbolo casero con pines cruzados.

No inventa: cada hallazgo dice de dónde sale (las conexiones, el símbolo oficial de KiCad o una *Chip Card* sacada del datasheet), qué tan seguro es, **qué hacer**, y si encuentra el datasheet te muestra la página con el texto que lo justifica resaltado.

![Chip555 en el editor de placas de KiCad: clic en el botón, los hallazgos, clic en uno y se selecciona el componente](docs/chip555-kicad-es.gif)

<sub>Placa demo: [Easyduino Nano](https://github.com/Hanqaqa/Easyduino) de Hanqaqa (CERN-OHL-P-2.0), con un pin de GND pasado a +5V a propósito.</sub>

**Medido con 109 placas de código abierto**, de empresas y de la comunidad: encuentra el 98,4 % de los errores sembrados y da 0,07 falsas alarmas confirmadas por placa. De 20 errores reales que otros proyectos arreglaron en commits públicos, encuentra 6 (3 con reglas escritas después de estudiar el caso). Método y límites en el [informe de validación](docs/Chip555_Validation_Report.pdf) (en inglés).

> [English README](README.md)

## Para usar (no hace falta GPU ni IA)

```bat
git clone https://github.com/ChuchuTEA/Chip555 && cd Chip555
pip install -r requirements.txt
chip555 plugin          :: agrega el botón "Revisar con Chip555" a KiCad 7 a 10
chip555 revisar         :: o desde la terminal: te pide el archivo
```

- **En un pendrive, sin instalar nada:** descomprime `Chip555-portable-<versión>.zip` en el pendrive y en cualquier PC haz doble clic en **Revisar todo**: busca los proyectos de KiCad, los revisa todos y abre un índice. Los informes quedan en el pendrive. (Windows no deja que un pendrive arranque programas solo, así que es un doble clic.) Con el programa instalado: `chip555 revisar-todo`.
- **Desde KiCad (7 a 10):** botón *Revisar con Chip555* en el Editor de placas. Clic en un hallazgo → selecciona el componente. Se instala con `chip555 plugin`, o desde *Plugin and Content Manager → Instalar desde archivo* con el zip de los Releases (`chip555 --dev dev pcm` lo arma).
- **Corregir tu librería:** `chip555 arreglar MiLibreria.kicad_sym` muestra qué pines tienen el tipo o el nombre mal contra el símbolo oficial; con `--aplicar` lo corrige (con respaldo).
- **Desde el esquemático en cualquier versión (7+):** *Herramientas → Generar lista de materiales* con `kicad_plugin/chip555_bom.py` (el comando exacto lo muestra `chip555 plugin`).
- **Doble clic en `revisar.bat`** o arrastra el `.kicad_sch` / `.kicad_pcb` encima.

Deja `<proyecto>_revision.html` (para leer) y `.md` (para versionar) junto a tu proyecto. Con `--explicar` le suma una explicación en lenguaje simple escrita por un modelo de IA (Ollama local o tu propia clave); la revisión en sí nunca usa IA.

### Para agentes de IA (MCP)

`chip555 mcp` es un servidor MCP local: Claude, Cursor o un generador de placas revisan el diseño antes de darlo por terminado (`review_kicad_project`, `review_design` con un JSON de componentes y redes, `check_symbol`). `chip555 mcp --config` imprime el bloque para pegar. Detalle en [docs/MCP.md](docs/MCP.md).

### Qué revisa

| Sin datos externos (solo tus conexiones) | Con el símbolo oficial de KiCad | Con una Chip Card |
|---|---|---|
| RESET/BOOT y pines de alimentación flotantes · masa en una alimentación y al revés · diodos al revés · I2C sin pull-up · dos salidas en la misma red · redes de alimentación sin capacitor · salida de regulador sin capacitor · etiquetas que no llegan a ningún lado · símbolos con todos los pines `passive` (el ERC de KiCad no los puede chequear) | Tu símbolo contra el oficial, pin por pin (nombres alternativos como `~WP`/`IO2` no cuentan como error) · tipos eléctricos correctos aunque tu símbolo diga `passive` | Tensión de cada red contra el máximo absoluto y el rango de operación · nombres de pin contra el datasheet |

**Niveles:** `CONFIRMADO` lo dicen las conexiones (y una card revisada) · `PROBABLE` muy posible, pero puede estar resuelto de otra forma (pull-up interno, otra placa) · `INFO` para tener en cuenta. Una card generada por IA que nadie revisó **nunca** produce un `CONFIRMADO`.

**También en el informe:** el ERC y el DRC del propio KiCad cuando está `kicad-cli` 8 o posterior (sin repetir lo que Chip555 ya explica) y, desde el PCB, la pista más angosta de cada riel contra su corriente y la diferencia de largo del par USB.

**Dile lo que quisiste hacer (opcional).** Un `chip555.toml` junto al proyecto declara la tensión y la corriente de cada riel, por qué conector entra la alimentación y qué pines quedan sueltos a propósito. Así una falsa alarma se apaga con una razón escrita, no con una adivinanza, y el informe dice qué se apagó. Ejemplo: [`docs/chip555.ejemplo.toml`](docs/chip555.ejemplo.toml).

### Chip Cards y confianza

Las cards vienen en packs ([Chip555-packs](https://github.com/ChuchuTEA/Chip555-packs)) y se actualizan con `chip555 actualizar`. Cada una muestra su nivel: `generada` (IA) → `revisada` (una persona la comparó con el datasheet) → `verificada` (dos personas distintas). `chip555 estado` muestra qué tienes.

El pinout, cuando KiCad tiene el símbolo, sale de **tu instalación de KiCad** (exacto y sin redistribuir sus librerías); el modelo de IA solo aporta voltajes y notas.

## Para contribuir (modo `--dev`)

Generar cards necesita Ollama y una GPU (o una API key). Nada de esto aparece en el modo usuario.

```bat
set CHIP555_DEV=1
chip555 dev semillas "C:\ruta\a\tus\proyectos"   :: tus chips primero en la cola
chip555 dev cargador --max 20                    :: baja datasheets y genera cards
chip555 dev aprobar                               :: revisas cards contra el datasheet (suma confianza)
chip555 dev eval-cards                            :: precisión de extracción contra referencias
chip555 dev publicar                              :: arma packs_out/ → PR a Chip555-packs
```

| Herramienta (`dev/`) | Qué hace |
|---|---|
| `cargador_nocturno.py` | Busca en 6 distribuidores (DigiKey, Mouser, Nexar, Farnell, TME, LCSC), baja el datasheet, genera la card, toma el pinout de KiCad si existe, valida e indexa. Libera la GPU si abres un juego. |
| `aprobar_card.py` | Revisión humana: `generada → revisada → verificada`. |
| `eval_cards.py` · `eval_runner.py` | Evals de extracción (14 referencias, pin por pin) y de comportamiento del asistente. |
| `semillas_desde_kicad.py` | Lee tus `.kicad_sch` y prioriza sus chips. |
| `publicar_packs.py` | Arma los packs por categoría (CC BY 4.0) con su `index.json`. |
| `slack_bot.py` | Benny-HW: el asistente en Slack. |

Asistente con IA (opcional): `chip555 chat` abre la app de escritorio; `LLM_MODE=local` (Ollama) o `cloud` con tu API key.

## Arquitectura

```mermaid
flowchart LR
    K[.kicad_sch / .kicad_pcb] --> N[core/kicad · kicad_pcb<br/>netlist]
    N --> R[core/reglas<br/>sin IA]
    N --> S[core/simbolos<br/>librerías de KiCad]
    N --> C[core/kicad × Chip Cards]
    R & S & C --> REV[core/revision] --> OUT[plugin KiCad · CLI · Slack<br/>reporte .html/.md]
    subgraph dev [modo contribuidor]
      CN[cargador] --> PR[6 distribuidores] --> PDF[datasheet] --> LLM[Ollama / nube] --> CC[(Chip Cards)]
    end
    CC --> C
```

`Agent/core/` no importa Qt ni `ui/`: lo comparten el plugin, la CLI, la app, el bot y los evals. `python check_arch.py` lo verifica junto con el schema de todas las cards; `python -m pytest tests` corre 236 tests sin red ni GPU, en Windows y Linux en cada push. Mapa completo: [`MAP.md`](MAP.md).

## Licencias

Código: GPL-3.0 o posterior ([`LICENSE`](LICENSE)); para productos que no sean GPL hay otra licencia disponible, y los aportes de código entran con Apache-2.0 y `Signed-off-by` ([`LICENSING.md`](LICENSING.md)). Chip Cards: CC BY 4.0. Los datasheets son de sus fabricantes y **no** se redistribuyen: las cards guardan datos técnicos y el link a la fuente. Las librerías de KiCad se leen de tu instalación, no se copian. Todo lo de terceros, en [docs/THIRD_PARTY.md](docs/THIRD_PARTY.md).

¿Quieres ayudar? [CONTRIBUTING.md](CONTRIBUTING.md): reportar una falsa alarma, revisar una Chip Card contra su datasheet o revisar una traducción no requiere programar. [Código de conducta](CODE_OF_CONDUCT.md).

Hecho en San Luis, Argentina, por [Tomás Arancibia](https://linkedin.com/in/chuchutea20).
