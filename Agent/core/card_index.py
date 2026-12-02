"""Índice local de Chip Cards en SQLite (FTS5). Escala a millones de cards.

- sincronizar(): pasa chip_cards/**/*.json al índice (solo lo nuevo/modificado).
- buscar(texto, k): devuelve las k cards más relevantes para una pregunta.
- bloque_cards(texto, k): texto listo para meter en el prompt.

Regla de búsqueda:
  1. Si la pregunta nombra números de parte (LM555, 7805, STM32H743VIT6...), se usan SOLO
     coincidencias por número de parte. Si ninguno está indexado, no se adjunta nada
     (así el modelo responde NO_DATOS / SIN CARD en vez de usar una card equivocada).
  2. Si no nombra partes ("regulador buck 3A con enable"), búsqueda de texto (FTS5, bm25).
"""
import json
import re
import sqlite3
import threading
from pathlib import Path

from core.chip_cards import CARDS_DIR

DB_PATH = CARDS_DIR.parent / "cards_index.db"
_lock = threading.Lock()
_sucio = True  # se sincroniza en la primera búsqueda del proceso

_VALOR = re.compile(r"^\d+([.,]\d+)?(v|mv|kv|a|ma|ua|uf|nf|pf|mf|f|h|uh|mh|nh|hz|khz|mhz|ghz|k|m|r|w|mw|c|°c|s|ms|us|ns|db|%|ohm|ohms)$", re.I)
_STOP = {
    "que", "qué", "del", "los", "las", "una", "uno", "con", "para", "por", "como", "cómo", "cual", "cuál",
    "cuantos", "cuántos", "tiene", "hace", "pasa", "este", "esta", "esto", "sobre", "pin", "pines", "chip",
    "componente", "the", "and", "for", "with", "what", "does", "how", "which", "this", "that", "pins",
    "esquema", "revisá", "revisa", "está", "bien", "dejo", "sin", "conectar", "función", "cumple",
}


def _norm(parte: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (parte or "").upper())


def _conectar() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH, timeout=30)
    try:
        con.execute("PRAGMA journal_mode=WAL")  # lectura mientras la carga nocturna escribe
    except sqlite3.OperationalError:
        con.close()  # discos de red / carpetas compartidas no soportan WAL
        con = sqlite3.connect(DB_PATH, timeout=30)
        con.execute("PRAGMA journal_mode=DELETE")
    con.executescript("""
        CREATE TABLE IF NOT EXISTS cards(
            id INTEGER PRIMARY KEY,
            path TEXT UNIQUE NOT NULL,
            part TEXT, part_norm TEXT, manufacturer TEXT, category TEXT,
            verified INTEGER, mtime REAL, json TEXT
        );
        CREATE INDEX IF NOT EXISTS ix_part_norm ON cards(part_norm);
        CREATE TABLE IF NOT EXISTS alias(part_norm TEXT, card_id INTEGER);
        CREATE INDEX IF NOT EXISTS ix_alias ON alias(part_norm);
        CREATE VIRTUAL TABLE IF NOT EXISTS cards_fts USING fts5(
            part, manufacturer, category, body, tokenize='unicode61 remove_diacritics 2'
        );
    """)
    return con


def _texto_plano(obj) -> str:
    if isinstance(obj, dict):
        return " ".join(_texto_plano(v) for v in obj.values())
    if isinstance(obj, list):
        return " ".join(_texto_plano(v) for v in obj)
    return "" if obj is None else str(obj)


