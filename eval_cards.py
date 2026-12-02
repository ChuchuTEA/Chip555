"""Eval de Chip Cards: ¿el cargador extrae bien los datos de un datasheet real?

Regenera cada card de evals/golden/ con el MISMO pipeline del cargador nocturno
(bajar PDF → extraer → modelo) y la compara con la referencia: pines y voltajes.

Uso:
  python eval_cards.py                     (extractor por defecto: CARGADOR_EXTRACTOR o auto)
  python eval_cards.py --extractor todos   (compara pypdf vs plumber vs vision)
  python eval_cards.py --solo LM555

Resultados en evals/resultados/<fecha>.json para ver si mejora con el tiempo.
"""
import argparse
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "Agent"))

from core.env import cargar_env

cargar_env()

from core import cargador
from core.llm import LLMError, modo_actual
from core.proveedores import activos

GOLDEN = ROOT / "evals" / "golden"
RESULTADOS = ROOT / "evals" / "resultados"
CACHE = ROOT / "evals" / "cache"          # PDFs bajados (local, no se sube: copyright)
TOLERANCIA = 0.05                          # 5 % en voltajes
CAMPOS_V = [("operating_conditions", "vcc_min_v"), ("operating_conditions", "vcc_max_v"),
            ("abs_max_ratings", "vcc_max_v")]


def _n(s: str) -> str:
    return re.sub(r"[^A-Z0-9+\-]", "", str(s).upper())


def _clave(s: str) -> tuple:
    """'1IN-' y 'IN1-' son el mismo pin: letras + números + signo, sin importar el orden."""
    n = _n(s)
    return ("".join(c for c in n if c.isalpha()), "".join(c for c in n if c.isdigit()), "".join(c for c in n if c in "+-"))


SINONIMOS = [
    {"INPUT", "IN", "VIN", "VI"},
    {"OUTPUT", "OUT", "VOUT", "VO"},
    {"GND", "VSS", "GROUND", "COMMON", "COM", "AGND", "PGND", "V-"},
    {"VCC", "VDD", "V+", "VS", "SUPPLY", "VSUPPLY"},
    {"ADJ", "ADJUST"},
]


def _sinonimo(a: str, b: str) -> bool:
    return any(a in grupo and b in grupo for grupo in SINONIMOS)


def mismo_nombre(ref: str, gen: str) -> bool:
    for r in str(ref).split("/"):
        rr = _n(r)
        if len(rr) >= 3 and re.search(rf"(?<![A-Z0-9]){re.escape(rr)}(?![A-Z0-9])", str(gen).upper()):
            return True
        for g in re.split(r"[/,]", str(gen)):
            a, b = _n(r), _n(g)
            if a and b and _sinonimo(a, b):
                return True
            # "+VCC" / "VCC+" son VCC; el signo solo importa en entradas (IN1+ vs IN1-)
            if not a.startswith("IN") and not b.startswith("IN"):
                a, b = (a.strip("+") or a), (b.strip("+") or b)
            if not a or not b:
                continue
            if a == b or _clave(a) == _clave(b) or _sinonimo(a, b):
                return True
            if len(a) >= 3 and len(b) >= 3 and (a.startswith(b) or b.startswith(a)):  # TRIG / TRIGGER
                return True
    return False


def _direcciones(lista) -> set[int]:
    salida = set()
    for x in lista or []:
        try:
            salida.add(int(str(x), 16) if str(x).lower().startswith("0x") else int(x))
        except (TypeError, ValueError):
            continue
    return salida


def _a_mapa(lista) -> dict:
    salida = {}
    for p in lista or []:
        try:
            salida[int(p.get("pin"))] = p.get("name", "")
        except (TypeError, ValueError, AttributeError):
            continue
    return salida


def comparar(ref: dict, gen: dict) -> dict:
    res = {"metricas": {}, "detalle": []}
    # todas las listas de pines de cada lado (principal + otros encapsulados)
    refs = [_a_mapa(ref.get("pinout"))] + [_a_mapa(v) for v in (ref.get("pinout_otros_encapsulados") or {}).values()]
    gens = [_a_mapa(gen.get("pinout"))] + [_a_mapa(v) for v in (gen.get("pinout_otros_encapsulados") or {}).values()]
    refs, gens = [m for m in refs if m], [m for m in gens if m]
    pgen = gens[0] if gens else {}
    pref = next((m for m in refs if len(m) == len(pgen)), refs[0] if refs else {})
    if len(pref) != len(pgen):  # el principal no coincide: ¿algún otro encapsulado generado sí?
        for m in gens[1:]:
            par = next((r for r in refs if len(r) == len(m)), None)
            if par:
                pgen, pref = m, par
                break
    if pref:
        res["metricas"]["cantidad_pines"] = 1.0 if len(pgen) == len(pref) else 0.0
        ok = 0
        for num, nombre in pref.items():
            if num in pgen and mismo_nombre(nombre, pgen[num]):
                ok += 1
            else:
                res["detalle"].append(f"pin {num}: esperado {nombre}, generado {pgen.get(num, '—')}")
        res["metricas"]["nombres_pines"] = ok / len(pref)
    vs = []
    for sec, campo in CAMPOS_V:
        esperado = (ref.get(sec) or {}).get(campo)
        if not isinstance(esperado, (int, float)):
            continue
        obtenido = (gen.get(sec) or {}).get(campo)
        bien = isinstance(obtenido, (int, float)) and abs(obtenido - esperado) <= abs(esperado) * TOLERANCIA
        vs.append(1.0 if bien else 0.0)
        if not bien:
            res["detalle"].append(f"{sec}.{campo}: esperado {esperado}, generado {obtenido}")
    if vs:
        res["metricas"]["voltajes"] = sum(vs) / len(vs)
    i2c_ref = _direcciones((ref.get("interfaces") or {}).get("i2c_addresses"))
    if i2c_ref:
        i2c_gen = _direcciones((gen.get("interfaces") or {}).get("i2c_addresses"))
        res["metricas"]["i2c"] = len(i2c_ref & i2c_gen) / len(i2c_ref)
        if i2c_ref - i2c_gen:
            res["detalle"].append(f"i2c: esperado {sorted(hex(x) for x in i2c_ref)}, generado {sorted(hex(x) for x in i2c_gen)}")
    m = res["metricas"]
    res["puntaje"] = round(100 * sum(m.values()) / len(m), 1) if m else 0.0
    return res


