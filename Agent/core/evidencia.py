"""Evidencia del datasheet para cada hallazgo: la página donde el fabricante lo dice, con el texto resaltado.

Para un hallazgo sobre el pin "VIO_SEL" del U24 busca en el datasheet del MAX-M10S la página que habla de ese pin
(mejor si además dice "pull-up", "leave open", "capacitor"...), la recorta y resalta el texto (fondo amarillo y
subrayado). El datasheet sale, en este orden, de: datasheets/cache/, el link de la Chip Card, o el link que trae el
símbolo oficial de KiCad. Se guarda en datasheets/cache/ (no se sube al repo: es del fabricante).
"""
import hashlib
import os
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from core.config import BASE_DIR

CACHE = BASE_DIR / "datasheets" / "cache"
MAX_DESCARGAS = int(os.environ.get("CHIP555_MAX_DATASHEETS", 12))
USER_AGENT = "Mozilla/5.0 (Chip555; revisión de esquemáticos)"


@dataclass
class Evidencia:
    parte: str
    pagina: int          # 1 = primera
    frase: str           # el texto alrededor de lo encontrado (corto)
    imagen: Path | None  # recorte de la página con el resaltado
    url: str


# qué buscar según el hallazgo: (palabras del pin, palabras de contexto que suben el puntaje)
_CONTEXTO = [
    (r"pull-up|sin conectar|flotante", ["pull-up", "pull up", "pulled", "leave open", "left open", "unconnected",
                                        "floating", "internal", "must be connected", "not connected"]),
    (r"desacoplo|capacitor", ["capacitor", "decoupl", "bypass", "µf", "uf", "nf"]),
    (r"máximo absoluto", ["absolute maximum"]),
    (r"no coincide con el oficial", ["pin", "description", "function", "assignment"]),
    (r"diodo|protección", ["cathode", "anode", "polarity", "bidirectional", "unidirectional"]),
]


def _pin_del_hallazgo(h) -> list[str]:
    """Los nombres de pin que vale la pena buscar en el datasheet."""
    nombres = re.findall(r"oficial '([^']+)'", " ".join(h.evidencia))  # el nombre CORRECTO es el del oficial
    m = re.match(r"^(?:\[ALERTA\] )?(?:pin de alimentación |salida |pad térmico )?([~{}A-Za-z0-9_/+\-]+)", h.mensaje)
    if m and not nombres:
        nombres.append(m.group(1))
    m = re.search(r"alimenta \S+\.(\S+)", h.mensaje)
    if m:
        nombres.append(m.group(1))
    limpios = []
    for n in nombres:
        n = re.sub(r"[~{}]", "", n).strip()
        if len(n) >= 2 and n.upper() not in ("EL", "LA", "PIN"):
            # los datasheets escriben los activos-bajo de mil formas: RESET_N, NRESET, RESETN, RESET#
            limpios += [n, f"{n}_N", f"N{n}", f"{n}N", f"{n}#", f"{n}_B"] if len(n) <= 8 else [n]
    return list(dict.fromkeys(limpios))[:12]


