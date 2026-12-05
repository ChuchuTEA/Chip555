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

## Benchmark ampliado a 109 placas (2026-12-03)

`python dev/bajar_placas.py && python dev/eval_revision.py --fuente auto` (las del grupo control3)

**De dónde salen las 79 nuevas.** Búsqueda en GitHub de repositorios con archivos de KiCad, en dos grupos:
`control3-empresa` (empresas que venden la placa: Olimex, Antmicro, Great Scott Gadgets, Libre Solar, Machdyne…) y
`control3-comunidad` (proyectos con 40+ estrellas). Una placa por repositorio (la más grande que no sea backup,
panel ni ejemplo). Nadie las miró antes de medir. **Qué tan confiables son:** las de empresa están fabricadas y a la
venta; las de comunidad, en su mayoría, publican Gerbers o fotos de la placa armada, pero tener estrellas no
garantiza que la placa funcione, y hay proyectos en desarrollo (SPIRIT). Se sacaron 2 reconstrucciones por
ingeniería inversa (DJI, Sony Vaio): no son diseños, son dibujos de placas ajenas.

| | Placas | Alarmas CONFIRMADO en placas limpias | Errores sembrados detectados |
|---|---|---|---|
| 30 anteriores (solo PCB) | 30 | 6 | 531/534 (99,4 %) |
| 79 nuevas (esquemático propio; KiCad 5 con símbolos oficiales) | 79 | 2 | 898/918 (97,8 %) |
| **Total** | **109** | **8 (0,07 por placa)** | **1429/1452 (98,4 %)** |

**Las 2 alarmas nuevas, sin verificar con el autor:** SPIRIT cm5-carrier deja todo el módulo LTE EG25-G sin
conectar (el proyecto está en desarrollo) y silkscreen-pcb tiene el VCC del DS3231 en GND (pin 2 según el
datasheet: parece un error real).

**Lo que se corrigió con la primera corrida (71 alarmas → 2):** el pin V− de los operacionales en −12 V se tomaba
como masa en un riel positivo (placas de audio y Eurorack con fuente partida: 18 alarmas en 5 placas). Ahora un riel
negativo (-12V, VEE, V-, NEG) no cuenta como alimentación positiva.

**Por qué baja la detección (97,8 %):** diodos de la matriz de teclados (ferris) al revés no se pueden detectar sin
saber hacia dónde escanea el firmware (6 de las 20 no detectadas), y dos placas panelizadas repiten el circuito y
"tapan" la siembra.

**Lector de esquemáticos en las nuevas:** 2012 de 2015 redes iguales a kicad-cli (22 placas KiCad 6-7; corregido:
una etiqueta local GND en la hoja de un símbolo GND es la misma red) y 2789 de 2812 iguales al PCB (30 placas; la
diferencia es una placa cuyo PCB quedó viejo respecto de su esquemático: el lector coincide 100 % con kicad-cli).

**Placas hechas por IA:** solo 4 públicas con archivos de KiCad (pcb-agent-workflow, CircuitPilot,
kicad-orchestrator, pcb-design-skill). Chip555 marca un PROBABLE (VCC_RF sin conectar en el breakout del MAX-M10S,
que es una salida opcional: aviso de más). Es muy poco para sacar conclusiones; HeyPCB necesita la cuenta del usuario.

## Placas hechas en HeyPCB (2026-12-03)

`python dev/eval_heypcb.py evals/cache/heypcb_muestra.json` (los diseños no se suben al repo: van a evals/cache/)

**De dónde.** Circuit World, la galería de HeyPCB, tiene unas 40.000 placas, pero la mayoría son proyectos de GitHub
importados (no hechos por IA). Las de "Publicadas recientemente" son proyectos hechos en HeyPCB, la plataforma de
diseño con IA, y publicados por sus usuarios con licencia abierta. Los términos de HeyPCB permiten ver y copiar
lo publicado pero no el scraping masivo: se abrieron 7 placas a mano, como lo haría un usuario, y solo se guardan
los resultados. No se sabe cuánto editó cada persona lo que generó la IA.

**Resultado (con las librerías oficiales de KiCad 10):** 6 avisos PROBABLE en 7 placas, 0 CONFIRMADO.

- "build me arduino uno": la red de 5 V que alimenta al ATmega328P no tiene ninguna fuente (no hay regulador de
  5 V y el VBUS del USB solo llega al CH340): la placa no arrancaría. La primera corrida NO lo vio; se agregó la
  regla "¿de dónde sale esta alimentación?" (INFO: en 110 placas que funcionan aparece 12 veces, rieles que entran
  por conectores grandes o salen de pines internos). También marca que el cátodo del diodo de protección D5 no va
  a ningún lado (el diodo no protege nada).
- "Business Keychain" (nRF52833): VSS_PA sin conectar (masa del amplificador de RF: parece un error real), VDDH
  sin conectar (en modo normal va unido a VDD) y VBUS sin conectar (opcional sin USB: aviso de más).