def _upsert(con: sqlite3.Connection, ruta: Path, mtime: float):
    try:
        data = json.loads(ruta.read_text(encoding="utf-8"))
    except Exception:
        return False
    part = data.get("part_number") or ruta.stem
    fila = (str(ruta), part, _norm(part), data.get("manufacturer", ""), data.get("category", ""),
            int(bool(data.get("verified"))), mtime, json.dumps(data, ensure_ascii=False))
    viejo = con.execute("SELECT id FROM cards WHERE path=?", (str(ruta),)).fetchone()
    if viejo:
        con.execute("DELETE FROM cards_fts WHERE rowid=?", (viejo[0],))
        con.execute("""UPDATE cards SET part=?, part_norm=?, manufacturer=?, category=?, verified=?, mtime=?, json=?
                       WHERE id=?""", fila[1:] + (viejo[0],))
        rid = viejo[0]
    else:
        rid = con.execute("""INSERT INTO cards(path, part, part_norm, manufacturer, category, verified, mtime, json)
                             VALUES (?,?,?,?,?,?,?,?)""", fila).lastrowid
    con.execute("DELETE FROM alias WHERE card_id=?", (rid,))
    for v in data.get("variantes") or []:
        n = _norm(v.get("mpn", "") if isinstance(v, dict) else str(v))
        if n and n != fila[2]:
            con.execute("INSERT INTO alias(part_norm, card_id) VALUES (?,?)", (n, rid))
    cuerpo = _texto_plano({k: v for k, v in data.items() if k not in ("source", "schema_version")})
    con.execute("INSERT INTO cards_fts(rowid, part, manufacturer, category, body) VALUES (?,?,?,?,?)",
                (rid, part, fila[3], fila[4], cuerpo))
    return True


def sincronizar() -> dict:
    """Agrega/actualiza/borra según lo que hay en chip_cards/. Devuelve contadores."""
    global _sucio
    with _lock:
        con = _conectar()
        en_db = dict(con.execute("SELECT path, mtime FROM cards"))
        vistos, nuevas, actualizadas = set(), 0, 0
        if CARDS_DIR.exists():
            for ruta in CARDS_DIR.rglob("*.json"):
                if ruta.name == "pack.json":
                    continue
                clave, mtime = str(ruta), ruta.stat().st_mtime
                vistos.add(clave)
                if clave not in en_db:
                    nuevas += _upsert(con, ruta, mtime)
                elif en_db[clave] != mtime:
                    actualizadas += _upsert(con, ruta, mtime)
        borradas = 0
        for clave in set(en_db) - vistos:
            rid = con.execute("SELECT id FROM cards WHERE path=?", (clave,)).fetchone()[0]
            con.execute("DELETE FROM cards_fts WHERE rowid=?", (rid,))
            con.execute("DELETE FROM cards WHERE id=?", (rid,))
            con.execute("DELETE FROM alias WHERE card_id=?", (rid,))
            borradas += 1
        con.commit()
        total = con.execute("SELECT COUNT(*) FROM cards").fetchone()[0]
        con.close()
        _sucio = False
    return {"total": total, "nuevas": nuevas, "actualizadas": actualizadas, "borradas": borradas}


def indexar_archivo(ruta: Path) -> bool:
    """Agrega/actualiza UNA card al índice al instante (lo usa el cargador nocturno)."""
    with _lock:
        con = _conectar()
        ok = _upsert(con, Path(ruta), Path(ruta).stat().st_mtime)
        con.commit()
        con.close()
    return bool(ok)


def existe_parte(part_number: str) -> bool:
    con = _conectar()
    n = _norm(part_number)
    fila = (con.execute("SELECT 1 FROM cards WHERE part_norm=? LIMIT 1", (n,)).fetchone()
            or con.execute("SELECT 1 FROM alias WHERE part_norm=? LIMIT 1", (n,)).fetchone())
    con.close()
    return fila is not None


def marcar_sucio():
    """Llamar después de guardar/instalar/borrar cards: la próxima búsqueda re-sincroniza."""
    global _sucio
    _sucio = True


def total_cards() -> int:
    if _sucio:
        sincronizar()
    con = _conectar()
    n = con.execute("SELECT COUNT(*) FROM cards").fetchone()[0]
    con.close()
    return n


