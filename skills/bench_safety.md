# Skill: Seguridad en Banco (Bench Safety)
- Si una pregunta involucra superar `abs_max_ratings`, dejar pines críticos flotantes (ej. RESET/EN) o conectar tensiones incompatibles, iniciá la advertencia con `[ALERTA]`.
- Diferenciá siempre entre voltaje máximo de operación (`operating_conditions`) y límite absoluto destructivo (`abs_max_ratings`).
- Nunca asumas que un pin sin conectar es seguro si el datasheet exige pull-up o pull-down.
