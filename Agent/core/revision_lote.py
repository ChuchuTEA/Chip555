"""Revisar todos los proyectos de KiCad de una PC de una vez (modo pendrive y `chip555 revisar-todo`).

Busca proyectos (.kicad_pro, o .kicad_sch/.kicad_pcb sueltos) en las carpetas habituales, revisa cada uno y arma un
índice HTML con el veredicto de todos. Con `carpeta_informes`, los informes quedan ahí (por ejemplo en el pendrive)
y no se escribe nada en las carpetas de los proyectos.
"""
import hashlib
import html
import os
from datetime import datetime
from pathlib import Path

from core.revision import revisar_archivo
from core.traduccion import T

_SALTEAR = {"node_modules", ".git", "$recycle.bin", "appdata", "windows", "program files", "program files (x86)",
            "programdata", "__pycache__", ".venv", "venv", "site-packages"}
_SALTEAR_SUFIJOS = ("-backups", "_revision_archivos")


def carpetas_habituales() -> list[Path]:
    """Donde la gente guarda sus proyectos de KiCad: Documentos (también el de OneDrive), Escritorio y Descargas."""
    casa = Path.home()
    candidatas = [casa / "Documents", casa / "Documentos", casa / "OneDrive" / "Documents",
                  casa / "OneDrive" / "Documentos", casa / "Desktop", casa / "Escritorio",
                  casa / "OneDrive" / "Desktop", casa / "OneDrive" / "Escritorio", casa / "Downloads",
                  casa / "Descargas"]
    vistas, out = set(), []
    for c in candidatas:
        try:
            real = c.resolve()
        except OSError:
            continue
        if c.is_dir() and real not in vistas:
            vistas.add(real)
            out.append(c)
    return out


def buscar_proyectos(raices, profundidad: int = 6, limite: int = 500) -> list[Path]:
    """Un archivo por proyecto: el .kicad_pro si hay; si no, el esquemático raíz o el PCB."""
    encontrados = []
    for raiz in raices:
        for carpeta, subcarpetas, archivos in os.walk(raiz):
            nivel = len(Path(carpeta).relative_to(raiz).parts)
            subcarpetas[:] = [d for d in subcarpetas if d.lower() not in _SALTEAR and not d.startswith(".")
                              and not d.lower().endswith(_SALTEAR_SUFIJOS) and nivel < profundidad]
            pro = [a for a in archivos if a.endswith(".kicad_pro")]
            if pro:
                encontrados += [Path(carpeta) / a for a in sorted(pro)]
            else:  # sin .kicad_pro (proyectos viejos o copiados a medias): los PCB que haya
                encontrados += [Path(carpeta) / a for a in sorted(archivos) if a.endswith(".kicad_pcb")]
            if len(encontrados) >= limite:
                return encontrados[:limite]
    return encontrados


def _carpeta_de(proyecto: Path, base: Path) -> Path:
    """Una carpeta por proyecto, aunque dos se llamen igual en lugares distintos."""
    marca = hashlib.sha1(str(proyecto.resolve()).encode("utf-8")).hexdigest()[:6]
    return base / f"{proyecto.stem}-{marca}"


def revisar_todos(proyectos, carpeta_informes: Path | None = None, avisar=print) -> list[dict]:
    filas = []
    for i, p in enumerate(proyectos, 1):
        avisar(f"[{i}/{len(proyectos)}] {p}")
        destino = _carpeta_de(p, carpeta_informes) if carpeta_informes else None
        try:
            r = revisar_archivo(p, avisar=lambda *_: None, carpeta_informe=destino)
            probables = sum(h.nivel == "PROBABLE" for h in r.hallazgos)
            filas.append({"proyecto": p, "confirmados": r.alertas, "probables": probables,
                          "informe": r.reporte.with_suffix(".html") if r.reporte else None, "error": ""})
        except Exception as e:  # un proyecto roto no frena a los demás
            filas.append({"proyecto": p, "confirmados": 0, "probables": 0, "informe": None, "error": str(e)[:200]})
    return filas


def indice_html(filas, destino: Path) -> Path:
    """Una página con todos los proyectos, los que tienen errores primero."""
    filas = sorted(filas, key=lambda f: (not f["error"] and f["confirmados"] == 0, -f["confirmados"], -f["probables"]))
    renglones = []
    for f in filas:
        if f["error"]:
            estado = f"<span style='color:#a1a1aa'>{html.escape(f['error'])}</span>"
        elif f["confirmados"]:
            estado = (f"{T('confirmadas')}: <b style='color:#dc2626'>{f['confirmados']}</b> · "
                      f"{T('para_revisar')}: {f['probables']}")
        elif f["probables"]:
            estado = f"<span style='color:#d97706'>{T('para_revisar')}: {f['probables']}</span>"
        else:
            estado = f"<span style='color:#16a34a'>{T('ver_ok')}</span>"
        enlace = (f"<a href='{f['informe'].resolve().as_uri()}'>{html.escape(f['proyecto'].stem)}</a>"
                  if f["informe"] else html.escape(f["proyecto"].stem))
        renglones.append(f"<tr><td>{enlace}<div class=r>{html.escape(str(f['proyecto'].parent))}</div></td>"
                         f"<td>{estado}</td></tr>")
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(f"""<!DOCTYPE html><html><meta charset=utf-8><title>Chip555</title>
<style>body{{font:14px system-ui,sans-serif;margin:32px;color:#18181b}}td{{padding:8px 12px;border-bottom:1px solid #e4e4e7;
vertical-align:top}}.r{{font-size:12px;color:#71717a}}a{{color:#18181b}}</style>
<h1>Chip555 · {len(filas)} {T("proyectos")}</h1><p class=r>{datetime.now():%Y-%m-%d %H:%M}</p>
<table>{"".join(renglones)}</table></html>""", encoding="utf-8")
    return destino