def conseguir_pdf(ref: dict, log) -> tuple[bytes, str]:
    mpn = ref["part_number"]
    CACHE.mkdir(parents=True, exist_ok=True)
    cache = CACHE / f"{_n(mpn)}.pdf"
    if cache.exists():
        return cache.read_bytes(), (ref.get("source") or {}).get("url", "cache")
    urls = [u for u in [(ref.get("source") or {}).get("url", "")] if u]
    urls += (ref.get("_golden") or {}).get("urls_alternativas", [])
    if not urls:
        for p in activos():
            try:
                for c in p.buscar(mpn, 10):
                    if c.datasheet_url and _n(c.mpn).startswith(_n(mpn)):
                        urls.append(c.datasheet_url)
            except Exception as e:
                log(f"   ({p.nombre}: {e})")
            if urls:
                break
    ultimo = "sin URL de datasheet (poné source.url en el golden o activá un proveedor)"
    for url in urls[:4]:
        try:
            if url.startswith("lcsc:"):
                from core.proveedores.lcsc import resolver
                url = resolver(url)["datasheet_url"]
            pdf = cargador.descargar_pdf(url)
            cache.write_bytes(pdf)
            return pdf, url
        except Exception as e:
            ultimo = f"{url}: {e}"
    raise RuntimeError(ultimo)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--extractor", default="", help="pypdf | plumber | vision | todos")
    ap.add_argument("--solo", default="", help="ej: LM555,LM358")
    a = ap.parse_args()
    modos = ["pypdf", "plumber", "vision"] if a.extractor == "todos" else [a.extractor or cargador.modo_extraccion()]
    solo = {x.strip().upper() for x in a.solo.split(",") if x.strip()}
    refs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(GOLDEN.glob("*.json"))]
    refs = [r for r in refs if not solo or r["part_number"].upper() in solo]
    log = print
    max_chars = int(os.environ.get("CARGADOR_MAX_CHARS", 20000))
    num_ctx = int(os.environ.get("CARGADOR_CTX", 12288))

    print(f"=== EVAL DE CARDS · LLM_MODE={modo_actual()} · extractor: {', '.join(modos)} · {len(refs)} referencias ===")
    salida = {"fecha": datetime.now().isoformat(timespec="seconds"), "llm_mode": modo_actual(), "modos": {}}
    for modo in modos:
        print(f"\n--- extractor: {modo}")
        puntajes = []
        salida["modos"][modo] = {}
        for ref in refs:
            mpn = ref["part_number"]
            aviso = "" if (ref.get("_golden") or {}).get("revisado") else "  ⚠ referencia sin revisar"
            fila = {"mpn": mpn, "fabricante": ref.get("manufacturer", ""), "categoria": ref.get("category", ""),
                    "datasheet_url": "", "proveedor": "eval"}
            # igual que el cargador con LCSC: se sabe qué encapsulado es (el primero de la referencia)
            paquete = (ref.get("packages") or [""])[0]
            t0 = time.time()
            try:
                pdf, fila["datasheet_url"] = conseguir_pdf(ref, log)
                texto, imagenes, usado = cargador.preparar_datasheet(pdf, max_chars, modo, paquete=paquete)
                ctx = int(num_ctx * 1.5) if (cargador.objetivo(paquete)[1] or 0) > 16 else num_ctx
                gen, backend = cargador.generar_card(fila, texto, ctx, 600, imagenes, paquete)
                r = comparar(ref, gen)
            except (LLMError, RuntimeError, ValueError, TypeError, AttributeError, KeyError) as e:
                print(f"  ✗ {mpn:10} ERROR {str(e)[:120]}")
                salida["modos"][modo][mpn] = {"error": str(e)[:300]}
                if isinstance(e, LLMError):
                    print("  ✗ el modelo no responde: corto acá")
                    break
                continue
            puntajes.append(r["puntaje"])
            m = " · ".join(f"{k} {v * 100:.0f}%" for k, v in r["metricas"].items())
            print(f"  {'✓' if r['puntaje'] >= 90 else '✗'} {mpn:10} {r['puntaje']:5.1f}  ({m}) {time.time() - t0:.0f}s{aviso}")
            for d in r["detalle"][:6]:
                print(f"      {d}")
            salida["modos"][modo][mpn] = {**r, "segundos": round(time.time() - t0, 1), "backend": backend,
                                          "extractor_usado": usado}
            if r["puntaje"] < 100:  # para depurar: qué generó y qué respondió el modelo
                salida["modos"][modo][mpn]["card_generada"] = gen
                salida["modos"][modo][mpn]["respuesta_cruda"] = cargador.ULTIMA_RESPUESTA[-8000:]
        if puntajes:
            prom = sum(puntajes) / len(puntajes)
            salida["modos"][modo]["_promedio"] = round(prom, 1)
            print(f"  → promedio {modo}: {prom:.1f}/100")
    RESULTADOS.mkdir(parents=True, exist_ok=True)
    destino = RESULTADOS / f"{datetime.now():%Y-%m-%d_%H%M}.json"
    destino.write_text(json.dumps(salida, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nGuardado en {destino.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
