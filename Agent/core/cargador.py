"""Cargador de Chip Cards: distribuidores → cola → datasheet → card (verified:false) → validar → índice.

Estado en cargador.db (raíz): qué se buscó, qué está en cola, qué falló y cuántas consultas se
usaron por día y proveedor. Se puede cortar en cualquier momento: retoma donde quedó.
"""
import base64
import hashlib
import io
import json
import os
import re
import sqlite3
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

from core.card_index import existe_parte, indexar_archivo
from core.card_schema import VACIA, nombre_seguro, validar
from core.chip_cards import CARD_DATOS_PROMPT, CARD_EXTRACT_PROMPT, CARDS_DIR
from core.config import SYSTEM_PROMPT
from core.llm import LLMError, chat, modo_actual
from core.modo_juego import esperar_si_hay_juego
from core.proveedores import Candidato, Proveedor, ProveedorError
from core.proveedores.base import USER_AGENT

ROOT = CARDS_DIR.parent
ESTADO_DB = ROOT / "cargador.db"
AUTO_DIR = CARDS_DIR / "auto"
REVISAR_DIR = ROOT / "chip_cards_revisar"  # fuera de chip_cards/: NO se indexa hasta que alguien la apruebe
MAX_PDF_BYTES = int(float(os.environ.get("CARGADOR_MAX_PDF_MB", 100)) * 1024 * 1024)  # se leen máx 80 páginas igual
MAX_INTENTOS = 3


class Descartar(ValueError):
    """Error permanente: reintentar no lo arregla (no es PDF, escaneado, enorme, card imposible)."""

# Páginas del datasheet que más sirven para una Chip Card
CLAVES_PAGINA = (
    "pin configuration", "pin functions", "pin description", "pinout", "pin assignment",
    "absolute maximum", "recommended operating", "electrical characteristics",
    "typical application", "layout", "decoupling", "i2c address", "package",
)


# ---------------- estado ----------------
def _con() -> sqlite3.Connection:
    con = sqlite3.connect(ESTADO_DB, timeout=30)
    con.executescript("""
        CREATE TABLE IF NOT EXISTS cola(
            mpn_norm TEXT PRIMARY KEY, mpn TEXT, fabricante TEXT, datasheet_url TEXT,
            categoria TEXT, descripcion TEXT, proveedor TEXT, prioridad INTEGER,
            estado TEXT, intentos INTEGER DEFAULT 0, error TEXT, ruta TEXT, actualizado REAL
        );
        CREATE INDEX IF NOT EXISTS ix_cola_estado ON cola(estado, prioridad);
        CREATE TABLE IF NOT EXISTS consultas(texto TEXT, proveedor TEXT, fecha TEXT, resultados INTEGER,
                                             PRIMARY KEY(texto, proveedor));
        CREATE TABLE IF NOT EXISTS uso(proveedor TEXT, fecha TEXT, llamadas INTEGER, PRIMARY KEY(proveedor, fecha));
        CREATE TABLE IF NOT EXISTS datasheets(clave_url TEXT PRIMARY KEY, sha1 TEXT, ruta TEXT);
        CREATE INDEX IF NOT EXISTS ix_ds_sha1 ON datasheets(sha1);
    """)
    columnas = {c[1] for c in con.execute("PRAGMA table_info(cola)")}
    if "paquete" not in columnas:
        con.execute("ALTER TABLE cola ADD COLUMN paquete TEXT DEFAULT ''")
    return con


# ---------- variantes: una card por datasheet ----------
def clave_url(url: str) -> str:
    """Mismo PDF aunque cambie ?productCode=... al final."""
    return re.sub(r"[?#].*$", "", (url or "").strip()).lower()


def card_existente(con, url: str = "", sha1: str = "") -> Path | None:
    fila = None
    if url:
        fila = con.execute("SELECT ruta FROM datasheets WHERE clave_url=?", (clave_url(url),)).fetchone()
    if not fila and sha1:
        fila = con.execute("SELECT ruta FROM datasheets WHERE sha1=? LIMIT 1", (sha1,)).fetchone()
    if fila and fila[0]:
        ruta = ROOT / fila[0].replace("\\", "/")
        if ruta.exists():
            return ruta
    return None


def _rel(ruta: Path) -> str:
    return Path(ruta).resolve().relative_to(ROOT.resolve()).as_posix()  # siempre con "/" (Windows y Linux)


def registrar_datasheet(con, url: str, sha1: str, ruta: Path):
    con.execute("INSERT OR REPLACE INTO datasheets VALUES (?,?,?)", (clave_url(url), sha1, _rel(ruta)))


def sumar_variante(ruta: Path, mpn: str, paquete: str = "") -> bool:
    """Agrega la variante a la card que ya existe (y la reindexa). False si ya estaba."""
    card = json.loads(ruta.read_text(encoding="utf-8"))
    variantes = card.get("variantes") or []
    if mpn.upper() == str(card.get("part_number", "")).upper() or any(v.get("mpn", "").upper() == mpn.upper() for v in variantes):
        return False
    variantes.append({"mpn": mpn, "package": paquete})
    card["variantes"] = variantes
    ruta.write_text(json.dumps(card, indent=2, ensure_ascii=False), encoding="utf-8")
    if REVISAR_DIR not in Path(ruta).resolve().parents:
        indexar_archivo(ruta)
    return True


def _norm(mpn: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (mpn or "").upper())


def uso_hoy(con, proveedor: str) -> int:
    fila = con.execute("SELECT llamadas FROM uso WHERE proveedor=? AND fecha=?",
                       (proveedor, date.today().isoformat())).fetchone()
    return fila[0] if fila else 0


def _sumar_uso(con, proveedor: str):
    con.execute("""INSERT INTO uso(proveedor, fecha, llamadas) VALUES (?,?,1)
                   ON CONFLICT(proveedor, fecha) DO UPDATE SET llamadas = llamadas + 1""",
                (proveedor, date.today().isoformat()))


def resumen() -> dict:
    con = _con()
    estados = dict(con.execute("SELECT estado, COUNT(*) FROM cola GROUP BY estado"))
    uso = dict(con.execute("SELECT proveedor, llamadas FROM uso WHERE fecha=?", (date.today().isoformat(),)))
    con.close()
    return {"cola": estados, "uso_hoy": uso}


