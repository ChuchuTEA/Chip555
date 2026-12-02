# CHIP-555

![tests](https://github.com/ChuchuTEA/Chip555/actions/workflows/tests.yml/badge.svg)

**Agente de IA para hardware que no inventa datos.** Responde preguntas de electrónica, revisa esquemáticos y capturas de PCB citando *Chip Cards*: fichas JSON verificables extraídas de datasheets reales. Si no tiene el dato, lo dice (`NO_DATOS`) en vez de adivinar un pin.

Corre **100 % local** (Ollama, sin internet ni costo) o en la nube (Gemini), y vive en tu escritorio y en Slack como **Benny-HW**.

> *English:* CHIP-555 is a local-first hardware AI agent. It answers electronics questions and reviews schematics by grounding every pin and voltage in verifiable JSON "Chip Cards" extracted from real datasheets — and says `NO_DATOS` instead of hallucinating. Indexed with SQLite FTS5 (tested at 1M+ cards), fed nightly from distributor APIs, and gated by behavioral and extraction evals.

<!-- TODO: GIF de Benny-HW respondiendo en Slack (docs/demo.gif) -->

## Qué hace

- **Responde con fuente.** Cada dato técnico sale de una Chip Card y se cita. Las cards generadas automáticamente se marcan `verified: false` y el agente avisa cuando las usa.
- **Revisa capturas.** Pegás un esquemático, un DRC o una foto de la placa y lo analiza con las cards de los componentes que aparecen.
- **Escala.** Las cards viven en un índice SQLite FTS5: a cada pregunta solo se adjuntan las 5 relevantes. Medido: ~140 ms por búsqueda con más de 1 millón de cards.
- **Crece solo.** Un cargador nocturno busca componentes en 6 distribuidores (DigiKey, Mouser, Nexar/Octopart, Farnell, TME, LCSC), baja el datasheet, genera la card, la valida y la indexa.
- **Revisa tu esquemático de KiCad.** `python revisar_kicad.py placa.kicad_sch` cruza cada conexión real con las Chip Cards: pines de control flotantes, chips alimentados por encima de su máximo, símbolos con pines cruzados, I2C sin pull-ups, redes sin desacoplo. Cada hallazgo dice si está CONFIRMADO o es PROBABLE.
- **Híbrido.** `LLM_MODE=local | cloud | auto`: Ollama para lo rutinario y privado, Gemini cuando hace falta potencia o paralelismo.

## Arquitectura

```mermaid
flowchart LR
    U[Pregunta / captura] --> APP[App PyQt6] & BOT[Benny-HW · Slack]
    APP & BOT --> P[core/prompt]
    P --> SK[skills/*.md]
    P --> IX[(cards_index.db<br/>SQLite FTS5)]
    P --> LLM[core/llm<br/>Ollama · Gemini]
    CN[cargador_nocturno] --> PR[core/proveedores<br/>6 distribuidores]
    PR --> CN
    CN --> PDF[datasheet PDF<br/>pdfplumber · visión] --> LLM
    CN --> SC[card_schema<br/>validar] --> CC[chip_cards/*.json] --> IX
```

Regla dura (*Arquitectura Dune*): `Agent/core/` no importa Qt ni `ui/`, así lo comparten la app, el bot, los evals y el cargador. `python check_arch.py` lo verifica junto con el schema de todas las cards. Mapa completo para humanos y agentes: [`MAP.md`](MAP.md).

## Empezar

```bash
git clone <este repo> && cd chip555
pip install -r requirements.txt
ollama pull qwen3.5:9b            # o cualquier modelo de Ollama
cp .env.example .env              # completá lo que uses
python Agent/main.py              # app de escritorio
python slack_bot.py               # Benny-HW en Slack (ver slack_manifest.json)
```

| Comando | Para qué |
|---|---|
| `python check_arch.py` | Valida arquitectura y todas las Chip Cards |
| `python -m pytest tests` | 64 tests sin red ni GPU (también corren solos en GitHub en cada push, Windows y Linux) |
| `python eval_runner.py` | Eval de comportamiento: pinout, alertas, trampas de alucinación |
| `python eval_cards.py --extractor todos` | Eval de extracción: regenera cards de referencia y compara pin por pin |
| `python cargador_nocturno.py --estado` | Distribuidores activos y estado de la cola |
| `python cargador_nocturno.py --max 5` | Genera 5 cards nuevas |

## Evals

| Eval | Qué mide | Resultado |
|---|---|---|
| `eval_runner.py` | 5 casos: conteo de pines, `[ALERTA]` de seguridad, voltaje operativo vs absoluto, chip no cargado → `NO_DATOS`, no inventar fuentes | 5/5 con `qwen3.5:9b` local |
| `eval_cards.py` | Extracción de datasheets reales (14 referencias; los números de la derecha son de las primeras 5) (LM555, LM358, LM7805, AMS1117, TP4056) vs. referencias revisadas, pin por pin y voltajes | vision **97.2** · plumber 92.8 · pypdf 90.3 (`qwen3.5:9b` local) |

## Chip Card

```json
{
  "schema_version": "1.0", "part_number": "LM555", "manufacturer": "Texas Instruments",
  "verified": true, "source": { "datasheet_rev": "SNAS548D", "url": "https://www.ti.com/lit/ds/symlink/lm555.pdf" },
  "abs_max_ratings": { "vcc_max_v": 18.0 }, "operating_conditions": { "vcc_min_v": 4.5, "vcc_max_v": 16.0 },
  "pinout": [ { "pin": 4, "name": "RESET", "type": "Input", "desc": "Activo bajo; a VCC si no se usa" } ],
  "common_pitfalls": [ "Dejar RESET flotante causa reinicios aleatorios." ]
}
```

## Roadmap

- [x] Lector de esquemáticos KiCad (netlist → cruce con Chip Cards)
- [x] Golden set de `eval_cards.py`: 14 componentes de 10 categorías
- [ ] Revisión de esquemáticos desde Benny-HW (subís el `.kicad_sch` a Slack)
- [ ] Chips de más de 20 pines con precisión suficiente para entrar sin revisión
- [ ] Niveles lógicos entre chips (salida de 5 V a entrada de 3,3 V)
- [ ] Bot de revisión de PR para proyectos KiCad

## Datasheets y licencia

El código es MIT ([`LICENSE`](LICENSE)). Los datasheets son de sus fabricantes: este repo **no** los redistribuye; las Chip Cards guardan datos técnicos y el link a la fuente original.

Hecho en San Luis, Argentina, por [Tomás Arancibia](https://linkedin.com/in/chuchutea20).