- Las otras 5: sin avisos. Tres usan símbolos propios de HeyPCB que no están en KiCad (PCM2704C, TCAN3413, ESP32
  DevKit): esos chips se revisan solo con las reglas generales.

**Conclusión honesta:** 7 placas no alcanzan para medir; sirven para ver qué errores dejan los diseños hechos con
IA. Dos de siete tienen errores que impiden que funcionen, y el más grave era justo uno que Chip555 no buscaba.

## Capacitor de salida del LDO por valor (2026-12-04)

Regla 12, con una tabla a mano de 7 LDO comunes cuyo mínimo de salida es claro en el datasheet (AMS1117 22 µF,
LM1117 10 µF, AP2112/XC6206/MCP1700/ME6211/RT9013 1 µF). Solo PROBABLE: la tabla no es una Chip Card revisada.
En las placas del benchmark, 14 tienen alguno de esos LDO; marca 1: SdtElectronics Xassette-Asterisk, un XC6206
con 0,1 µF en la salida de CSI-DVDD. No pudimos confirmar si es un error real o si funciona igual en esa placa.
Si un capacitor tiene un valor que no se entiende, la regla no opina.

## Regla 11 ("¿de dónde sale esta alimentación?") afinada (2026-12-04)

En las 44 placas con esquemático que hay en esta máquina daba 8 avisos INFO en placas que funcionan. Ahora da 0,
y la placa de Arduino hecha por IA lo sigue marcando (test). Las causas:

- **Un puente de 0 Ω nunca contaba como fuente** (error de código: `0 or 99` da 99). Además Antmicro escribe la
  huella en el valor (`R_0R_22.4A_0603`, `R_10k_0402`) y no se entendía el valor: 3 avisos. Ahora se entiende, y
  eso también deja que la regla 10 mida los pull-up de esas placas.
- **Salida del regulador interno de un chip** (`VDD_3V3` del USB3310C: solo el pin y su capacitor, en una red sin
  nombre): no es una alimentación que falte. 1 aviso.
- **Varios pines de un conector grande en la misma red** (el conector del SOM de la Kria): entra corriente por ahí. 1.
- **Net tie** (`NT1` en la HackRF une dos nombres del mismo riel) y **batería por un conector** (VBAT). 2.
- **Filtro RC desde un riel analógico** (`+5VA` → 100 Ω → VDD del amplificador): `+5VA` no se leía como 5 V. 1.

Detección de errores sembrados sin cambios (588/597, 98,5 %; hay 3 casos más de diodo porque ahora `+5VA` cuenta
como riel) y las alarmas CONFIRMADO en placas limpias, iguales.

**Repetido con las 113 placas y los 22.589 símbolos oficiales de KiCad 10:** 13 avisos → 0. Esa medición encontró
una regresión que la chica no veía: contar "2 pines de un conector" como entrada borraba el aviso del Arduino hecho
por IA (el shield trae 5 V en IOREF y en 5V). Ahora hacen falta 3 pines, más `PWR*` (el conector Eurorack del VCO).
Detección 1488/1521 (97,8 %), alarmas CONFIRMADO en placas que funcionan: 9 → 8 (el DS3231 alimentado desde VBAT
con VCC a masa, que es un modo válido de ese RTC, pasó a PROBABLE).

## Práctica y examen (2026-12-05)

Hasta hoy las reglas se ajustaban mirando las mismas placas con las que después se medía. Desde ahora:
`dev/separar_examen.py` sorteó con semilla fija el 30 % de cada grupo como **examen** (`evals/examen.txt`, 34 placas).
Las reglas se ajustan con las de **práctica**; `python dev/eval_revision.py --fuente auto --grupo ambos` mide las dos y
del examen muestra solo los totales. Aviso honesto: las 34 de examen ya se habían mirado una vez (la regla 11, el
4 de diciembre); desde hoy no se miran más.

| Grupo | Placas | Errores sembrados detectados | Alarmas CONFIRMADO en placas que funcionan |
|---|---|---|---|
| Práctica | 88 | 1114 de 1134 (98,2 %) | 7 (0,08 por placa) |
| Examen | 34 | 473 de 486 (97,3 %) | 1 (0,03 por placa) |
| **Nuevas, a ciegas** | 9 | 99 de 99 (100 %) | **6 (0,67 por placa)** |

**Las 9 nuevas** salieron de repositorios que nadie había mirado y se midieron una sola vez, sin tocar nada. Dieron
diez veces más alarmas falsas que las conocidas: las 6 en una sola placa (AnyShake Explorer), todas por la misma causa.
Un riel analógico negativo llamado `A-2V5` se leía como +2,5 V, y el V− de cada operacional quedaba como "pin de masa
en una alimentación". Se corrigió (`_negativa` reconoce `A-2V5`, `D-5V`; `VCC-3V3` sigue siendo positivo) y esas 9
pasaron a práctica, porque ya se miraron. Conclusión: con placas conocidas los números se ven mejor de lo que son;
cada versión tiene que sumar placas nuevas y publicar la primera medición a ciegas.
