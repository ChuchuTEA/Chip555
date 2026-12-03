"""Errores reales: ¿Chip555 encuentra en la versión ANTERIOR a un commit de arreglo el error que ese commit arregló?

Casos = commits públicos de proyectos KiCad cuyo mensaje describe un arreglo de conexiones (diodo al revés, VDD/VSS
cruzados, SDA/SCL, BOOT0, CC del USB-C...). Se clona cada repo, se revisa el .kicad_pcb antes y después, y se listan
los hallazgos que desaparecen con el arreglo. Resultados y límites: evals/errores-reales.md.
Uso:  python dev/eval_errores_reales.py     (necesita git; clona en evals/errores_reales/, no se sube)
"""
import json, os, re, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'Agent'))
from core.kicad_pcb import leer_pcb, completar_pines
from core.reglas import revisar_reglas
from core.simbolos import Indice
ofi = Indice.oficial()
ofi = ofi if len(ofi) else None
os.makedirs(ROOT / 'evals' / 'errores_reales', exist_ok=True)
os.chdir(ROOT / 'evals' / 'errores_reales')
CASOS = [l.split(None, 2) for l in """techana/psu-breakout c7148308 D8 catch diode reversed
jhitesma/cosmac-color-life 5b122e13 reversed reset diode
sofia-pacheco/TALAVERA-v1-TestBench 33a10708 reverse-polarity diode backwards
h3nr1-d14z/RPi-Cyberdeck 43bea41a fix reversed diodes
eelstretching/universal-strip-controller 7bbc282e SDA/SCL swap and floating I2C pins
andrewcnjuguna/esp32-bme680 cd9e0bc5 SDA/SCL swap, 3V3 connection
Astrelis-Nav/SWARM_COMMs c3c97b90 swap VDD/VSS supply nets
gustebeast/public-steel-guitar dc270c78 BOOT0 floating
sideburn/fujinet-xebook-kicad ac25d30a missed second USB-C CC pulldown
zdeager/powermod 2da01357 USB-C CC pins
alxgmpr/adum4165-isolator e6da7714 D5 polarity, GND2 no-connect, VDD1 typing
mburger89/SMK_test_board 1949c93b diode polarity
magic-alt/fpga-servo 9c4fecb5 diode polarity and serial ADC grounding
d3athstr/office-status-lights ea439e27 reversed diode polarity
Tonio5978/open-ambient-sensor d24d8553 Q1 reverse-polarity orientation
felixfelix-bot/balloon-fresh dfbf6ec5 SX1280 symbol real pinout
TA4RX-SP9AQG/WaveRig cbad9e00 schematic connectivity, MAX3421E pinout
Monotoba/j48-gal-programmer aaa7cc73 U1 pin numbers
vgroenhuis/SensorTestSetup 01dccb1d five pinout errors fixed
HelaFaye/SlimeVR-Tracker-ESP-Hardware a804c090 ATtiny412 pinout""".splitlines()]
res = {}
for repo, sha, desc in CASOS:
    d = Path(repo.replace("/", "_"))
    if not d.exists():
        r = subprocess.run(["git","clone","-q","--filter=blob:none","--no-checkout",f"https://github.com/{repo}",str(d)],capture_output=True,text=True,timeout=300)
        if r.returncode: res[repo]={"estado":"no se pudo clonar"}; print(repo,"✗ clon"); continue
    g = lambda *a: subprocess.run(["git","-C",str(d),*a],capture_output=True,text=True,timeout=300).stdout
    full = g("rev-parse", sha).strip()
    if not full: res[repo]={"estado":"commit no encontrado"}; print(repo,"✗ sha"); continue
    cambiados = [f for f in g("show","--name-only","--format=",full).splitlines() if f.endswith((".kicad_pcb",".kicad_sch"))]
    pcbs = [f for f in g("ls-tree","-r","--name-only",full+"^").splitlines() if f.endswith(".kicad_pcb")]
    out = {"desc": desc, "cambiados": cambiados, "pcbs_antes": pcbs}
    for p in pcbs[:3]:
        antes = g("show", f"{full}^:{p}")
        despues = g("show", f"{full}:{p}")
        if "pinfunction" not in antes and "(pad" not in antes:
            continue
        Path("a.kicad_pcb").write_text(antes); Path("b.kicad_pcb").write_text(despues or antes)
        try:
            na, nb = leer_pcb(Path("a.kicad_pcb")), leer_pcb(Path("b.kicad_pcb"))
        except Exception as e:
            out[p] = f"error {e}"; continue
        completar_pines(na, ofi); completar_pines(nb, ofi)
        ha = [h for h in revisar_reglas(na, ofi) if h.nivel != "INFO"]
        hb = [h for h in revisar_reglas(nb, ofi) if h.nivel != "INFO"]
        kb = {(h.nivel, h.ref, h.pin, h.mensaje[:50]) for h in hb}
        desaparecen = [f"{h.nivel} {h.ref} {h.pin} {h.mensaje[:120]}" for h in ha if (h.nivel, h.ref, h.pin, h.mensaje[:50]) not in kb]
        out[p] = {"pinfunction": "pinfunction" in antes, "antes": len(ha), "despues": len(hb), "pcb_cambia": antes != despues,
                  "desaparecen": desaparecen[:8]}
    res[repo] = out
    print(repo, "· sch/pcb cambiados:", len(cambiados), "·", {k: (v if isinstance(v,str) else (v['antes'], v['despues'], len(v['desaparecen']), v['pcb_cambia'])) for k, v in out.items() if k.endswith('.kicad_pcb')})
json.dump(res, open("resultados.json","w"), indent=1, ensure_ascii=False)
