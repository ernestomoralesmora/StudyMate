"""Llamadas a Groq con respuesta en JSON validado por esquema.

La clave se lee de la variable de entorno GROQ_API_KEY (nunca va en el código).
Al LLM solo se le envía texto: nunca imágenes de la cámara.
"""

import json
import os
import sys

MODELO = "openai/gpt-oss-120b"


class ErrorConexionLLM(RuntimeError):
    """No se ha podido hablar con Groq (sin clave, sin red o error del servicio)."""


ESQUEMA_TEST = {
    "type": "object",
    "properties": {
        "preguntas": {
            "type": "array",
            "items": {
                "type": "object",
                # La respuesta correcta se pide como TEXTO (no como letra) y antes que las
                # incorrectas: así el modelo no puede equivocarse de letra. La app coloca
                # luego las tres opciones y reparte la correcta entre A, B y C.
                "properties": {
                    "enunciado": {"type": "string"},
                    "respuesta_correcta": {"type": "string"},
                    "explicacion": {"type": "string"},
                    "incorrectas": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["enunciado", "respuesta_correcta", "explicacion", "incorrectas"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["preguntas"],
    "additionalProperties": False,
}


def _clave_groq() -> str:
    clave = os.environ.get("GROQ_API_KEY", "").strip()
    if clave or sys.platform != "win32":
        return clave
    # Una terminal ya abierta puede no haber heredado los cambios del usuario.
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as entorno:
            valor, _ = winreg.QueryValueEx(entorno, "GROQ_API_KEY")
    except OSError:
        return ""
    return valor.strip() if isinstance(valor, str) else ""


def consultar_json(
    peticion: str,
    esquema: dict,
    nombre: str,
    temperatura: float = 0.2,
) -> dict:
    """Envía la petición a Groq y devuelve el JSON que cumple `esquema`.

    Lanza ErrorConexionLLM si no hay clave, no hay red o el servicio falla,
    y ValueError si la respuesta llega vacía o no es JSON.
    """
    try:
        from groq import Groq
    except ImportError as error:
        raise ErrorConexionLLM(
            "Falta la librería groq: ejecuta pip install -r requirements.txt"
        ) from error
    clave = _clave_groq()
    if not clave:
        raise ErrorConexionLLM(
            "No está definida la variable GROQ_API_KEY (tras el setx, cierra y "
            "vuelve a abrir VS Code)"
        )
    try:
        cliente = Groq(api_key=clave)
        respuesta = cliente.chat.completions.create(
            model=MODELO,
            messages=[{"role": "user", "content": peticion}],
            temperature=temperatura,
            response_format={
                "type": "json_schema",
                "json_schema": {"name": nombre, "strict": True, "schema": esquema},
            },
        )
    except Exception as error:  # sin clave, sin red, límite de uso...
        raise ErrorConexionLLM(f"No se ha podido consultar a Groq: {error}") from error

    contenido = respuesta.choices[0].message.content
    if not contenido or not contenido.strip():
        raise ValueError("Groq devolvió una respuesta vacía.")
    return json.loads(contenido)


def consultar_groq(peticion: str) -> str:
    """Consulta para las preguntas tipo test (devuelve la lista como texto JSON)."""
    datos = consultar_json(peticion, ESQUEMA_TEST, "test_studymate")
    return json.dumps(datos["preguntas"], ensure_ascii=False)
