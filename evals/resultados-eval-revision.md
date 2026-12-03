# Eval de la revisión con placas reales — 2026-12-02

`python dev/bajar_placas.py && python dev/eval_revision.py --carpeta evals/placas`

**Qué mide.** (1) Falsas alarmas: placas de código abierto ya fabricadas (Olimex, Antmicro, Great Scott Gadgets,
Corne). Un CONFIRMADO ahí es casi seguro un error de Chip555. (2) Detección: a cada placa se le siembra un error
conocido por vez (RESET flotante, VDD sin conectar, VDD a masa, masa a VCC, diodo al revés, I2C sin pull-up,
etiqueta sola) y se mide si lo encuentra.

| | Placas | Falsas alarmas CONFIRMADO | Detección de errores sembrados |
|---|---|---|---|
| Primera corrida (antes de corregir) | 8 | 34 (4,2 por placa) | 147/150 (98 %) |
| Después de corregir, placas de ajuste | 8 | 0 | 150/150 (100 %) |
| **Placas de control (nunca vistas)** | **4** | **0** | **66/66 (100 %)** |
| Con las 5 reglas de circuito (2026-12-03), las 12 placas | 12 | 0 | 258/258 (100 %) |
| **19 placas más, nunca vistas (2026-12-03), con librerías oficiales** | **19** | **6 (0,3 por placa)** | **306/309 (99 %)** |
| Las mismas 19 sin librerías oficiales | 19 | 20 (1,1 por placa) | 306/309 (99 %) |
| **Corrida completa 2026-12-03 (11 de ajuste + 19 de control), con librerías oficiales** | **30** | **6 (0,2 por placa)** | **531/534 (99,4 %)** |
| La misma sin librerías oficiales | 30 | 20 (0,7 por placa) | 531/534 (99,4 %) |

**Reglas de circuito (2026-12-03).** Cristal sin capacitor de carga, USB-C sin Rd de 5,1 kΩ, BOOT0 del STM32 sin
pull-down o fijo a VDD, USB/CAN sin ESD en el conector (informativo: muchos chips la traen interna; aparece en 6 de
las 12 placas, la mayoría Olimex), y señales entre chips de 5 V y de 3,3 V sin divisor. En las 12 placas limpias no
agregaron ningún PROBABLE nuevo; sus errores sembrados se detectan todos (54/54).

**Las 6 alarmas de las 19 placas nuevas.** 1 es un error real: ethersweep deja VBAT del STM32F103 sin conectar
(ST pide VBAT a VDD con 100 nF si no hay batería). 5 son de OpenRX (VDD del RFX2401C y un GND del SX1281 sin
conectar) y no las pude verificar: se cuentan como falsas alarmas. Sin librerías oficiales aparecen 14 más en
PolyKybd, cuyo símbolo casero llama "VCCA" al pin ~OE del 74AHC1G125: el circuito está bien, el nombre no; con el
símbolo oficial Chip555 usa los nombres correctos. Las 3 "no detectadas" son siembras sobre pines que en realidad no
son de alimentación (ese mismo "VCCA").

**Límites honestos.**
- Los errores sembrados son justo los tipos que las reglas buscan: el 100 % dice que las reglas disparan, no que
  encuentren cualquier error. Errores de otro tipo (valores de componentes, niveles lógicos, layout) no se miden acá.
- 4 placas de control es poco. Cada placa nueva que se sume es un test más.
- Los PROBABLE no se cuentan como error: son avisos (ej. "VBAT del TP4054 sin capacitor", que en esas placas está
  resuelto en la batería).

**Qué se corrigió con la primera corrida.** Pines GND tomados como alimentación (en KiCad también son power_in),
pads térmicos (THERMAL_PAD, PowerPAD), pines opcionales (VPP del FT4232, VDDA1P8 del DP83867), flags open-drain en
la misma red, eFuses en paralelo, el "SDA" del I2S, redes `Net-(U58-GND)`, TVS bidireccionales con símbolo K/A, y
etiquetas de documentación en conectores (188 avisos en la Kria → 1 línea informativa).

**Informe en inglés.** `docs/Chip555_Validation_Report.pdf` (APA) documenta método, resultados, comparación con otras
herramientas, límites y próximas versiones.
