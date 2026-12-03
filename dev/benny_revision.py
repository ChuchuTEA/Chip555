"""Benny-HW revisa placas de KiCad que le suben a Slack: .kicad_pcb, .kicad_sch, .kicad_pro o el proyecto en .zip.

Contesta en el hilo con lo más grave (y qué hacer) y sube el reporte HTML con la evidencia de los datasheets.
Separado de slack_bot.py para poder probarlo sin Slack.
"""
import tempfile
import urllib.request
from pathlib import Path

from core.revision import EXT_KICAD, entrada_de_archivos, resumen_chat, revisar_archivo

MAX_BYTES = 60 * 1024 * 1024


def archivos_kicad(archivos: list[dict]) -> list[dict]:
    return [f for f in archivos or [] if Path(f.get("name", "")).suffix.lower() in EXT_KICAD
            and f.get("size", 0) <= MAX_BYTES]


def bajar(f: dict, token: str, carpeta: Path) -> Path:
    url = f.get("url_private_download") or f.get("url_private")
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    destino = carpeta / Path(f["name"]).name
    with urllib.request.urlopen(req, timeout=60) as r:
        destino.write_bytes(r.read(MAX_BYTES + 1))
    return destino


def revisar_en_slack(client, token: str, canal: str, thread_ts: str, archivos: list[dict], bajar_fn=bajar) -> str:
    """Devuelve el texto que se publicó (para logs y tests)."""
    aviso = client.chat_postMessage(channel=canal, thread_ts=thread_ts,
                                    text=":mag: Revisando tu placa con Chip555 (conexiones, símbolos y datasheets)...")
    with tempfile.TemporaryDirectory(prefix="benny_") as tmp:
        carpeta = Path(tmp)
        try:
            bajados = [bajar_fn(f, token, carpeta) for f in archivos_kicad(archivos)]
            entrada = entrada_de_archivos(bajados, carpeta)
            if not entrada:
                texto = ("No encontré un archivo de KiCad para revisar. Subí el `.kicad_pcb`, o el proyecto entero "
                         "en `.zip` (con el `.kicad_pro` y todas las hojas del esquemático).")
            else:
                if entrada.suffix == ".kicad_sch" and not entrada.with_suffix(".kicad_pcb").exists():
                    pass  # se revisa igual con kicad-cli; si el esquemático tiene hojas, conviene el .zip
                r = revisar_archivo(entrada, avisar=lambda m: None)
                texto = resumen_chat(r)
                if entrada.suffix == ".kicad_sch":
                    texto += ("\n_Si tu esquemático tiene varias hojas, mandame el proyecto en .zip: así las "
                              "reviso todas._")
                texto += "\n" + _subir_reporte(client, canal, thread_ts, r)
        except Exception as e:  # nunca dejar el aviso colgado
            texto = f":warning: No pude revisar la placa: `{type(e).__name__}: {e}`"
    client.chat_update(channel=canal, ts=aviso["ts"], text=texto[:3900])
    return texto


def _subir_reporte(client, canal, thread_ts, r) -> str:
    if not r.reporte:
        return ""
    html = r.reporte.with_suffix(".html")
    subidas = [{"file": str(html), "title": f"Reporte Chip555 · {r.entrada.name}"}]
    for ev in list((r.evidencias or {}).values())[:4]:  # las páginas del datasheet que justifican
        if ev.imagen and ev.imagen.exists():
            subidas.append({"file": str(ev.imagen), "title": f"Datasheet {ev.parte}, pág. {ev.pagina}"})
    try:
        client.files_upload_v2(channel=canal, thread_ts=thread_ts, file_uploads=subidas)
        return "_Reporte completo y páginas del datasheet adjuntos abajo._"
    except Exception as e:
        if "missing_scope" in str(e):
            return ("_Para mandarte el reporte completo me falta el permiso `files:write`: agregalo en la "
                    "configuración de la app de Slack (está en slack_manifest.json) y reinstalala._")
        return f"_No pude subir el reporte: {e}_"