def _descargar(url: str, destino: Path) -> Path | None:
    """Baja el PDF del fabricante (solo el datasheet de una parte con Chip Card; nada de la placa sale de la PC).
    Con CHIP555_SIN_INTERNET=1 no baja nada: se usan solo los datasheets que ya están en la cache."""
    if os.environ.get("CHIP555_SIN_INTERNET", "").lower() in ("1", "true", "si", "sí"):
        return None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/pdf,*/*"})
        with urllib.request.urlopen(req, timeout=30) as r:
            datos = r.read(60 * 1024 * 1024)
        if not datos.lstrip()[:5].startswith(b"%PDF"):
            return None
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(datos)
        return destino
    except Exception:
        return None


class Datasheets:
    """Consigue el PDF de cada parte una sola vez por revisión."""

    def __init__(self, permitir_red: bool = True, cache: Path | None = None):
        self.cache = cache or CACHE  # se lee al usar, no al importar
        sin_internet = os.environ.get("CHIP555_SIN_INTERNET", "").lower() in ("1", "true", "si", "sí")
        self.red = permitir_red and not os.environ.get("CHIP555_SIN_RED") and not sin_internet
        self.descargas, self._intentos, self._pdfs = 0, 0, {}

    def pdf(self, parte: str, urls: list[str]) -> tuple[Path | None, str]:
        if parte in self._pdfs:
            return self._pdfs[parte]
        nombre = re.sub(r"[^A-Za-z0-9._-]", "_", parte)
        local = self.cache / f"{nombre}.pdf"
        res = (local, "") if local.exists() else (None, "")
        if not res[0] and self.red:
            # primero https (también los http viejos de las librerías de KiCad, que casi siempre lo aceptan)
            candidatos = [u for u in urls if u and u.startswith("https://")]
            candidatos += [("https://" + u[7:]) for u in urls if u and u.startswith("http://")]
            candidatos += [u for u in urls if u and u.startswith("http://")]
            for url in dict.fromkeys(candidatos):
                if self._intentos >= MAX_DESCARGAS:
                    break
                self._intentos += 1
                if _descargar(url, local):
                    self.descargas += 1  # el aviso cuenta las que bajaron de verdad, no los intentos
                    res = (local, url)
                    break
        if res[0] and not res[1]:
            res = (res[0], next((u for u in urls if u and u.startswith("http")), ""))
        self._pdfs[parte] = res
        return res


def _grupos(terminos: list[str]) -> list[list[str]]:
    """['VIO_SEL', 'VIO_SEL_N', ..., 'SDA', 'SDA_N'] → [[VIO_SEL...], [SDA...]]: se busca por orden de importancia."""
    grupos = []
    for t in terminos:
        if grupos and (t.startswith(grupos[-1][0]) or t.endswith(grupos[-1][0]) or grupos[-1][0] in t):
            grupos[-1].append(t)
        else:
            grupos.append([t])
    return grupos


def _numeros(h) -> list[str]:
    """Números de pin del hallazgo: la fila "15 VIO_SEL" de la tabla de pines vale más que cualquier mención suelta."""
    nums = re.findall(r"pin (\w+): tu símbolo", " ".join(h.evidencia))
    return nums + ([h.pin] if h.pin else [])


def buscar_en_pdf(pdf: Path, terminos: list[str], contexto: list[str], salida: Path | None, numeros=()):
    """El primer pin que aparezca (en orden de importancia), en la página donde tiene más contexto alrededor.
    Devuelve (página, frase, imagen) o None."""
    for grupo in _grupos(terminos):
        r = _buscar_grupo(pdf, grupo, contexto, salida, numeros)
        if r:
            return r
    return None


def _buscar_grupo(pdf: Path, terminos: list[str], contexto: list[str], salida: Path | None, numeros=()):
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(str(pdf))
    mejor = None
    try:
        for i in range(min(len(doc), 120)):
            texto = doc[i].get_textpage().get_text_range()
            bajo = texto.lower()
            for t in terminos:
                pos = [m.start() for m in re.finditer(rf"(?<![A-Za-z0-9_]){re.escape(t.lower())}(?![A-Za-z0-9_])", bajo)]
                if not pos:
                    continue
                for p in pos[:20]:
                    ventana = bajo[max(0, p - 300): p + 300]
                    puntos = 3 + sum(ventana.count(c) * 2 for c in contexto) + (2 if "pin" in ventana else 0)
                    puntos -= 5 if re.search(r"\.{5,}", ventana) else 0  # índice
                    fila = bajo[max(0, p - 12): p]
                    if any(re.search(rf"(^|\s){re.escape(n.lower())}\s+$", fila) for n in numeros):
                        puntos += 15  # "15 VIO_SEL": la fila de la tabla de pines
                    if not mejor or puntos > mejor[0]:
                        mejor = (puntos, i, t, p, texto)
        if not mejor:
            return None
        _, i, termino, p, texto = mejor
        frase = _frase(texto, p)
        imagen = _resaltar(doc, i, terminos, list(contexto) + [f" {n} " for n in numeros], salida) if salida else None
        return i + 1, frase, imagen
    finally:
        doc.close()


def _frase(texto: str, p: int) -> str:
    """La fila de la tabla (o la línea) donde aparece, corta: es una cita para justificar, no una copia."""
    inicio = texto.rfind("\n", 0, p)
    fin = texto.find("\n", p)
    fin = len(texto) if fin < 0 else fin
    palabras = re.sub(r"\s+", " ", texto[inicio + 1: fin]).strip().split(" ")
    return " ".join(palabras[:28]) + (" …" if len(palabras) > 28 else "")


def _cajas(tp, palabra, escala, alto, entera):
    out, buscador = [], tp.search(palabra, match_case=False, match_whole_word=entera)
    for _ in range(40):
        oc = buscador.get_next()
        if not oc:
            break
        for k in range(tp.count_rects(*oc)):
            l, b, r, t = tp.get_rect(k)
            out.append((l * escala, (alto - t) * escala, r * escala, (alto - b) * escala))
    return out


def _resaltar(doc, i: int, terminos: list, contexto: list[str], salida: Path) -> Path | None:
    """Recorte de la página: en la fila que mejor lo explica, el pin y la razón resaltados (amarillo) y subrayados."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return None
    pagina = doc[i]
    tp = pagina.get_textpage()
    _, alto = pagina.get_size()
    escala = 2.0
    pines = [c for t in terminos for c in _cajas(tp, t, escala, alto, True)]
    razones = [c for t in contexto for c in _cajas(tp, t, escala, alto, False)]
    if not pines:
        return None
    misma_fila = lambda a, b: abs((a[1] + a[3]) / 2 - (b[1] + b[3]) / 2) < 7 * escala
    fila = max(pines, key=lambda c: (sum(misma_fila(c, r) for r in razones), -c[1]))
    pines = [c for c in pines if misma_fila(c, fila)]
    razones = [c for c in razones if misma_fila(c, fila)]
    img = pagina.render(scale=escala).to_pil().convert("RGBA")
    capa = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dib = ImageDraw.Draw(capa)
    for caja, principal in [(c, True) for c in pines] + [(c, False) for c in razones]:
        dib.rectangle(caja, fill=(255, 225, 0, 120) if principal else (255, 236, 110, 90))
        dib.line((caja[0], caja[3] + 2, caja[2], caja[3] + 2), fill=(220, 30, 30, 255), width=4 if principal else 3)
    img = Image.alpha_composite(img, capa).convert("RGB")
    y0 = max(0, int(fila[1] - 180 * escala / 2))
    y1 = min(img.height, int(fila[3] + 180 * escala / 2))
    img = img.crop((0, y0, img.width, y1))
    salida.parent.mkdir(parents=True, exist_ok=True)
    img.save(salida, optimize=True)
    return salida


def evidencias(hallazgos, partes: dict, carpeta: Path, permitir_red: bool = True, avisar=print) -> dict:
    """partes: ref → (número de parte, [urls de datasheet]). Devuelve id(hallazgo) → Evidencia."""
    ds = Datasheets(permitir_red)
    out = {}
    for h in hallazgos:
        if h.nivel == "INFO":
            continue
        ref = h.ref.split(", ")[0]
        if ref not in partes:
            continue
        parte, urls = partes[ref]
        terminos = _pin_del_hallazgo(h)
        if not terminos:
            continue
        pdf, url = ds.pdf(parte, urls)
        if not pdf:
            continue
        contexto = next((c for patron, c in _CONTEXTO if re.search(patron, h.mensaje + " ".join(h.evidencia))), [])
        clave = hashlib.sha1(f"{h.ref}{h.pin}{h.mensaje}".encode()).hexdigest()[:8]
        try:
            r = buscar_en_pdf(pdf, terminos, contexto, carpeta / f"{ref}_{clave}.png", _numeros(h))
        except Exception as e:  # un PDF raro no frena la revisión
            avisar(f"No pude leer el datasheet de {parte}: {e}")
            continue
        if r:
            out[id(h)] = Evidencia(parte, r[0], r[1], r[2], url)
    if ds.descargas:
        avisar(f"Datasheets descargados: {ds.descargas} (quedan en datasheets/cache/)")
    return out
