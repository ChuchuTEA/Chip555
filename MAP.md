# CHIP-555 — Feature Map (Arquitectura Dune)

Mapa del proyecto para humanos y agentes de IA (locales o en la nube). **Leer antes de tocar código.**

## Reglas de Frontera (Duras)
- `Agent/core/` NUNCA puede importar nada de `Agent/ui/`. La dependencia va solo `ui → core`.
- `Agent/core/` no usa Qt (nada de PyQt6): así lo pueden importar la app, el eval y el bot de Slack.
- Toda nueva lógica de hardware, datasheets, validación o packs vive en `Agent/core/`.
- Toda ventana, widget, animación o hilo `QThread` vive en `Agent/ui/`.
- Imports internos siempre absolutos desde `Agent/`: `from core.config import ...`, `from ui.mascot import ...`.
- Los datos (`datasheets/`, `chip_cards/`, `skills/`, `config.json`, `bom.csv`) viven en la **raíz**, nunca dentro de `Agent/`.
  Las rutas salen de `core/config.py` (`BASE_DIR`) y `core/chip_cards.py` (`CARDS_DIR`), las dos con `parents[2]`.
- El núcleo en Rust (`rust/`) es opcional y tiene que dar exactamente lo mismo que `Agent/core/ruteo/busqueda.py`.
- Ningún `.py` suelto fuera de `Agent/`, `dev/`, `kicad_plugin/` y `tests/` (salvo `chip555.py`, `revisar_kicad.py`, `instalar_plugin_kicad.py` y `check_arch.py`).
- Antes de cerrar cualquier cambio, correr `python check_arch.py` y `python -m pytest tests`.
- Todo arreglo de un bug viene con su test en `tests/` (así no vuelve).

## Árbol
```
agente-hw/
├── chip555.py · chip555.bat · revisar_kicad.py · revisar.bat · instalar_plugin_kicad.py   ← modo usuario
├── kicad_plugin/  chip555/ (acción IPC: plugin.json, chip555_revisar.py, icono.png) · chip555_bom.py
├── dev/           ← modo contribuidor: cargador_nocturno, semillas_desde_kicad, aprobar_card, eval_runner,
│                    eval_cards, publicar_packs, slack_bot, eval_ruteo, comparar_ratsnest
├── MAP.md · check_arch.py · semillas.txt · *.bat (cargador_nocturno, iniciar_bot, verificar) · .env.example
├── cargador.db · cards_index.db · logs/   (generados, no se suben)
├── skills/ · datasheets/ · chip_cards/ · chip_cards_revisar/ · evals/golden/ · tests/ · .github/workflows/
└── Agent/
    ├── main.py
    ├── core/  (config, env, locales, chip_cards, card_schema, card_index, cargador, packs, skills_loader,
    │          prompt, ollama_client, llm, proveedores/, kicad, kicad_pcb, reglas, simbolos, revision, pines,
    │          modo_juego, formato_slack, ruteo/)
    └── ui/    (ui_chat, ai_worker, mascot, animations, dialogs, pack_thread, ruteo_thread)
```

