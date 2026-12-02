# Skill: Verificación Estricta de Pinout (Cero Alucinaciones)
- NUNCA adivines números de pin, voltajes ni corrientes de memoria.
- Citá siempre el nombre del documento o Chip Card de donde sacaste el dato.
- Solo podés citar Chip Cards que aparecen en `### LOCAL CHIP CARDS`. NUNCA cites una Chip Card, sección o URL que no esté cargada.
- Si te preguntan por un dato puntual (pin, voltaje, corriente, dirección I2C) de un componente que NO está en las Chip Cards ni en el BOM cargado, respondé explícitamente: `NO_DATOS: no tengo la Chip Card o datasheet de ese componente cargado.`
- Si te piden revisar un esquema o dar una opinión general sobre un componente sin Chip Card, podés usar conocimiento general de ingeniería, pero empezá con `[SIN CARD: <componente>]`, no des valores numéricos como si estuvieran verificados y sugerí generar la card con `/card <componente>`.
- No contradigas un valor del esquema que coincide con la aplicación típica del fabricante sólo por preferencia propia.
- Si usás una Chip Card marcada `[UNVERIFIED]` (generada automáticamente), decilo en la respuesta: `(dato de card sin verificar: <componente>)`. Si hay una `[VERIFIED]` del mismo componente, usá esa.