# ---------------- 1. llenar la cola ----------------
def encolar(con, c: Candidato, prioridad: int) -> str:
    clave = _norm(c.mpn)
    if not clave:
        return "vacio"
    if existe_parte(c.mpn):
        return "ya_indexada"
    previo = con.execute("SELECT estado, datasheet_url, prioridad FROM cola WHERE mpn_norm=?", (clave,)).fetchone()
    estado = "pendiente" if c.datasheet_url else "sin_datasheet"
    if previo:
        # Mejora: si antes no tenía datasheet y otro proveedor sí lo trae, o sube la prioridad
        if (previo[0] == "sin_datasheet" and c.datasheet_url) or prioridad < previo[2]:
            con.execute("""UPDATE cola SET datasheet_url=COALESCE(NULLIF(?, ''), datasheet_url),
                           estado=CASE WHEN estado IN ('sin_datasheet') AND ?<>'' THEN 'pendiente' ELSE estado END,
                           prioridad=MIN(prioridad, ?), actualizado=? WHERE mpn_norm=?""",
                        (c.datasheet_url, c.datasheet_url, prioridad, time.time(), clave))
            return "actualizada"
        return "repetida"
    con.execute("""INSERT INTO cola(mpn_norm, mpn, fabricante, datasheet_url, categoria, descripcion,
                   proveedor, prioridad, estado, actualizado, paquete) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (clave, c.mpn, c.fabricante, c.datasheet_url, c.categoria, c.descripcion[:500],
                 c.proveedor, prioridad, estado, time.time(), (c.extra or {}).get("package", "")))
    return "nueva"


def llenar_cola(proveedores: list[Proveedor], consultas: list[tuple[int, str]], log,
                por_consulta: int = 25, refrescar: bool = False, dry_run: bool = False,
                hasta: float | None = None) -> dict:
    """Busca cada consulta en cada proveedor activo (respetando límites diarios) y encola candidatos."""
    con = _con()
    totales = {"nueva": 0, "ya_indexada": 0, "repetida": 0, "actualizada": 0, "vacio": 0, "errores": 0}
    agotados = set()
    for prioridad, texto in consultas:
        if hasta and time.time() > hasta:
            log("⏱  tiempo de búsqueda agotado")
            break
        for p in proveedores:
            if p.nombre in agotados:
                continue
            if not refrescar and con.execute("SELECT 1 FROM consultas WHERE texto=? AND proveedor=?",
                                             (texto, p.nombre)).fetchone():
                continue
            if uso_hoy(con, p.nombre) >= p.limite_diario:
                log(f"   {p.nombre}: límite diario ({p.limite_diario}) alcanzado, sigue mañana")
                agotados.add(p.nombre)
                continue
            try:
                candidatos = p.buscar(texto, por_consulta)
            except (ProveedorError, NotImplementedError) as e:
                totales["errores"] += 1
                log(f"   ✗ {e}")
                if "401" in str(e) or "403" in str(e):
                    agotados.add(p.nombre)  # credenciales mal: no insistir
                continue
            finally:
                _sumar_uso(con, p.nombre)
            if dry_run:
                log(f"   {p.nombre} · '{texto}': {len(candidatos)} resultados")
                for c in candidatos[:5]:
                    log(f"      {c.mpn:22} {c.fabricante[:20]:20} datasheet={'sí' if c.datasheet_url else 'NO'}")
                continue
            res = [encolar(con, c, prioridad) for c in candidatos]
            for r in res:
                totales[r] += 1
            con.execute("INSERT OR REPLACE INTO consultas VALUES (?,?,?,?)",
                        (texto, p.nombre, date.today().isoformat(), len(candidatos)))
            con.commit()
            log(f"   {p.nombre} · '{texto}': {len(candidatos)} resultados, {res.count('nueva')} nuevas en cola")
    con.commit()
    con.close()
    return totales


# ---------------- 2. procesar la cola ----------------
def guardar_pdf_local(mpn: str, pdf: bytes) -> Path | None:
    """Copia local del datasheet (datasheets/cache, no se sube a git): la fuente queda a mano para citarla en
    los reportes con evidencia, aunque el fabricante cambie o borre el link."""
    from core.evidencia import CACHE
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        destino = CACHE / (re.sub(r"[^A-Za-z0-9._-]", "_", mpn) + ".pdf")
        if not destino.exists():
            destino.write_bytes(pdf)
        return destino
    except OSError:
        return None


def descargar_pdf(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/pdf,*/*"})
    with urllib.request.urlopen(req, timeout=60) as r:
        datos = r.read(MAX_PDF_BYTES + 1)
    if len(datos) > MAX_PDF_BYTES:
        raise Descartar(f"PDF demasiado grande (>{MAX_PDF_BYTES // 1048576} MB; sube CARGADOR_MAX_PDF_MB)")
    if not datos.lstrip()[:5].startswith(b"%PDF"):
        raise Descartar("el link no devuelve un PDF (probablemente una página web)")
    return datos


CLAVES_PINOUT = ("pin configuration", "pin functions", "pin description", "pinout", "pin assignment")


def es_indice(txt: str) -> bool:
    """El índice menciona 'Pin Configuration ..... 3' pero no tiene el dato: no sirve como fuente."""
    return "table of contents" in txt.lower() or len(re.findall(r"\.{5,}", txt)) > 8


def _puntuar(i: int, txt: str) -> int:
    if es_indice(txt):
        return 0
    bajo = txt.lower()
    return sum(bajo.count(k) for k in CLAVES_PAGINA) + 2 * sum(bajo.count(k) for k in CLAVES_PINOUT) + (3 if i < 2 else 0)


def _tabla_md(tabla: list[list]) -> str:
    filas = [[(c or "").replace("\n", " ").strip() for c in fila] for fila in tabla if fila and any(fila)]
    if len(filas) < 2:
        return ""
    n = max(len(f) for f in filas)
    filas = [f + [""] * (n - len(f)) for f in filas]
    lineas = ["| " + " | ".join(filas[0]) + " |", "|" + "---|" * n]
    lineas += ["| " + " | ".join(f) + " |" for f in filas[1:]]
    return "\n".join(lineas)


def _paginas_pypdf(pdf: bytes) -> list[str]:
    try:
        from pypdf import PdfReader
    except ImportError as e:
        raise RuntimeError("Falta pypdf: pip install pypdf") from e
    salida = []
    for pag in PdfReader(io.BytesIO(pdf)).pages[:80]:
        try:
            salida.append(pag.extract_text() or "")
        except Exception:
            salida.append("")
    return salida


def _paginas_plumber(pdf: bytes) -> list[str]:
    """Texto + tablas en Markdown: las tablas de pinout quedan con sus filas y columnas."""
    import pdfplumber
    salida = []
    with pdfplumber.open(io.BytesIO(pdf)) as doc:
        for pag in doc.pages[:80]:
            try:
                # x_tolerance 1.5: con el valor por defecto (3) los PDF de TI salen "SupplyVoltage18V"
                txt = pag.extract_text(x_tolerance=1.5) or ""
                tablas = [_tabla_md(t) for t in (pag.extract_tables(
                    {"text_x_tolerance": 1.5}) or [])]
                tablas = [t for t in tablas if t]
                if tablas:
                    txt += "\n\n[TABLAS]\n" + "\n\n".join(tablas)
                salida.append(txt)
            except Exception:
                salida.append("")
    return salida


def modo_extraccion() -> str:
    """CARGADOR_EXTRACTOR = auto | pypdf | plumber | vision.
    auto = vision (ganó el eval 2026-12-02: 97.2 vs plumber 92.8 vs pypdf 90.3) si están pdfplumber y
    pypdfium2; si no, plumber; si no, pypdf."""
    modo = os.environ.get("CARGADOR_EXTRACTOR", "auto").strip().lower()
    if modo == "auto":
        try:
            import pdfplumber  # noqa: F401
        except ImportError:
            return "pypdf"
        try:
            import pypdfium2  # noqa: F401
            return "vision"
        except ImportError:
            return "plumber"
    return modo if modo in ("pypdf", "plumber", "vision") else "pypdf"


_FAMILIAS = ("tqfp", "lqfp", "qfp", "vqfn", "qfn", "mlf", "dfn", "son", "pdip", "spdip", "dip", "ssop", "tssop",
             "msop", "soic", "sop", "so", "sot", "lga", "bga", "to")


def objetivo(paquete: str) -> tuple[str, int | None]:
    """'TQFP-32_7x7x08P' → ('tqfp', 32). Cantidad None si no se puede saber con certeza."""
    bajo = (paquete or "").lower()
    familia = next((f for f in _FAMILIAS if re.search(rf"(?<![a-z]){f}(?![a-z])", bajo)), "")
    pines = pines_esperados([paquete]) if paquete else set()
    return familia, (next(iter(pines)) if len(pines) == 1 else None)


def _puntaje_pinout(txt: str, familia: str, n: int | None) -> int:
    if es_indice(txt):
        return 0
    bajo = txt.lower()
    base = sum(bajo.count(k) for k in CLAVES_PINOUT)
    if not base:
        return 0
    extra = 3 * bajo.count(familia) if familia else 0
    if n:
        extra += 2 * len(re.findall(rf"(?<!\d){n}(?!\d)\s*(?:-?\s*(?:pin|lead|pad)|[a-z]{{0,4}}\s*(?:{familia or 'x'}))", bajo))
    return base + extra


def _render_pagina(pdf: bytes, indice: int, dpi: int = 150) -> str:
    try:
        import pypdfium2 as pdfium
    except ImportError as e:
        raise RuntimeError("Modo vision: falta pypdfium2 (pip install pypdfium2)") from e
    doc = pdfium.PdfDocument(pdf)
    img = doc[indice].render(scale=dpi / 72).to_pil()
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG", optimize=True)
    doc.close()
    return base64.b64encode(buf.getvalue()).decode("ascii")


def preparar_datasheet(pdf: bytes, max_chars: int, modo: str | None = None,
                       paquete: str = "", solo_datos: bool = False) -> tuple[str, list[str], str]:
    """Devuelve (texto con las páginas más útiles, imágenes_base64, modo usado).
    solo_datos: el pinout ya sale de KiCad → solo las páginas de máximos y operación, sin imagen."""
    modo = modo or modo_extraccion()
    if solo_datos:
        modo = "plumber" if modo == "vision" else modo
        max_chars = min(max_chars, int(os.environ.get("CARGADOR_MAX_CHARS_DATOS", 9000)))
    if modo == "vision":  # la imagen ocupa contexto: menos texto para que al modelo le quede lugar de responder
        max_chars = int(max_chars * 0.6)
    if modo in ("plumber", "vision"):
        try:
            paginas = _paginas_plumber(pdf)
        except ImportError:
            paginas, modo = _paginas_pypdf(pdf), "pypdf"
    else:
        paginas = _paginas_pypdf(pdf)
    if not any(t.strip() for t in paginas):
        raise Descartar("PDF sin texto extraíble (escaneado)")
    # 1) Páginas obligatorias: la mejor para cada sección crítica (sin estas la card sale mal)
    obligatorias = []
    secciones = ((("absolute maximum",), ("recommended operating", "operating conditions"),
                  ("electrical characteristics",)) if solo_datos else
                 (CLAVES_PINOUT, ("absolute maximum",), ("recommended operating", "operating conditions")))
    for claves in secciones:
        candidatas = [(0 if es_indice(paginas[i]) else sum(paginas[i].lower().count(k) for k in claves), -i, i)
                      for i in range(len(paginas))]
        mejor = max(candidatas)
        if mejor[0] > 0 and mejor[2] not in obligatorias:
            obligatorias.append(mejor[2])
    # 2) El resto por puntaje, hasta llenar el presupuesto
    ranking = [i for _, i, _ in sorted(((_puntuar(i, t), i, t) for i, t in enumerate(paginas)),
                                        key=lambda x: (-x[0], x[1]))]
    elegidas, total = [], 0
    for i in obligatorias + [i for i in ranking if i not in obligatorias]:
        txt = paginas[i]
        if total + len(txt) > max_chars and i not in obligatorias:
            continue
        elegidas.append((i, txt))
        total += len(txt)
    texto = "\n\n".join(f"--- página {i + 1} ---\n{t}" for i, t in sorted(elegidas))
    imagenes = []
    if modo == "vision":
        familia, n = objetivo(paquete)
        pin = max(range(len(paginas)), key=lambda i: (_puntaje_pinout(paginas[i], familia, n), -i))
        # chips grandes: más resolución, que los nombres de 32+ pines se leen chicos
        imagenes.append(_render_pagina(pdf, pin, dpi=200 if (n or 0) > 16 else 150))
    return texto, imagenes, modo


def extraer_texto(pdf: bytes, max_chars: int) -> str:
    """Compatibilidad: solo texto."""
    return preparar_datasheet(pdf, max_chars)[0]


def _reparar_json(crudo: str) -> str:
    """Arregla los errores típicos de un LLM: comentarios, comas de más o de menos, comillas simples."""
    t = re.sub(r"(?m)^\s*//[^\n]*$", "", crudo)                                   # comentarios
    t = re.sub(r'("|\d|true|false|null|[}\]])(\s*\n\s*)(?=["{\[])', r"\1,\2", t)  # falta coma entre líneas
    t = re.sub(r"}(\s*){", r"},\1{", t)                                            # falta coma entre objetos
    t = re.sub(r",(\s*[}\]])", r"\1", t)                                            # coma final
    t = re.sub(r"(?<![\w\\])'([^'\n]*)'(?=\s*[:,}\]])", r'"\1"', t)              # 'clave' → "clave"
    return t


def _json_de_respuesta(texto: str) -> dict:
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", texto, re.DOTALL) or re.search(r"(\{.*\})", texto, re.DOTALL)
    if not m:
        raise ValueError("el modelo no devolvió JSON")
    try:
        return json.loads(m.group(1))
    except json.JSONDecodeError:
        return json.loads(_reparar_json(m.group(1)))


_ALIAS_VCC = ("vcc", "vdd", "vs", "supply", "vin", "input", "v_in", "vcc_v", "supply_voltage")


def _numero(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return v
    if isinstance(v, dict):  # {"min": 4.5, "max": 16} o {"value": 18}
        for k in ("max", "value", "typ"):
            if isinstance(v.get(k), (int, float)):
                return v[k]
    if isinstance(v, str):
        m = re.search(r"-?\d+(?:\.\d+)?", v)
        return float(m.group()) if m else None
    return None


def _completar_voltajes(card: dict):
    """Si el modelo guardó el dato con otro nombre (supply_voltage, vin_max...), lo pasa a las claves del schema."""
    am, op = card.get("abs_max_ratings"), card.get("operating_conditions")
    if isinstance(am, dict) and am.get("vcc_max_v") is None:
        for k, v in am.items():
            if any(a in k.lower() for a in _ALIAS_VCC) and _numero(v) is not None:
                am["vcc_max_v"] = _numero(v)
                break
    if isinstance(op, dict):
        for k, v in list(op.items()):
            if not any(a in k.lower() for a in _ALIAS_VCC):
                continue
            if isinstance(v, dict):
                if op.get("vcc_min_v") is None and isinstance(v.get("min"), (int, float)):
                    op["vcc_min_v"] = v["min"]
                if op.get("vcc_max_v") is None and isinstance(v.get("max"), (int, float)):
                    op["vcc_max_v"] = v["max"]
            elif "min" in k.lower() and op.get("vcc_min_v") is None and _numero(v) is not None:
                op["vcc_min_v"] = _numero(v)
            elif "max" in k.lower() and op.get("vcc_max_v") is None and _numero(v) is not None:
                op["vcc_max_v"] = _numero(v)
    for sec, campo in (("abs_max_ratings", "vcc_max_v"), ("operating_conditions", "vcc_min_v"),
                       ("operating_conditions", "vcc_max_v")):
        d = card.get(sec)
        if isinstance(d, dict) and d.get(campo) is not None and not isinstance(d[campo], (int, float)):
            d[campo] = _numero(d[campo])


ULTIMA_RESPUESTA = ""  # respuesta cruda del modelo (para depurar en el eval)


def _pin_lista(valor) -> list:
    """Lleva cualquier forma razonable de pinout a [{"pin": int, "name": str, ...}]."""
    salida = []
    if isinstance(valor, dict):
        if valor and all(isinstance(v, (str, int, float)) for v in valor.values()):  # {"1": "GND"}
            valor = [{"pin": k, "name": v} for k, v in valor.items()]
        else:
            return []
    if not isinstance(valor, list):
        return []
    for p in valor:
        if not isinstance(p, dict):
            continue
        num = next((p[k] for k in ("pin", "number", "pin_number", "no", "num") if k in p), None)
        try:
            num = int(str(num).strip().split()[0].split(",")[0])
        except (TypeError, ValueError, IndexError):
            continue  # "TAB", "EP": no son pines numerados
        nombre = next((p[k] for k in ("name", "pin_name", "signal", "function") if p.get(k)), "")
        salida.append({**p, "pin": num, "name": str(nombre)})
    return salida


def _elegir_pinout(data: dict, paquetes: list) -> tuple[list, dict]:
    """Devuelve (pinout principal, otros_encapsulados). Acepta lista, {pin: nombre} o {encapsulado: lista}."""
    crudo = data.get("pinout")
    if isinstance(crudo, dict) and crudo and all(isinstance(v, (list, dict)) for v in crudo.values()):
        por_paquete = {k: _pin_lista(v) for k, v in crudo.items()}
        por_paquete = {k: v for k, v in por_paquete.items() if v}
        if por_paquete:
            orden = [k for p in paquetes for k in por_paquete if str(p).upper() in k.upper()] + list(por_paquete)
            principal = orden[0]
            return por_paquete[principal], {k: v for k, v in por_paquete.items() if k != principal}
    pines = _pin_lista(crudo)
    if pines:
        return pines, {}
    otros = {k: _pin_lista(v) for k, v in data.items() if k.startswith("pinout") and k != "pinout"}
    otros = {k: v for k, v in otros.items() if v}
    if otros:
        principal = next(iter(otros))
        return otros[principal], {k: v for k, v in otros.items() if k != principal}
    return [], {}


def normalizar_card(data: dict, fila: dict) -> dict:
    card = json.loads(json.dumps(VACIA))
    for k, v in (data or {}).items():
        if k in card and v is not None:
            card[k] = v
    paquetes_crudos = card["packages"] if isinstance(card["packages"], list) else []
    # Algunos modelos meten los pines dentro de cada encapsulado: [{"name": "SOT-223", "pins": [...]}]
    data = dict(data or {})
    if not data.get("pinout") and any(isinstance(p, dict) for p in paquetes_crudos):
        data["pinout"] = {str(p.get("name") or p.get("package") or f"pkg{i}"): p.get("pins") or p.get("pinout")
                          for i, p in enumerate(paquetes_crudos)
                          if isinstance(p, dict) and isinstance(p.get("pins") or p.get("pinout"), (list, dict))}
    card["packages"] = [str(p.get("name") or p.get("package") or "") if isinstance(p, dict) else str(p)
                        for p in paquetes_crudos]
    card["packages"] = [p for p in card["packages"] if p]
    card["pinout"], otros = _elegir_pinout(data, card["packages"])
    if otros:  # se conservan los otros encapsulados (campo extra: check_arch lo avisa, no falla)
        card["pinout_otros_encapsulados"] = otros
    card["schema_version"] = "1.0"
    card["part_number"] = fila["mpn"]
    card["manufacturer"] = card["manufacturer"] or fila["fabricante"]
    card["category"] = card["category"] or fila["categoria"]
    _completar_voltajes(card)
    card["verified"] = False  # SIEMPRE: la verifica un humano
    fuente = card["source"] if isinstance(card["source"], dict) else {}
    card["source"] = {"datasheet_rev": fuente.get("datasheet_rev", ""), "url": fila["datasheet_url"],
                      "proveedor": fila["proveedor"], "generado": date.today().isoformat()}
    return card


# Línea que EMPIEZA con la etiqueta de alimentación (viñetas permitidas). Ej: "Supply Voltage 18 V",
# "DC input voltage 35 V", "·Input Supply Voltage(V)：-0.3V～8V", "Supply voltage, VCC ±16 or 32 V"
_ETIQUETA_VCC = re.compile(
    r"(?im)^[\s·•\-–]*(?:(?:dc\s+)?input\s+(?:supply\s+)?voltage|supply\s+voltage|v\s?cc|v\s?dd)\b(?P<resto>[^\n]*)$")


def _secciones(texto_pdf: str) -> list[str]:
    return re.split(r"--- página \d+ ---", texto_pdf)


def _valores_v(resto: str) -> list[float]:
    """Números en volts DESPUÉS de la etiqueta. Ignora notas (1)(2), nombres (LM358) y la palabra 'V' sola."""
    if "=" in resto:  # "VCC = 5 V, RL = 1 kΩ" es una condición de prueba, no un límite
        return []
    resto = re.sub(r"\([^)]*\)", " ", resto)
    if not re.search(r"\d\s*V\b|\bV\s*$|\d\s*V[～~]", resto + " "):
        return []
    nums = re.findall(r"(?<![A-Za-z\d.])[–−-]?\d+(?:\.\d+)?(?![\d.]*[A-Za-z]{2})", resto)
    vals = [float(n.replace("–", "-").replace("−", "-")) for n in nums]
    return [v for v in vals if 0 < v <= 100]


def rellenar_voltajes_desde_texto(card: dict, texto_pdf: str) -> list[str]:
    """Si el modelo dejó null un voltaje que está en la tabla, lo toma de la tabla con una regla fija (sin IA).
    Estricta a propósito: ante la duda deja null. Devuelve lo que completó (queda registrado en la card)."""
    hechos = []
    am, op = card["abs_max_ratings"], card["operating_conditions"]
    for sec in _secciones(texto_pdf):
        bajo = sec.lower()
        if "absolute maximum" in bajo and not any(h.startswith("abs_max") for h in hechos):
            parte = sec[bajo.find("absolute maximum"):][:2500]
            for m in _ETIQUETA_VCC.finditer(parte):
                vals = _valores_v(m.group("resto"))
                if vals:
                    tabla, modelo = max(vals), am.get("vcc_max_v")
                    linea = m.group(0).strip()[:60]
                    if modelo is None:
                        am["vcc_max_v"] = tabla
                        hechos.append(f"abs_max_ratings.vcc_max_v={tabla} ← '{linea}'")
                    elif isinstance(modelo, (int, float)) and abs(modelo - tabla) > 1e-6:
                        # el modelo suele confundir el máximo de operación con el absoluto: gana la tabla
                        am["vcc_max_v"] = tabla
                        hechos.append(f"abs_max_ratings.vcc_max_v corregido: modelo {modelo} → tabla {tabla} ← '{linea}'")
                    break
        clave = next((c for c in ("recommended operating", "operating conditions") if c in bajo), None)
        if clave and (op.get("vcc_min_v") is None or op.get("vcc_max_v") is None):
            parte = sec[bajo.find(clave):][:2500]
            for m in _ETIQUETA_VCC.finditer(parte):
                vals = _valores_v(m.group("resto"))
                if len(vals) >= 2 and min(vals[:2]) < max(vals[:2]):
                    lo, hi = min(vals[:2]), max(vals[:2])
                    if op.get("vcc_min_v") is None:
                        op["vcc_min_v"] = lo
                    if op.get("vcc_max_v") is None:
                        op["vcc_max_v"] = hi
                    hechos.append(f"operating_conditions.vcc {lo}–{hi} V ← '{m.group(0).strip()[:60]}'")
                    break
    # coherencia: si la regla dejó operación por encima del máximo absoluto, se descarta lo de la regla
    if (isinstance(am.get("vcc_max_v"), (int, float)) and isinstance(op.get("vcc_max_v"), (int, float))
            and op["vcc_max_v"] > am["vcc_max_v"] and any(h.startswith("operating") for h in hechos)):
        op["vcc_min_v"] = op["vcc_max_v"] = None
        hechos = [h for h in hechos if not h.startswith("operating")]
    return hechos


def instruccion_paquete(paquete: str) -> str:
    familia, n = objetivo(paquete)
    if not paquete:
        return ""
    cant = f"exactly {n} entries numbered 1..{n}" if n else "one entry per pin"
    return (f"\nTARGET PACKAGE: {paquete}. The datasheet covers several packages with DIFFERENT pin numbers: "
            f"\"pinout\" must be ONLY for {paquete} ({cant}). Ignore the pin numbering of every other package. "
            f"Put \"{paquete}\" first in \"packages\".")


def ajustar_a_paquete(card: dict, paquete: str) -> dict:
    """Si el pinout principal no tiene la cantidad del encapsulado objetivo pero otro encapsulado sí, se cambia."""
    _, n = objetivo(paquete)
    if not n or len(card.get("pinout") or []) == n:
        return card
    otros = card.get("pinout_otros_encapsulados") or {}
    for nombre, pines in otros.items():
        if len(pines) == n:
            otros = dict(otros)
            otros.pop(nombre)
            otros[f"{(card.get('packages') or ['principal'])[0]} (original)"] = card["pinout"]
            card["pinout"], card["pinout_otros_encapsulados"] = pines, otros
            break
    return card


def generar_card(fila: dict, texto_pdf: str, num_ctx: int, timeout: int,
                 imagenes: list[str] | None = None, paquete: str = "", solo_datos: bool = False) -> tuple[dict, str]:
    mensajes = [
        {"role": "system", "content": SYSTEM_PROMPT + "\n\nYou extract Chip Cards. Output ONLY one JSON block."},
        {"role": "user", "content": f"### DATASHEET: {fila['mpn']} ({fila['fabricante']})\nURL: {fila['datasheet_url']}\n\n"
                                    f"{texto_pdf}\n\n### TASK\n" + (CARD_DATOS_PROMPT if solo_datos else
                                                                    CARD_EXTRACT_PROMPT).format(part=fila["mpn"])
                                    + ("\nThe attached image is the datasheet's pin configuration page: "
                                       "use it to confirm pin numbers and names." if imagenes else "")
                                    + instruccion_paquete(paquete)},
    ]
    if imagenes:
        mensajes[1]["images"] = imagenes
    global ULTIMA_RESPUESTA
    respuesta, backend = chat(mensajes, think_mode="off", num_ctx=num_ctx, timeout=timeout)
    ULTIMA_RESPUESTA = respuesta
    try:
        datos = _json_de_respuesta(respuesta)
    except (ValueError, json.JSONDecodeError) as e:
        corregir = [m for m in mensajes if m["role"] == "system"] + [
            {"role": "user", "content": "Fix this so it is valid JSON. Return ONLY the corrected JSON block, "
                                        f"no other text. Error: {e}\n\n{respuesta[-6000:]}"}]
        respuesta, backend = chat(corregir, think_mode="off", num_ctx=num_ctx, timeout=timeout)
        ULTIMA_RESPUESTA += "\n\n--- corrección ---\n" + respuesta
        datos = _json_de_respuesta(respuesta)
        backend += " (JSON corregido)"
    card = ajustar_a_paquete(normalizar_card(datos, fila), paquete)
    completado = rellenar_voltajes_desde_texto(card, texto_pdf)
    if completado:  # trazabilidad: qué puso la regla y no el modelo
        card["source"]["completado_por_regla"] = completado
        backend += " (+voltajes de tabla)"
    return card, backend


_PATRON_PAQUETE = re.compile(r"(?i)(?:^|[^a-z])(?:[a-z]*(?:qfp|qfn|mlf|dip|soic|sop|ssop|tssop|msop|sot|dfn|bga|"
                             r"son|lga|to)[-\s]*(\d{1,3})|(\d{1,3})(?=[a-z]{1,3}\d?(?:-[a-z])?$|l\b|\s*-?\s*(?:pin|lead)))")


_PINES_CONOCIDOS = {"SOT-23": {3}, "SOT-223": {3, 4}, "SOT-89": {3}, "TO-92": {3}, "TO-220": {3, 5},
                    "TO-252": {2, 3}, "TO-263": {2, 3, 5}, "TO-3": {2}, "TO-247": {3}}


def pines_esperados(paquetes: list) -> set[int]:
    """'TQFP-32'→32, '32A' (código Atmel)→32, '28P3'→28, '8L SOIC'→8, 'SOT-223'→ nada (223 no son pines)."""
    salida = set()
    for p in paquetes or []:
        p = str(p).strip()
        m = re.match(r"(?i)^(sot|to)-?(\d+)(?:-(\d+))?", p)
        if m:  # SOT-223, TO-220, SOT-23-5: el número es el nombre del encapsulado, no los pines
            if m.group(3):
                salida.add(int(m.group(3)))            # SOT-23-5 → 5
            else:
                salida.update(_PINES_CONOCIDOS.get(f"{m.group(1).upper()}-{m.group(2)}", {2, 3, 4}))
            continue
        m = re.match(r"^(\d{1,3})[A-Za-z]", p) or re.search(r"(?i)(?:qfp|qfn|mlf|dip|soic|sop|ssop|tssop|msop|dfn|bga|son|lga)\D{0,2}(\d{1,3})", p) \
            or re.match(r"(?i)^(\d{1,3})\s*-?\s*(?:l|pin|lead)\b", p)
        if m:
            n = int(m.group(1))
            if 3 <= n <= 400:
                salida.add(n)
    return salida


_PAD_TERMICO = re.compile(r"(?i)^(E?PAD|EP|EXP(OSED)?(_?PAD)?|THERMAL(_?PAD)?|TAB|PAD_?GND|GND_?PAD|PGND_?EP|VSS_?EP)$")


def _sin_pad_termico(pines: list, esperados) -> int:
    """Pines sin el pad de abajo del chip: KiCad lo cuenta como un pin más (QFN de 32 = 33 pines en el símbolo).
    Cuenta como pad el que se llama EP/PAD/THERMAL, o un GND/VSS cuyo número es uno más que el encapsulado."""
    esperados = set(esperados or ())
    def es_pad(p):
        nombre, num = str(p.get("name", "")).strip(), str(p.get("pin", ""))
        if _PAD_TERMICO.match(nombre) or num.upper() in ("EP", "PAD", "EPAD"):
            return True
        return (num.isdigit() and int(num) - 1 in esperados
                and re.match(r"(?i)^(GND|VSS|PGND|AGND)\d*$", nombre) is not None)
    return len([p for p in pines if not es_pad(p)])


def chequear_completitud(card: dict, paquete: str = "") -> list[str]:
    """Una card con la lista de pines cortada es peor que no tener card: se rechaza."""
    problemas = []
    _, n_obj = objetivo(paquete)
    if n_obj and len(card.get("pinout") or []) not in (0, n_obj) and \
            _sin_pad_termico(card.get("pinout") or [], {n_obj}) != n_obj:
        problemas.append(f"el encapsulado {paquete} tiene {n_obj} pines y la card {len(card['pinout'])}")
    pines = card.get("pinout") or []
    if not pines:
        return ["pinout vacío"]
    nums = [p["pin"] for p in pines]
    if len(set(nums)) != len(nums):
        problemas.append("números de pin repetidos")
    puertos = [m.group(0).upper() for p in pines for m in [re.search(r"\bP[A-H]\d\b", str(p.get("name", "")))] if m]
    repetidos = sorted({x for x in puertos if puertos.count(x) > 1})
    if repetidos:
        problemas.append(f"puertos repetidos {repetidos}")
    esperados = pines_esperados(card.get("packages"))
    if esperados and len(pines) not in esperados and max(nums) not in esperados \
            and _sin_pad_termico(pines, esperados) not in esperados:
        problemas.append(f"incompleta: {len(pines)} pines y los encapsulados dicen {sorted(esperados)}")
    return problemas


_INDICE_KICAD = None


def indice_kicad():
    """Librerías oficiales de KiCad (las que trae la instalación). None si no hay KiCad."""
    global _INDICE_KICAD
    if _INDICE_KICAD is None:
        from core.simbolos import Indice
        _INDICE_KICAD = Indice.oficial()
    return _INDICE_KICAD if len(_INDICE_KICAD) else None


def tiene_simbolo_kicad(mpn: str, paquete: str = "", indice=None) -> bool:
    """¿KiCad tiene el símbolo de esta parte, con la cantidad de pines del encapsulado pedido?"""
    indice = indice if indice is not None else indice_kicad()
    sim = indice.buscar(mpn) if indice else None
    if not sim:
        return False
    _, n_obj = objetivo(paquete)
    return not n_obj or len(sim.pines) == n_obj


def pinout_desde_kicad(card: dict, mpn: str, paquete: str = "", indice=None) -> bool:
    """Si KiCad tiene el símbolo, el pinout sale de ahí (exacto) y el modelo solo aporta descripciones,
    voltajes y notas. Devuelve True si reemplazó el pinout."""
    from core.pines import mismo_nombre
    from core.simbolos import card_desde_simbolo
    indice = indice if indice is not None else indice_kicad()
    sim = indice.buscar(mpn) if indice else None
    if not sim:
        return False
    de_kicad = card_desde_simbolo(sim, mpn)["pinout"]
    _, n_obj = objetivo(paquete)
    if n_obj and len(de_kicad) != n_obj:
        return False  # el símbolo es de otro encapsulado
    del_modelo = card.get("pinout") or []
    for p in de_kicad:  # conservar la descripción del modelo cuando el pin coincide
        igual = next((m for m in del_modelo if str(m.get("pin")) == str(p["pin"])
                      and mismo_nombre(str(m.get("name", "")), p["name"])), None)
        if igual:
            p["desc"] = igual.get("desc", "")
    if del_modelo and len(del_modelo) != len(de_kicad):
        card.setdefault("pinout_otros_encapsulados", {})["según el modelo (sin verificar)"] = del_modelo
    card["pinout"] = de_kicad
    card["source"]["pinout_de"] = f"KiCad {sim.libreria}:{sim.nombre}"
    return True


def max_pines_auto() -> int:
    """Hasta cuántos pines una card entra sola a la base. Más grandes → chip_cards_revisar/ (el eval mostró que
    los MCU grandes a veces salen con el pinout de otro encapsulado). Subilo cuando eval_cards lo justifique."""
    return int(os.environ.get("CARGADOR_MAX_PINES_AUTO", 20))


def guardar_card(card: dict) -> Path:
    fab = nombre_seguro(card["manufacturer"] or "sin_fabricante")[:40] or "sin_fabricante"
    pinout_exacto = str((card.get("source") or {}).get("pinout_de", "")).startswith("KiCad")
    base = AUTO_DIR if pinout_exacto or len(card.get("pinout") or []) <= max_pines_auto() else REVISAR_DIR
    destino = base / fab / f"{nombre_seguro(card['part_number'])}.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(card, indent=2, ensure_ascii=False), encoding="utf-8")
    return destino


def _resolver_lcsc(con, fila: dict) -> dict:
    """'lcsc:C6186' → link real del datasheet + fabricante + categoría (una consulta, justo antes de usarlo)."""
    from core.proveedores.lcsc import resolver
    try:
        info = resolver(fila["datasheet_url"])
    except ProveedorError as e:
        raise ConnectionError(str(e)) from e  # temporal: se reintenta en otra corrida
    if not info["datasheet_url"]:
        raise Descartar("LCSC no tiene datasheet para este componente")
    fila = dict(fila, datasheet_url=info["datasheet_url"],
                fabricante=fila["fabricante"] or info["fabricante"],
                categoria=fila["categoria"] or info["categoria"])
    con.execute("UPDATE cola SET datasheet_url=?, fabricante=?, categoria=? WHERE mpn_norm=?",
                (fila["datasheet_url"], fila["fabricante"], fila["categoria"], fila["mpn_norm"]))
    con.commit()
    return fila


def familia(mpn: str) -> str:
    """'2N7002K-7' y '2N7002LT1G' → '2N7002': para no hacer 20 versiones del mismo chip seguidas."""
    base = re.split(r"[,/ (]", (mpn or "").upper().strip())[0].replace("-", "")
    m = re.match(r"\d+[A-Z]{0,2}\d+", base) if base[:1].isdigit() else re.match(r"[A-Z]+\d+(?:[A-Z]{1,2}\d+)*", base)
    return m.group(0) if m else base


def procesar_cola(log, max_cards: int = 0, hasta: float | None = None,
                  max_chars: int = 20000, num_ctx: int = 12288, timeout: int = 600) -> dict:
    con = _con()
    con.row_factory = sqlite3.Row
    hechas = fallos = descartadas = variantes = 0
    falladas_en_esta_corrida: set[str] = set()
    familias: dict[str, int] = {}
    while True:
        if max_cards and hechas >= max_cards:
            break
        if hasta and time.time() > hasta:
            log("⏱  tiempo agotado, retoma en la próxima corrida")
            break
        if modo_actual() != "cloud" and not esperar_si_hay_juego(log, hasta):
            break
        excluir = ",".join("?" * len(falladas_en_esta_corrida))
        candidatas = con.execute(f"""SELECT * FROM cola WHERE (estado='pendiente' OR (estado='fallo' AND intentos<?))
                               AND mpn_norm NOT IN ({excluir})
                               ORDER BY prioridad, intentos, actualizado LIMIT 60""",
                                 (MAX_INTENTOS, *falladas_en_esta_corrida)).fetchall()
        # primero un chip de cada familia: 20 versiones del 2N7002 pueden esperar a que haya de todo un poco
        fila = min(candidatas, key=lambda f: (f["prioridad"], familias.get(familia(f["mpn"]), 0)), default=None)
        if not fila:
            log("✓ cola vacía")
            break
        fila = dict(fila)
        familias[familia(fila["mpn"])] = familias.get(familia(fila["mpn"]), 0) + 1
        t0 = time.time()
        try:
            if existe_parte(fila["mpn"]):
                con.execute("UPDATE cola SET estado='hecha', error='ya estaba indexada' WHERE mpn_norm=?",
                            (fila["mpn_norm"],))
                con.commit()
                continue
            if fila["datasheet_url"].startswith("lcsc:"):
                fila = _resolver_lcsc(con, fila)
            existente = card_existente(con, url=fila["datasheet_url"])
            pdf = None
            if not existente:
                pdf = descargar_pdf(fila["datasheet_url"])
                sha1 = hashlib.sha1(pdf).hexdigest()
                guardar_pdf_local(fila["mpn"], pdf)
                existente = card_existente(con, sha1=sha1)
                if existente:
                    registrar_datasheet(con, fila["datasheet_url"], sha1, existente)
            if existente:  # mismo datasheet → misma card: se suma como variante, sin GPU
                sumar_variante(existente, fila["mpn"], fila.get("paquete") or "")
                con.execute("UPDATE cola SET estado='hecha', ruta=?, error=?, actualizado=? WHERE mpn_norm=?",
                            (_rel(existente), f"variante de {existente.stem}", time.time(),
                             fila["mpn_norm"]))
                con.commit()
                variantes += 1
                log(f"   ≈ {fila['mpn']:22} variante de {existente.stem} (sin GPU)")
                continue
            paquete = fila.get("paquete") or ""
            solo_datos = tiene_simbolo_kicad(fila["mpn"], paquete)
            texto, imagenes, modo = preparar_datasheet(pdf, max_chars, paquete=paquete, solo_datos=solo_datos)
            ctx = int(num_ctx * (1 + 0.5 * (fila["intentos"] or 0)))  # 12k → 18k → 24k
            if solo_datos:
                ctx = min(ctx, int(os.environ.get("CARGADOR_CTX_DATOS", 8192)))
            try:
                card, backend = generar_card(fila, texto, ctx, timeout, imagenes, paquete, solo_datos)
            except LLMError as e:
                if "context size" not in str(e):
                    raise
                texto = texto[:int(len(texto) * 0.6)]  # el datasheet no entró: menos texto y otra vez
                card, backend = generar_card(fila, texto, ctx, timeout, imagenes, paquete, solo_datos)
            if pinout_desde_kicad(card, fila["mpn"], paquete):
                backend += " (solo voltajes; pinout de KiCad)" if solo_datos else " (+pinout de KiCad)"
            elif solo_datos:
                raise ValueError("el símbolo de KiCad no sirvió para el pinout")
            errores, _ = validar(card, nombre_seguro(card["part_number"]))
            errores += chequear_completitud(card, paquete)
            if errores:
                raise ValueError("card inválida: " + "; ".join(errores))
            card["variantes"] = [{"mpn": fila["mpn"], "package": fila.get("paquete") or ""}]
            card["source"]["sha1"] = sha1  # identifica la revisión exacta del PDF usado
            ruta = guardar_card(card)
            registrar_datasheet(con, fila["datasheet_url"], sha1, ruta)
            if REVISAR_DIR in ruta.parents:
                con.execute("UPDATE cola SET estado='revisar', ruta=?, error=?, actualizado=? WHERE mpn_norm=?",
                            (_rel(ruta), f"{len(card['pinout'])} pines > {max_pines_auto()}: revisión humana",
                             time.time(), fila["mpn_norm"]))
                con.commit()
                hechas += 1
                log(f"   ? {fila['mpn']:22} {time.time() - t0:5.1f}s · {len(card['pinout'])} pines → chip_cards_revisar/")
                continue
            indexar_archivo(ruta)
            con.execute("UPDATE cola SET estado='hecha', ruta=?, error=NULL, actualizado=? WHERE mpn_norm=?",
                        (_rel(ruta), time.time(), fila["mpn_norm"]))
            hechas += 1
            log(f"   ✓ {fila['mpn']:22} {time.time() - t0:5.1f}s · {backend} · {modo} · {len(card['pinout'])} pines")
            pausa = float(os.environ.get("CARGADOR_PAUSA", "0") or 0)
            if pausa > 0:  # que la GPU se enfríe entre card y card (notebooks)
                time.sleep(pausa)
        except Descartar as e:
            descartadas += 1
            con.execute("UPDATE cola SET estado='descartada', error=?, actualizado=? WHERE mpn_norm=?",
                        (str(e)[:300], time.time(), fila["mpn_norm"]))
            log(f"   – {fila['mpn']:22} descartada: {e}")
        except (LLMError, ValueError, RuntimeError, urllib.error.URLError, TimeoutError,
                ConnectionError, json.JSONDecodeError, OSError) as e:
            fallos += 1
            falladas_en_esta_corrida.add(fila["mpn_norm"])  # se reintenta en otra corrida, no ya
            msg = f"{type(e).__name__}: {e}"[:300]
            con.execute("UPDATE cola SET estado='fallo', intentos=intentos+1, error=?, actualizado=? WHERE mpn_norm=?",
                        (msg, time.time(), fila["mpn_norm"]))
            log(f"   ✗ {fila['mpn']:22} {msg}")
            if isinstance(e, LLMError) and "conectar" in str(e):
                con.commit()
                log("✗ el modelo no responde: corto aquí para no quemar la cola")
                break
        con.commit()
    con.close()
    return {"hechas": hechas, "fallos": fallos, "descartadas": descartadas, "variantes": variantes}