## Mapa de Módulos
| Módulo | Responsabilidad |
| :--- | :--- |
| `Agent/main.py` | Punto de entrada. Carga la API key y lanza `ConsoleApp`. |
| `Agent/core/config.py` | Rutas (`DATASHEETS_DIR`, `BOM_FILE`), `MODELO`, `SYSTEM_PROMPT` y preferencias (`config.json`). |
| `Agent/core/prompt.py` | `armar_system_prompt(consulta)` y `cards_para_mensaje()`: única forma de armar el prompt (skills → índice → cards relevantes → BOM). |
| `Agent/core/card_index.py` | Índice SQLite FTS5 de Chip Cards (`cards_index.db` en la raíz). `buscar(texto, k)`: por número de parte o por texto. |
| `Agent/core/llm.py` | Backend híbrido: `chat(messages)` con `LLM_MODE` = `local` (Ollama), `cloud` (Gemini) o `auto` (local y si falla, nube). |
| `Agent/core/card_schema.py` | Reglas del schema 1.0 (`validar`, `VACIA`). Lo usan `check_arch.py`, el cargador y `/card`. |
| `Agent/core/proveedores/` | Un adaptador por distribuidor (DigiKey, Mouser, Nexar, Farnell, TME, LCSC). Se activan solos si hay key en `.env`. |
| `Agent/core/cargador.py` | Cola en `cargador.db` → bajar datasheet → extraer texto → generar card `verified:false` → validar → indexar. |
| `Agent/core/kicad.py` | Revisión de esquemáticos: netlist de KiCad × Chip Cards → hallazgos CONFIRMADO / PROBABLE / INFO. |
| `Agent/core/reglas.py` | Reglas sin IA ni cards sobre la netlist: flotantes, alimentación cruzada, diodos, I2C, salidas, desacoplo. |
| `Agent/core/kicad_pcb.py` | Netlist desde el `.kicad_pcb` (KiCad 6–10) sin kicad-cli. |
| `Agent/core/kicad_sch.py` | Lector propio de `.kicad_sch` (KiCad 6–10): hojas jerárquicas, buses, varias hojas de primer nivel. |
| `Agent/core/sugerencias.py` | Qué hacer con cada hallazgo (texto fijo por tipo de regla). |
| `Agent/core/traduccion.py` | Idioma de los informes: armazón en 8 idiomas, hallazgos y sugerencias español → inglés por molde. |
| `Agent/core/evidencia.py` | Busca en el datasheet la frase que respalda un hallazgo y recorta la página resaltada. |
| `Agent/core/arreglar.py` | `chip555 arreglar`: corrige una librería `.kicad_sym` contra los símbolos oficiales. |
| `Agent/core/netlist_json.py` | Diseño en JSON (componentes + redes) → Netlist. Lo usan el servidor MCP y la eval de HeyPCB. |
| `Agent/core/servidor_mcp.py` | `chip555 mcp`: herramientas para agentes de IA (`review_kicad_project`, `review_design`, `check_symbol`). |
| `Agent/core/intencion.py` | `chip555.toml`: rieles, corrientes, entradas de alimentación y pines sueltos a propósito que declara el diseñador. |
| `Agent/core/kicad_erc.py` | El ERC y el DRC de KiCad (kicad-cli 8+) dentro del informe, sin repetir lo que Chip555 ya explica. |
| `Agent/core/pistas.py` | Ruteo desde el `.kicad_pcb`: ancho de pista contra la corriente declarada (IPC-2221) y pares USB. |
| `Agent/core/revision_lote.py` | `chip555 revisar-todo`: busca los proyectos de la PC, revisa todos y arma un índice (modo pendrive). |
| `Agent/core/ruteo/` | Autorruteador propio (cap. 9, `chip555 rutear`): rutea solo lo que falta, nunca toca lo ruteado a mano, escribe una copia. |
| `Agent/core/ruteo/modelo.py` | La placa para rutear: cobre, conectividad (union-find) y ratsnest (árbol mínimo entre grupos), sin kicad-cli. |
| `Agent/core/ruteo/reglas_diseno.py` | Netclasses del `.kicad_pro`: separación, ancho, vía; asignaciones y patrones. |
| `Agent/core/ruteo/geometria.py` | Cápsulas y polígonos: distancias exactas para la verificación y la conectividad. |
| `Agent/core/ruteo/grilla.py` | La placa en celdas por capa, con el dueño de cada celda (libre, una red, prohibida). |
| `Agent/core/ruteo/busqueda.py` | A* en la grilla: 45°, dos capas, vías, dirección preferida por capa. |
| `Agent/core/ruteo/rutear.py` | Orden de las redes, salida de pads finos, arrancar y volver a rutear lo propio, segunda pasada fina, verificación y resumen. |
| `Agent/core/ruteo/verificar.py` | Separación exacta de lo nuevo contra cobre, borde, agujeros, áreas prohibidas y taladros. |
| `Agent/core/ruteo/escribir.py` | Copia `<placa>-chip555.kicad_pcb`: el original byte por byte + lo nuevo en el grupo "Chip555 autoruta". |
| `Agent/core/ruteo/cli.py` | `chip555 rutear` (`--plan`, `--redes`, `--no-tocar`, `[ruteo]` del toml) y DRC de KiCad antes/después. |
| `Agent/core/ruteo/criticas.py` | Redes críticas que quedan para el diseñador (pares, cristal, FB, antena, rieles ≥ 1 A) y ancho IPC-2221 por corriente. |
| `Agent/core/ruteo/en_vivo.py` | Rutear la placa abierta en KiCad por la IPC API: foto con `save_as`, ruteo, y un solo commit (un Ctrl+Z). |
| `rust/` | Núcleo opcional en Rust (`chip555_nucleo`, PyO3 + maturin): el mismo A* que `busqueda.py`, mismo resultado y unas 3 veces más rápido. |
| `Agent/core/explicacion.py` | `--explicar`: resumen en lenguaje simple con Ollama o una API compatible con OpenAI (opcional). |
| `Agent/core/actualizaciones.py` | Aviso de versión nueva: una consulta por día al último release. |
| `Agent/core/simbolos.py` | Librerías de símbolos de KiCad (.kicad_sym/.lib): búsqueda por número de parte, comparación pin por pin, pinout exacto para el cargador. |
| `Agent/core/revision.py` | `revisar_archivo()`: el motor común de CLI, plugin y bot; reporte .md y .html. |
| `Agent/core/pines.py` | `mismo_nombre()`: equivalencia de nombres de pin (la usan el eval y el lector de KiCad). |
| `Agent/core/modo_juego.py` | Si hay un juego abierto, el cargador libera la GPU y espera. |
| `Agent/core/formato_slack.py` | Markdown → mrkdwn de Slack (tablas a bloque de código). |
| `Agent/core/env.py` | `cargar_env()`: lee `.env` (tokens, `LLM_MODE`, modelos). |
| `Agent/core/ollama_client.py` | `chat()` sin Qt, `debe_pensar()`, `OLLAMA_URL`, `DEFAULT_MODEL`. |
| `Agent/core/chip_cards.py` | Carga y guardado de Chip Cards JSON (`CARDS_DIR`, `CARD_EXTRACT_PROMPT`). |
| `Agent/core/packs.py` | Catálogo, `instalar_pack()` y `remover_pack()`. |
| `Agent/core/skills_loader.py` | Lee `skills/*.md` y arma el bloque `### ACTIVE SKILLS` (lo usan la app y el eval). |
| `Agent/core/locales.py` | Textos en 8 idiomas (en, es, pt, fr, de, ru, zh, ja) y detección del idioma del sistema. |
| `Agent/ui/ui_chat.py` | Consola principal PyQt6, comandos slash y drag & drop. |
| `Agent/ui/ai_worker.py` | Hilos de Gemini (`LoaderThread`, `QueryThread`, `DropUploadThread`) y Ollama local (`OllamaQueryThread`, con think auto/on/off). |
| `Agent/ui/mascot.py` | Canvas de la mascota CHIP-555 (`Chip555Canvas`) con estados `IDLE`/`THINKING` y sub-estados. |
| `Agent/ui/dialogs.py` | `ApiKeyDialog` (ventana para pegar la API key). |
| `Agent/ui/ruteo_thread.py` | `RuteoThread`: `/rutear` en la consola sin congelar la ventana. |
| `Agent/ui/pack_thread.py` | `PackInstallThread`: corre `instalar_pack()` sin congelar la ventana. |
| `Agent/ui/animations.py` | Dibujo frame a frame de la mascota (`dibujar_chip555`). |
| `skills/` | Reglas modulares en Markdown que se inyectan al prompt (Gemini y Ollama). |
| `slack_bot.py` | Benny-HW: bot de Slack (Socket Mode) que usa `core/` + Ollama. Tokens en `.env`. |
| `cargador_nocturno.py` | CLI del cargador: `--estado`, `--dry-run`, `--max N`, `--horas H`. El `.bat` lo lanza el Programador de tareas. |
| `semillas.txt` | Qué buscar primero (`prioridad \| consulta`), personal y fuera de git; sin él se usa `semillas.ejemplo.txt`. Los MPN de `bom.csv` van antes que todo. |
| `revisar_kicad.py` | `python revisar_kicad.py placa.kicad_sch` → `placa_revision.md`. Sale con código 1 si hay alertas confirmadas. |
| `publicar_packs.py` | Arma `packs_out/` para el repo de datos `ChuchuTEA/chip555-packs`. |
| `aprobar_card.py` | Pasa cards de `chip_cards_revisar/` (chips de más de 20 pines) a la base. |
| `tests/` | 89 tests sin red ni GPU; corren en GitHub Actions (Windows + Linux) en cada push. |
| `eval_runner.py` | Eval Playbook: corre casos contra Ollama local y da un puntaje (`python eval_runner.py [modelo]`). |

