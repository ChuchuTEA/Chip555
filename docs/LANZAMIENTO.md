# Cómo se lanza una versión

Para el que mantiene el proyecto. En orden; cada paso dice qué lo comprueba.

## Antes (el mismo día)

1. `python dev/chequeo_lanzamiento.py` en verde: tests, arquitectura, cifras del README iguales a las del informe,
   archivos de comunidad, nada prohibido ni claves en git.
2. Benchmark: `python dev/bajar_placas.py` y `python dev/eval_revision.py --fuente auto`. Si los números cambiaron,
   actualizá el informe (`docs/`), los dos README y el CHANGELOG, y volvé al paso 1.
3. Historial: `git log --format="%an <%ae>" | sort | uniq -c` muestra solo direcciones tuyas o de Claude, y no hay
   archivos sensibles en ningún commit viejo (`git log --all --name-only --format= | sort -u`).

## El release

4. Subí `VERSION` (por ejemplo `1.0.0`), poné la fecha en su sección del `CHANGELOG.md` y commiteá.
5. `git tag v1.0.0 && git push && git push --tags`. El workflow **instalador** arma el `.exe`, el instalador y el zip
   del PCM, y crea un Release **en borrador** con esos archivos, el informe y las notas sacadas del CHANGELOG.
6. Bajá el instalador del borrador y probalo en una PC sin Python (una máquina virtual o la de alguien): instalar,
   abrir KiCad, tocar el botón, revisar una placa, desinstalar y ver que el botón desaparece. Si algo falla, borrá
   el borrador y el tag, arreglá, y volvé al paso 4.
7. Publicá el borrador desde GitHub (Releases → Edit → Publish release).

## Después

8. Hacé públicos `Chip555` y `chip555-packs` si todavía no lo son (`chip555 actualizar` necesita el de packs).
9. PCM oficial de KiCad: merge request a `gitlab.com/kicad/addons/metadata` con el `metadata.json` del zip y la
   `download_url`, `download_sha256` y tamaños que imprime `python dev/empaquetar_pcm.py`.
10. Firma del instalador: con un release ya publicado, pedí el programa de SignPath Foundation
    (https://signpath.org/apply). Piden licencia OSI, builds automáticos, MFA en GitHub y una política publicada:
    es `docs/CODE_SIGNING.md`. Cuando aprueben, se suma el paso de firma al workflow.
11. Issues con la etiqueta `good first issue`: revisar las traducciones (una por idioma), revisar cards de los packs
    con menos revisiones, sumar casos a `evals/errores-reales.csv`.
