"""Herramientas del sub-agente de comparativas de vinos de Jerez."""

from langchain_core.tools import tool

from . import retrieval
from .normalizar import detectar_vinos, normalizar


@tool
def ficha_vino(nombre: str) -> str:
    """Devuelve la ficha técnica completa de UN vino de Jerez (perfil, crianza,
    temperatura, azúcar, graduación, maridaje...). Ejemplos de nombre: manzanilla,
    oloroso, pedro ximenez."""
    claves = detectar_vinos(nombre) or [normalizar(nombre)]
    docs = retrieval.fichas_por_clave(claves[:1])
    return retrieval.formatear(docs) or f"No hay ficha para '{nombre}'."


@tool
def buscar_comparativa(tema: str) -> str:
    """Busca textos comparativos entre vinos de Jerez sobre un tema: dulzor,
    sequedad, tipo de crianza, cuerpo, glicerina, temperatura de servicio, aromas."""
    resultados = retrieval.buscar_comparativas(tema)
    return (
        retrieval.formatear([d for d, _ in resultados])
        or "No hay comparativas sobre ese tema."
    )


HERRAMIENTAS = [ficha_vino, buscar_comparativa]