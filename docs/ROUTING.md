# Chip555 autorouter (preview)

`chip555 rutear` routes the connections that are still missing on a KiCad board, and nothing else. It is written
from scratch for Chip555 (it does not use Freerouting or any other router) and it is built for people who route by
hand: it is a helper for the boring part, not a replacement for your judgment.

## What it promises

- **It never touches what you routed.** Your tracks, vias, zones and footprints are fixed obstacles. A net you left
  half-routed is finished starting from your copper.
- **It never edits your file.** The result goes to `<board>-chip555.kicad_pcb` next to the original, together with a
  copy of the `.kicad_pro` (so KiCad uses your design rules). The original is byte-for-byte unchanged.
- **Everything new is in one group**, "Chip555 autoruta": select it or delete it at once in KiCad.
- **Every route is checked before it is accepted**, with exact geometry: clearance to other nets (from your
  netclasses), board edge, non-plated holes, keepout areas and drill-to-drill spacing. A route that fails stays as a
  ratsnest line, with the reason.
- With `kicad-cli` (KiCad 8 or later) installed, KiCad's own DRC runs on the original and on the copy, zones
  refilled, and only the errors that are new are reported.

## Use

```
chip555 rutear board.kicad_pcb --plan                 # what is missing
chip555 rutear board.kicad_pcb                        # route it into board-chip555.kicad_pcb
chip555 rutear board.kicad_pcb --redes "SDA,SCL,LED*" # only these nets
chip555 rutear board.kicad_pcb --no-tocar "USB_D*"    # never these
```

Or in `chip555.toml`, next to the project:

```toml
[ruteo]
no_tocar = ["USB_D+", "USB_D-", "XTAL*"]
capas    = ["F.Cu", "B.Cu"]
```

Open the copy in KiCad, press **B** to refill the zones, and run the DRC.

## How it works

1. **Board model.** All copper is read from the `.kicad_pcb` (KiCad 6–10): pads with their real shape and rotation,
   tracks, arcs, vias, zone fills, copper graphics, board outline, keepouts. Items of the same net that touch are
   grouped with union-find; the missing connections between groups are a minimum spanning tree, like KiCad's
   ratsnest.
2. **Grid.** Each routing layer becomes a grid (0.1 mm by default) where every cell knows who may use it: free, only
   one net, or nobody. Obstacles are inflated by clearance + half the track width + half a cell diagonal.
3. **Search.** A* (Hart, Nilsson & Raphael, 1968), the heuristic version of Lee's maze router (1961): 45° steps,
   two layers, vias, a preferred direction per layer and a small cost per turn. The target is the whole group of the
   other end (pads, your tracks, the new tracks of that net, its zone fill), so multi-pin nets grow as a tree.
4. **Fine pitch.** When a pad is boxed in by its neighbours (QFN, TSSOP), a short straight stub leaves it and is
   checked with exact geometry.
5. **Order.** Shortest nets first; inside a net, shortest connections first, recomputed after each one.
6. **Rip-up and reroute.** When a connection does not fit, a "soft" search may cross routes that Chip555 itself
   placed, paying a penalty per cell; never yours. The routes in the way are ripped up and their nets go back to the
   queue. Each connection may rip up at most twice, and the whole board has a budget, so it cannot loop. This is the
   simple form of the negotiation in PathFinder (McMurchie & Ebeling, 1995).
7. **Second pass.** What still does not fit is tried again on a grid twice as fine (0.05 mm).

The A\* search has two identical implementations: the reference one in Python and a fast one in Rust
(`rust/`, module `chip555_nucleo`). Both give exactly the same routes (a test checks it); the Rust one is used when
installed, and `CHIP555_RUTEO_PYTHON=1` forces Python. Build it with
`pip install maturin && maturin build --release -m rust/Cargo.toml` and install the wheel, or take the wheel the CI
builds for Windows, Linux and macOS.

Sources for every method: [REFERENCES.md](REFERENCES.md).

## Limits today

- Two layers (the outer ones). Vias go through all layers and respect inner-layer copper. A board the person routed
  on inner layers is where it completes least.
- It uses more vias than a person (about 15% more on the test boards).
- Custom pads are taken as their bounding rectangle (safe side for clearance). Round-rect and chamfered pads use
  their real shape.
- `.kicad_dru` custom rules are not read yet (KiCad's DRC still checks them).
- Differential pairs, length matching and impedance are not handled: leave those nets for yourself with `no_tocar`.

## Measuring it

`python dev/eval_ruteo.py` takes the open-source boards of `evals/placas.txt`, removes the tracks of their small
nets (2–6 pads, no zone) and routes them again. `--kicad` also writes the copies and runs KiCad's DRC on them.
`python dev/comparar_ratsnest.py` checks that Chip555's ratsnest matches KiCad's.
