# Errores reales — 2026-12-03

`python dev/eval_errores_reales.py`

**Pregunta.** Si Chip555 hubiera revisado la placa ANTES de que su autor descubriera el error, ¿lo habría encontrado?

**Método.** Busqué en GitHub commits de proyectos KiCad cuyo mensaje describe un arreglo de conexiones (331
candidatos), elegí 20 que eran del tipo que las reglas cubren (diodos al revés, VDD/VSS cruzados, SDA/SCL, BOOT0,
CC del USB-C, pinouts) y revisé el `.kicad_pcb` de la versión anterior y de la arreglada. Cuenta como acierto un
hallazgo que está en la versión con el error y desaparece con el arreglo.

## Encontrados

| Proyecto | Error real (según el commit) | Chip555 en la versión con el error |
|---|---|---|
| techana/psu-breakout (v2.1 y v2.2) | Diodo de rueda libre D8 al revés: el ánodo en el nodo SW del LM2678, un corto cada vez que conmuta. El autor escribe que "both external review rounds missed this one". | **CONFIRMADO** — "diodo al revés: ánodo en el nodo de conmutación G3_SW y cátodo a masa" |
| magic-alt/fpga-servo | Polaridad del diodo D1 en VBUS (commit "correct diode polarity") | **CONFIRMADO** — "diodo al revés: ánodo en /VBUS_PROT y cátodo a masa" |

## No encontrados, y por qué (18 de 20)

- **En 14 casos el arreglo no tocó el `.kicad_pcb`**: se hizo solo en el esquemático (formato KiCad 8–10), por
  ejemplo VDD/VSS cruzados en un UCC27211 o SDA/SCL cruzados. Chip555 revisa esquemáticos con `kicad-cli`; acá solo
  había KiCad 7. En una PC con KiCad 10 esos casos se pueden revisar. Próximo paso: leer el `.kicad_sch` sin
  kicad-cli, para medirlos.
- **En 4 casos el PCB cambió pero el error es de un tipo que todavía no se revisa**: orientación de un MOSFET de
  protección de polaridad (open-ambient-sensor), un diodo en la red de reset (cosmac-color-life), pines CC del
  USB-C reasignados en el conector (powermod) y conectividad general del esquemático (WaveRig).
- **Errores de valores, no de conexiones.** En las 40 revisiones públicas de 4 placas de Olimex, los arreglos fueron
  valores de resistencias, la clase de PoE, el cargador de batería o el chip USB-UART. Para eso hacen falta las Chip
  Cards (valores del datasheet), no reglas de conexión.

## Qué se mejoró con esto

- Placas sin nombres de pin (KiCad 5 o generadas por script): el pad 1 de un diodo es el cátodo (convención de las
  librerías de KiCad), y los chips toman los nombres del símbolo oficial si los pads coinciden.
- Un diodo con el ánodo en el nodo de conmutación de una fuente es una alerta confirmada (antes era "probable").
- Etiquetas automáticas `Net-(U8-Pad15)` de KiCad 5 ya no cuentan como "etiqueta sola".

## Con el lector propio de esquemáticos (2026-12-03)

`core/kicad_sch.py` lee `.kicad_sch` de KiCad 6 a 10 sin kicad-cli (hojas, buses, alias de buses, varias hojas de
primer nivel de KiCad 10). Contra la netlist del PCB de las 29 placas del benchmark que tienen esquemático:
**3795 de 3798 redes iguales (99,92 %)**; las 3 distintas son puentes térmicos de una sola placa.

Con eso se pudieron medir 12 de los 14 casos que antes no se podían (los otros 4 repos no tienen `.kicad_pro`):

- **Encontrado:** sideburn/fujinet-xebook-kicad, "missed second USB-C CC pulldown" → PROBABLE "CC1 del USB-C sin
  conectar" en la versión con el error, desaparece con el arreglo.
- Posible: eelstretching/universal-strip-controller ("floating I2C pins") → desaparece un "~RST sin conectar"; no es
  el pin que nombra el commit, no se cuenta.
- No encontrados: VDD/VSS cruzados en SWARM_COMMs, CC del USB-C en powermod, polaridad de diodos (fpga-servo en el
  esquemático, office-status-lights), MOSFET de open-ambient-sensor, pinouts (SX1280, MAX3421E, SensorTestSetup,
  ATtiny412).

Total: **3 de 20** encontrados antes del arreglo (eran 2).

## Reglas del capítulo 3 (2026-12-03)

Cuatro reglas nuevas: MOSFET P de protección al revés (fuente en la entrada), diodo de la red RC de reset al revés,
CC del USB-C en un pad que no es A5/B5 (por nombre de pin o, sin nombres, por la red), divisor de realimentación
de reguladores ajustables contra la tensión que dice la red de salida (±8 %), y valor de los pull-up de I2C.

- **Nuevos encontrados:** open-ambient-sensor (Q1 al revés), powermod (CC en A8/B8), cosmac-color-life (D1 del
  reset al revés, en las tres placas).
- **Total: 6 de 20** encontrados antes del arreglo: techana, fpga-servo, fujinet-xebook, open-ambient-sensor,
  powermod, cosmac-color-life.
- **Ojo:** las tres reglas nuevas se escribieron mirando esos casos, así que no son casos "nunca vistos". La prueba
  honesta de estas reglas es que en las 30 placas limpias no agregan ningún aviso (0 falsas alarmas nuevas) y que
  las encuentren en placas nuevas.

## Dataset (2026-12-03)

Los 20 casos están en [`errores-reales.csv`](errores-reales.csv) para que cualquier herramienta se pueda medir
contra ellos: repo, commit que arregló el error (la versión con el error es su padre), clase de error, resumen del
mensaje del commit y qué encontró Chip555. No se copian los diseños: cada fila apunta al commit público en GitHub.
La columna `rule_written_after_seeing_case` marca los 3 aciertos que salen de reglas escritas después de estudiar el
caso, para que nadie los cuente como casos nunca vistos.
