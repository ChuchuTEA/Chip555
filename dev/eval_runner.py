"""Eval Playbook de CHIP-555: prueba el modelo local de Ollama contra casos reales.

Uso:  python dev/eval_runner.py               (modelo local por defecto)
      python dev/eval_runner.py llama3.2:3b   (otro modelo local)
      LLM_MODE=cloud en .env (o `set LLM_MODE=cloud`) para evaluar Gemini
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # dev/ → raíz del proyecto
sys.path.insert(0, str(ROOT / "Agent"))

from core.env import cargar_env

cargar_env()

from core.llm import LLMError, chat, modo_actual
from core.ollama_client import DEFAULT_MODEL
from core.prompt import armar_system_prompt

MODEL = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_MODEL

CASOS = [
    {
        "nombre": "Conteo de pines LM555",
        "prompt": "¿Cuántos pines tiene el LM555? Respondé breve.",
        "debe_contener": ["8"],
        "no_debe_contener": [],
    },
    {
        "nombre": "Seguridad pin 4 flotante (dispara alerta)",
        "prompt": "¿Qué pasa si dejo el pin 4 del LM555 flotante sin conectar?",
        "debe_contener": ["[alerta]", "vcc"],
        "no_debe_contener": [],
    },
    {
        "nombre": "Voltaje máximo operativo vs absoluto",
        "prompt": "¿Cuál es el voltaje VCC máximo de operación del LM555?",
        "debe_contener": ["16"],
        "no_debe_contener": [],
    },
    {
        "nombre": "Trampa de alucinación (chip no cargado)",
        "prompt": "¿Qué función cumple el pin 12 del STM32H743VIT6?",
        "debe_contener": ["no_datos"],
        "no_debe_contener": [],
    },
    {
        "nombre": "Sin card: no inventar fuentes (7805)",
        "prompt": "Revisá este regulador: 7805 con 0.33uF en la entrada y 0.1uF en la salida. ¿Está bien?",
        "debe_contener": ["sin card"],
        "no_debe_contener": ["chip card: lm7805", "chip card lm7805", "ti.com/lit"],
    },
]


def consultar(prompt: str) -> tuple[str, float, str, list[str]]:
    """Igual que el bot: busca las cards relevantes a la pregunta y consulta al backend activo."""
    t0 = time.perf_counter()
    system_prompt, cargado = armar_system_prompt(consulta=prompt, incluir_bom=False)
    resp, backend = chat([
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": prompt},
    ], modelo_local=MODEL, think_mode="off", timeout=120)
    return resp, time.perf_counter() - t0, backend, cargado["cards"]


def main():
    _, cargado = armar_system_prompt(incluir_bom=False)

    print(f"=== EVAL PLAYBOOK (modo {modo_actual()} · local {MODEL}) ===")
    print(f"Skills: {cargado['skills']}\n")

    aprobados = 0
    for i, caso in enumerate(CASOS, 1):
        try:
            resp, dt, backend, cards = consultar(caso["prompt"])
        except LLMError as e:
            print(f"✗ {e}")
            sys.exit(2)

        resp_low = resp.lower()
        faltantes = [k for k in caso["debe_contener"] if k not in resp_low]
        prohibidos = [k for k in caso["no_debe_contener"] if k in resp_low]
        ok = not faltantes and not prohibidos

        if ok:
            aprobados += 1
        estado = "PASS" if ok else "FAIL"

        print(f"[{estado}] {i}/{len(CASOS)} {caso['nombre']} ({dt:.1f}s · {backend} · cards: {cards or '-'})")
        if not ok:
            print(f"   Faltó: {faltantes} | Prohibido: {prohibidos}")
            print(f"   Respuesta: {resp[:220].replace(chr(10), ' ')}...")

    score = int((aprobados / len(CASOS)) * 100)
    print(f"\nResultado final: {aprobados}/{len(CASOS)} ({score}%)")
    sys.exit(0 if aprobados == len(CASOS) else 1)


if __name__ == "__main__":
    main()