def _tokens_parte(texto: str) -> list[str]:
    salida = []
    for crudo in re.split(r"[\s,;:¿?¡!()\[\]{}\"'`/]+", texto or ""):
        crudo = crudo.strip(".")
        if not crudo or _VALOR.match(crudo):
            continue
        n = _norm(crudo)
        tiene_dig, tiene_letra = any(c.isdigit() for c in n), any(c.isalpha() for c in n)
        if (tiene_dig and tiene_letra and len(n) >= 3) or (n.isdigit() and len(n) >= 3):
            if n not in salida:
                salida.append(n)
    return salida


def buscar(texto: str, k: int = 5) -> list[dict]:
    """Devuelve [{part, path, verified, score, data}] ordenado por relevancia."""
    if _sucio:
        sincronizar()
    con = _conectar()
    puntajes: dict[int, float] = {}

    partes = _tokens_parte(texto)
    for tok in partes:
        filas = con.execute("""
            SELECT id, part_norm FROM cards
            WHERE part_norm = :t OR part_norm LIKE :t || '%' OR part_norm LIKE '%' || :t || '%'
               OR (length(part_norm) >= 4 AND :t LIKE part_norm || '%')
            UNION ALL
            SELECT card_id, part_norm FROM alias
            WHERE part_norm = :t OR part_norm LIKE :t || '%' OR (length(part_norm) >= 4 AND :t LIKE part_norm || '%')
            LIMIT 200""", {"t": tok}).fetchall()
        for rid, pn in filas:
            if pn == tok:
                s = 100
            elif pn.startswith(tok) or tok.startswith(pn):
                s = 70
            else:
                s = 40
            s -= abs(len(pn) - len(tok)) * 0.5  # más parecido en largo, mejor
            puntajes[rid] = max(puntajes.get(rid, 0), s)

    if not partes:
        palabras = [w for w in re.findall(r"\w{3,}", (texto or "").lower()) if w not in _STOP]
        if palabras:
            consulta = " OR ".join(f'"{w}"' for w in palabras[:20])
            try:
                for rid, rank in con.execute(
                        "SELECT rowid, bm25(cards_fts, 5.0, 2.0, 3.0, 1.0) FROM cards_fts "
                        "WHERE cards_fts MATCH ? ORDER BY 2 LIMIT ?", (consulta, k * 4)):
                    puntajes[rid] = max(puntajes.get(rid, 0), -rank)
            except sqlite3.OperationalError:
                pass

    if puntajes:  # a igual relevancia, primero las verificadas por un humano
        marcas = ",".join("?" * len(puntajes))
        for rid, ver in con.execute(f"SELECT id, verified FROM cards WHERE id IN ({marcas})", list(puntajes)):
            if ver:
                puntajes[rid] += 5
    mejores = sorted(puntajes.items(), key=lambda x: -x[1])[:k]
    resultado = []
    for rid, score in mejores:
        part, path, verified, js = con.execute(
            "SELECT part, path, verified, json FROM cards WHERE id=?", (rid,)).fetchone()
        resultado.append({"part": part, "path": path, "verified": bool(verified),
                          "score": round(score, 2), "data": json.loads(js)})
    con.close()
    return resultado


def bloque_cards(texto: str, k: int = 5, excluir: set[str] | None = None) -> tuple[str, list[str]]:
    """Texto '### CHIP CARD: X [VERIFIED]' + json para el prompt, y la lista de nombres."""
    bloques, nombres = [], []
    for c in buscar(texto, k):
        if excluir and c["part"] in excluir:
            continue
        estado = "VERIFIED" if c["verified"] else "UNVERIFIED"
        bloques.append(f"### CHIP CARD: {c['part']} [{estado}]\n```json\n"
                       f"{json.dumps(c['data'], ensure_ascii=False)}\n```")
        nombres.append(c["part"])
    return "\n\n".join(bloques), nombres
