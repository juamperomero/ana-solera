from typing import Annotated

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from typing_extensions import TypedDict


class SumillerState(TypedDict, total=False):
    # --- persistentes
    messages: Annotated[list[AnyMessage], add_messages]
    ultimos_vinos: list[str]
    ultimo_plato: str
    # --- de turno
    pregunta: str
    categoria: str
    idioma: str
    es_anaforica: bool
    entidad: str
    vinos: list[str]
    consultas: list[str]
    contexto: str
    ejemplos: str
    imagen: str
    respuesta: str
