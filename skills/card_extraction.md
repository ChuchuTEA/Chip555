# Skill: Extracción de Chip Cards
- Usá siempre la clave exacta `"pinout"` (nunca variantes como `"pinout_dip8"`).
- Verificá antes de responder que `operating_conditions.vcc_min_v < operating_conditions.vcc_max_v` y que `operating_conditions.vcc_max_v <= abs_max_ratings.vcc_max_v`.
- Incluí siempre `"verified": false` y la revisión exacta del datasheet en `source.datasheet_rev`.
