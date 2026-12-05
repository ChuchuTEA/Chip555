# Chip555 for AI agents (MCP)

Chip555 ships an [MCP](https://modelcontextprotocol.io) server so that an AI agent can check a design before it
calls the job done. The review is deterministic: rules plus the official KiCad symbols, no AI involved, so the same
design always gets the same answer. It runs on your machine over stdio and works offline.

## Set it up

Print the exact configuration for your machine:

```
chip555 mcp --config          (installed with the Windows installer)
python chip555.py mcp --config   (from source, after pip install -r requirements.txt)
```

It prints something like this, with your paths:

**Claude Desktop** (`claude_desktop_config.json`) and **Cursor** (`.cursor/mcp.json`):

```json
{
  "mcpServers": {
    "chip555": {
      "command": "C:\\Users\\you\\AppData\\Local\\Programs\\Chip555\\chip555.exe",
      "args": ["mcp"]
    }
  }
}
```

**Claude Code**:

```
claude mcp add chip555 -- "C:\Users\you\AppData\Local\Programs\Chip555\chip555.exe" mcp
```

Chip555 needs the official KiCad symbol libraries to check symbols. If KiCad is installed they are found
automatically; otherwise set `KICAD8_SYMBOL_DIR` in the server's environment.

## Tools

| Tool | Use it for | Input |
|---|---|---|
| `review_kicad_project` | A KiCad design on disk | `path` to a `.kicad_sch`, `.kicad_pro`, `.kicad_pcb` or netlist `.xml`; `write_report` to leave an HTML report next to it |
| `review_design` | A circuit you generated in memory, without KiCad files | `design` as JSON (below) |
| `check_symbol` | Checking one chip's pinout before you use it | `pins` (number → name) plus `part_number` or `symbol` |
| `trace_net` | "Where does I2C_SDA go?": every pin on a net, or the net of a pin | `path`, plus `net` (name) or `pin` (`U1.21`) |

All three accept `language` (`en`, `es`, `pt`, `fr`, `de`, `ru`, `zh`, `ja`); findings come in English or Spanish.

Each finding has a `level`, the `ref` and `pin`, a `message`, and usually `evidence` and a `fix`:

- **CONFIRMED**: the connections prove it. Fix it.
- **LIKELY**: very probably wrong. Check it, or explain why it is fine.
- **INFO**: context (verified symbols, parts without data). Only returned with `include_info`.

## The JSON design format

```json
{
  "components": [
    {"ref": "U1", "symbol": "MCU_ST_STM32F0:STM32F030F4Px", "value": "STM32F030F4P6"},
    {"ref": "R1", "value": "10k"},
    {"ref": "D1", "symbol": "Device:D_Schottky", "value": "SS14"},
    {"ref": "U2", "value": "MYCHIP-01", "pins": {"1": "VDD", "2": {"name": "GND", "type": "power_in"}}}
  ],
  "nets": {
    "+3V3": ["U1.16", "R1.1", "U2.1"],
    "GND":  ["U1.15", "U2.2"]
  }
}
```

- `symbol` is a symbol from the official KiCad libraries (`Library:Name`). Pin names and electrical types come
  from it, the same way KiCad does it.
- Without `symbol`, give `pins` (number → name, optionally with the KiCad electrical type: `power_in`,
  `power_out`, `input`, `output`, `bidirectional`, `passive`, `no_connect`...). Without either, Chip555 looks up the
  official symbol by part number; if there is none, the part is checked by its connections only.
- Resistors, capacitors and inductors (`R`, `C`, `L` references) need nothing else.
- Symbol pins that appear in no net count as unconnected, as in KiCad.
- Name supply nets by voltage (`+3V3`, `+5V`, `VBUS`, `GND`) so the voltage rules can apply.

## A good loop for an agent

1. Generate or edit the schematic.
2. Call `review_design` (or `review_kicad_project`).
3. Fix every CONFIRMED finding and either fix or justify every LIKELY one.
4. Review again until there are no CONFIRMED findings.
5. Tell the user what is left and why.

Chip555 does not replace KiCad's ERC/DRC or a human review. What it checks and how well is measured in
[the validation report](Chip555_Validation_Report.pdf).

## Optional: a plain-language explanation for humans

`chip555 revisar board.kicad_sch --explicar` adds a short explanation to the report, written by an AI model from
the findings (it does not add findings). With `EXPLICAR_API_KEY` it uses any OpenAI-compatible API (set
`EXPLICAR_URL` and `EXPLICAR_MODELO`); without a key it uses a local Ollama model. Only the text of the findings is
sent, never the design file. Agents do not need this: they already are the explanation layer.