## Comandos Slash Disponibles
- `/model ollama [modelo]` · `/model gemini`: cambia el backend entre local y nube.
- `/card <componente>`: extrae una Chip Card JSON de los PDFs cargados.
- `/pack list|install|remove`: gestiona los paquetes de componentes.
- `/capture` (`/captura`, `/cam`): recorte de pantalla para análisis visual.
- `/pin`, `/reload`, `/lang`, `/key`, `/clear`, `/help`, `/exit` (`/salir`, `/quit`).

## Cómo llegan las Chip Cards al modelo
- NUNCA se vuelcan todas al prompt (no escala). Cada pregunta busca en `cards_index.db` las 5 más relevantes.
- Si la pregunta nombra un número de parte que no está indexado, no se adjunta ninguna card → el modelo responde `NO_DATOS` / `SIN CARD`.
- El índice se sincroniza solo (al arrancar, al guardar con `/card`, al instalar o borrar packs). Se puede borrar `cards_index.db` sin miedo: se reconstruye.

## Cargador nocturno (cómo crece la base)
1. Busca cada consulta de `bom.csv` + `semillas.txt` en los distribuidores activos, respetando su límite diario.
2. Encola cada componente nuevo (dedupe por número de parte; lo ya indexado se saltea).
3. Por cada uno: baja el PDF (máx 30 MB) → elige las páginas útiles (pinout, abs max, operating) → genera la card con el modelo activo (`LLM_MODE`).
4. Fuerza `verified:false`, la URL real del datasheet y `pinout`; valida con `card_schema`; guarda en `chip_cards/auto/<fabricante>/` y la indexa al instante.
5. Errores permanentes (no es PDF, escaneado) → `descartada`. Temporales → se reintentan en otra corrida (máx 3).

