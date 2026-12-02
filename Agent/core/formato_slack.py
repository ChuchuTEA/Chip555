"""Markdown → mrkdwn de Slack. Sin dependencias de Slack: se puede testear y reusar."""
import re


def _tablas_a_bloque(texto: str) -> str:
    """Slack no renderiza tablas Markdown: las paso a un bloque de código alineado."""
    lineas, salida, i = texto.split("\n"), [], 0
    while i < len(lineas):
        if lineas[i].strip().startswith("|"):
            filas = []
            while i < len(lineas) and lineas[i].strip().startswith("|"):
                celdas = [c.strip().replace("**", "") for c in lineas[i].strip().strip("|").split("|")]
                if not all(set(c) <= set(":- ") for c in celdas):  # saltear |---|---|
                    filas.append(celdas)
                i += 1
            n = max(len(f) for f in filas)
            filas = [f + [""] * (n - len(f)) for f in filas]
            anchos = [max(len(f[c]) for f in filas) for c in range(n)]
            fmt = lambda f: "  ".join(f[c].ljust(anchos[c]) for c in range(n)).rstrip()
            bloque = [fmt(filas[0]), "  ".join("-" * a for a in anchos)] + [fmt(f) for f in filas[1:]]
            salida.append("```\n" + "\n".join(bloque) + "\n```")
        else:
            salida.append(lineas[i])
            i += 1
    return "\n".join(salida)


def md_a_slack(texto: str) -> str:
    """Markdown → mrkdwn de Slack (lo básico)."""
    texto = _tablas_a_bloque(texto)
    texto = re.sub(r"^#{1,6}\s*(.+)$", lambda m: "**" + m.group(1).replace("**", "").strip() + "**",
                   texto, flags=re.M)                              # títulos → negrita
    texto = re.sub(r"^\s*(-{3,}|\*{3,}|_{3,})\s*$", "", texto, flags=re.M)  # separadores ---
    texto = re.sub(r"\*\*(.+?)\*\*", r"*\1*", texto)            # negrita
    texto = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"<\2|\1>", texto)  # links
    return texto
