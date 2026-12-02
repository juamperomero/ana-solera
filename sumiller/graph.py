from langgraph.graph import END, START, StateGraph

from . import nodes
from .state import SumillerState


def build_graph(checkpointer=None):
    g = StateGraph(SumillerState)
    g = StateGraph(SumillerState)
    for nombre in [
        "analizar",
        "resolver",
        "ejemplos",
        "recuperar_maridajes",
        "recuperar_ficha",
        "recuperar_receta",
        "generar",
        "comparativa",
        "otro",
        "traducir",
        "finalizar",
    ]:
        g.add_node(nombre, getattr(nodes, nombre))

    g.add_edge(START, "analizar")
    g.add_edge("analizar", "resolver")
    g.add_edge("resolver", "ejemplos")
    g.add_conditional_edges("ejemplos", nodes.ruta_por_categoria)

    for r in ["recuperar_maridajes", "recuperar_ficha", "recuperar_receta"]:
        g.add_edge(r, "generar")

    for n in ["generar", "comparativa", "otro"]:
        g.add_conditional_edges(n, nodes.ruta_idioma)

    g.add_edge("traducir", "finalizar")
    g.add_edge("finalizar", END)

    return g.compile(checkpointer=checkpointer)