## Chip Card (schema 1.0)
Campos obligatorios: `schema_version`, `part_number`, `manufacturer`, `category`, `packages`,
`verified`, `source{datasheet_rev,url}`, `abs_max_ratings`, `operating_conditions`,
`interfaces`, `decoupling_and_layout`, `pinout`, `common_pitfalls`.
- El archivo se llama igual que `part_number` + `.json`. `pack.json` es metadata del pack, no una card.
- Física: `vcc_min_v < vcc_max_v` (operación) y `vcc_max_v` operativo ≤ `vcc_max_v` absoluto.

## Dónde tocar según la feature
| Quiero... | Archivo |
| :--- | :--- |
| Cambiar el modelo o el prompt del sistema | `core/config.py` |
| Agregar un idioma o un texto | `core/locales.py` |
| Cambiar el formato de la Chip Card | `core/chip_cards.py` + este MAP + `check_arch.py` |
| Sumar un distribuidor | nuevo `core/proveedores/<nombre>.py` + agregarlo a `TODOS` en `__init__.py` |
| Cambiar qué se carga primero | `semillas.txt` |
| Agregar un pack | `core/packs.py` (`CATALOGO_LOCAL`) |
| Agregar un comando `/algo` | `ui/ui_chat.py` |
| Cambiar el backend de IA | `core/llm.py` + `LLM_MODE` en `.env` (bot/eval); `ui/ai_worker.py` (app) |
| Cambiar cómo se buscan las cards | `core/card_index.py` |
| Agregar una regla de revisión de esquemáticos | `core/reglas.py` + su molde en `core/traduccion.py` + `core/sugerencias.py` + test (ver CONTRIBUTING.md) |
| Agregar una referencia al eval | `evals/golden/<MPN>.json` verificada contra el datasheet, `revisado: true` |
| Agregar una regla de comportamiento | nuevo `skills/<nombre>.md` |
| Agregar un caso de prueba | `eval_runner.py` (`CASOS`) |
| Cambiar cómo responde Benny-HW en Slack | `slack_bot.py` (el contenido sale de `core/` y `skills/`) |
| Tocar la mascota | `ui/mascot.py`, `ui/animations.py` |

## Pendientes
- [ ] Hacer público `chip555-packs` (sin eso, `chip555 actualizar` solo le funciona al dueño).
